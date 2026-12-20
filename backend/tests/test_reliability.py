"""Layer 11: reliability (one build per project, source snapshots, build
integrity, secret handling, provider errors)."""

import threading
from pathlib import Path

import httpx
import openai
import pytest
from conftest import HELLO_RUN
from conftest import make_project
from fastapi.testclient import TestClient
from test_api_builds import RecordingRunner
from test_api_builds import save_project

from archie.api.app import create_app
from archie.compiler.builds import BuildCorruptedError
from archie.compiler.builds import BuildStore
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.provider import ProviderError
from archie.compiler.python_target import plan_requests
from archie.core.models import Project
from archie.llm.openai_provider import OpenAIImplementationProvider
from archie.llm.openai_provider import redact
from archie.services.builds import build
from archie.services.builds import run
from archie.services.jobs import BuildInProgressError
from archie.services.jobs import JobManager

SECRET = "sk-test-0123456789abcdefSECRET"


class Blocking(DemoImplementationProvider):
    """The Demo provider, waiting for a signal before each method."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def implement(self, request):
        self.started.set()
        assert self.release.wait(10)
        return super().implement(request)


def hello(tmp_path: Path) -> tuple[TestClient, str, BuildStore]:
    client = TestClient(create_app(tmp_path, runner=RecordingRunner()))
    return client, save_project(client, [HELLO_RUN]), BuildStore(tmp_path / ".builds")


# --- One build per project ------------------------------------------------


def test_job_manager_allows_one_build_per_project():
    jobs = JobManager()
    release = threading.Event()
    first = jobs.start("p", "Demo", lambda job: (release.wait(10), ("succeeded", 1))[1])
    with pytest.raises(BuildInProgressError) as error:
        jobs.start("p", "Demo", lambda job: ("succeeded", 2))
    assert error.value.job_id == first.id
    with pytest.raises(BuildInProgressError), jobs.exclusive("p"):
        pass
    other = jobs.start("q", "Demo", lambda job: ("succeeded", 3))  # Other projects.

    release.set()
    first.events_after(0, timeout=5)
    for job in (first, other):
        while not job.done:
            job.events_after(len(job.events), timeout=1)
    with jobs.exclusive("p"):
        pass  # Free again.


def test_api_rejects_a_second_build_of_the_same_project(tmp_path):
    blocking = Blocking()
    client = TestClient(
        create_app(tmp_path, providers={"demo": blocking}, runner=RecordingRunner())
    )
    project_id = save_project(client, [HELLO_RUN])
    first = client.post(f"/projects/{project_id}/builds").json()
    assert blocking.started.wait(10)

    for second in (
        client.post(f"/projects/{project_id}/builds"),
        client.post(f"/projects/{project_id}/build"),
    ):
        assert second.status_code == 409
        assert second.json() == {
            "detail": f"A build of {project_id} is already running.",
            "job_id": first["id"],
        }

    blocking.release.set()
    with client.stream("GET", f"/jobs/{first['id']}/events") as response:
        assert "event: end" in "".join(response.iter_text())
    assert client.post(f"/projects/{project_id}/build").json()["success"] is True


# --- Source snapshots and integrity ---------------------------------------


def test_builds_store_their_source(tmp_path):
    client, project_id, _ = hello(tmp_path)
    built = client.post(f"/projects/{project_id}/build").json()["build"]
    saved = client.get(f"/projects/{project_id}").json()["project"]

    source = client.get(f"/builds/{built['manifest']['id']}/source")
    assert source.status_code == 200
    assert Project.model_validate(source.json()) == Project.model_validate(saved)

    # Later edits do not change the build's source.
    saved["components"][0]["description"] = "Changed."
    client.put(f"/projects/{project_id}", json=saved)
    again = client.get(f"/builds/{built['manifest']['id']}/source").json()
    assert again["components"][0]["description"] != "Changed."


def test_builds_without_source_report_404(tmp_path):
    client, project_id, store = hello(tmp_path)
    build_id = client.post(f"/projects/{project_id}/build").json()["build"]["manifest"][
        "id"
    ]
    (store.root / build_id / "source.json").unlink()
    assert client.get(f"/builds/{build_id}/source").status_code == 404


@pytest.mark.parametrize("damage", ["change", "delete", "add"])
def test_damaged_builds_are_never_run(tmp_path, damage):
    store = BuildStore(tmp_path / "builds")
    project = make_project([HELLO_RUN])
    built = build("p", project, DemoImplementationProvider(), store).build
    assert built is not None
    runner = RecordingRunner()
    run(built, store, runner, {})  # Intact: runs.

    src = store.source_dir(built.manifest.id)
    victim = src / built.manifest.files[0]
    if damage == "change":
        victim.write_text("import os\n", encoding="utf-8")
    elif damage == "delete":
        victim.unlink()
    else:
        (src / "sitecustomize.py").write_text("print('x')\n", encoding="utf-8")

    with pytest.raises(BuildCorruptedError, match="build again"):
        run(store.get(built.manifest.id), store, runner, {})
    assert len(runner.calls) == 1


def test_api_reports_damaged_builds(tmp_path):
    client, project_id, store = hello(tmp_path)
    build_id = client.post(f"/projects/{project_id}/build").json()["build"]["manifest"][
        "id"
    ]
    (store.source_dir(build_id) / "archie_main.py").write_text("x = 1\n")
    response = client.post(f"/builds/{build_id}/run", json={"arguments": {}})
    assert response.status_code == 409
    assert "is damaged (archie_main.py" in response.json()["detail"]
    assert client.post(f"/builds/{build_id}/test").status_code in (200, 409)


# --- Secrets and provider errors ------------------------------------------

REQUEST = httpx.Request("POST", "https://api.openai.com/v1/responses")


def status_error(cls, status: int, message: str):
    return cls(message, response=httpx.Response(status, request=REQUEST), body=None)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (status_error(openai.AuthenticationError, 401, "bad"), "Authentication failed"),
        (status_error(openai.RateLimitError, 429, "slow"), "Rate limit"),
        (status_error(openai.NotFoundError, 404, "x"), "Model not found"),
        (status_error(openai.PermissionDeniedError, 403, "x"), "may not use this"),
        (openai.APITimeoutError(request=REQUEST), "did not answer in time"),
        (openai.APIConnectionError(request=REQUEST), "Could not connect"),
        (
            status_error(openai.BadRequestError, 400, "unsupported text.format"),
            "structured outputs",
        ),
    ],
)
def test_provider_errors_are_readable(error, message):
    def fail(*_):
        raise error

    provider = OpenAIImplementationProvider(model="m", complete=fail)
    with pytest.raises(ProviderError, match=message):
        provider.implement(_request())


def _request():
    return plan_requests(make_project([HELLO_RUN]))[0]


def test_redact_removes_keys():
    assert redact(f"Incorrect API key provided: {SECRET}.", [SECRET]) == (
        "Incorrect API key provided: [redacted]."
    )
    assert "sk-other" not in redact("key sk-otherKEY12345 leaked", [])
    assert "abc" not in redact("Authorization: Bearer abc.def", [])


def test_api_keys_never_reach_events_builds_or_the_cache(tmp_path):
    def fail(*_):
        raise status_error(
            openai.BadRequestError, 400, f"Incorrect API key provided: {SECRET}"
        )

    llm = OpenAIImplementationProvider(model="m", api_key=SECRET, complete=fail)
    client = TestClient(
        create_app(tmp_path, providers={"openai": llm}, runner=RecordingRunner())
    )
    project_id = save_project(client, [HELLO_RUN])

    synchronous = client.post(f"/projects/{project_id}/build").text
    job = client.post(f"/projects/{project_id}/builds").json()
    with client.stream("GET", f"/jobs/{job['id']}/events") as response:
        streamed = "".join(response.iter_text())
    assert "[redacted]" in streamed
    texts = [synchronous, streamed, client.get(f"/jobs/{job['id']}").text]
    texts += [client.get("/providers").text]
    texts += [p.read_text(errors="ignore") for p in tmp_path.rglob("*") if p.is_file()]
    assert not any(SECRET in text for text in texts)
