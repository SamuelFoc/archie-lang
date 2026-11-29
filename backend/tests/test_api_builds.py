from pathlib import Path

import pytest
from conftest import GREET_RUN
from conftest import HELLO_RUN
from fastapi.testclient import TestClient

from archie.api.app import create_app
from archie.runtime.docker import RunResult


class RecordingRunner:
    """Stands in for Docker; records what would have been executed."""

    def __init__(self) -> None:
        self.calls: list[tuple[Path, dict]] = []

    def run(self, source_dir: Path, arguments: dict) -> RunResult:
        self.calls.append((source_dir, arguments))
        return RunResult(status="success", value="ran")


@pytest.fixture
def runner() -> RecordingRunner:
    return RecordingRunner()


@pytest.fixture
def client(tmp_path: Path, runner) -> TestClient:
    return TestClient(create_app(tmp_path, runner=runner))


def save_project(client: TestClient, methods: list[dict], description="Entry.") -> str:
    created = client.post("/projects", json={"name": "Hello World"}).json()
    project = created["project"]
    project["components"][0]["description"] = description
    project["components"][0]["methods"] = methods
    assert client.put(f"/projects/{created['id']}", json=project).status_code == 200
    return created["id"]


def test_provider(client):
    assert client.get("/provider").json() == {"name": "demo"}


def test_validate_reports_diagnostics(client):
    project_id = save_project(client, [], description="")

    body = client.post(f"/projects/{project_id}/validate").json()

    assert body["valid"] is False
    assert [d["code"] for d in body["diagnostics"]] == [
        "missing_responsibility",
        "missing_entry_method",
    ]


def test_build_and_fetch(client, tmp_path):
    project_id = save_project(client, [HELLO_RUN])

    body = client.post(f"/projects/{project_id}/build").json()

    assert body["success"] is True
    build = body["build"]
    manifest = build["manifest"]
    assert manifest["provider"] == "demo"
    assert manifest["entry_method"] == "run"
    assert manifest["entry_parameters"] == []
    assert "return 'Hello World'" in build["sources"]["components/application.py"]
    # Stored outside the project source and not listed as a project.
    assert (
        tmp_path / ".builds" / manifest["id"] / "src" / "components" / "application.py"
    ).is_file()
    assert not (tmp_path / project_id / ".builds").exists()
    assert [p["id"] for p in client.get("/projects").json()] == [project_id]
    assert client.get(f"/builds/{manifest['id']}").json() == build


def test_failed_build_is_not_stored(client, tmp_path):
    project_id = save_project(client, [{**HELLO_RUN, "description": "Do magic."}])

    body = client.post(f"/projects/{project_id}/build").json()

    assert body["success"] is False
    assert body["build"] is None
    assert body["diagnostics"][0]["code"] == "unsupported_behavior"
    assert not (tmp_path / ".builds").exists()


def test_build_uses_saved_source(client):
    project_id = save_project(client, [HELLO_RUN])
    first = client.post(f"/projects/{project_id}/build").json()["build"]
    save_project_id = project_id
    project = client.get(f"/projects/{save_project_id}").json()["project"]
    project["components"][0]["methods"] = [GREET_RUN]
    client.put(f"/projects/{project_id}", json=project)

    second = client.post(f"/projects/{project_id}/build").json()["build"]

    assert second["manifest"]["id"] != first["manifest"]["id"]
    # Earlier builds remain intact.
    old = client.get(f"/builds/{first['manifest']['id']}").json()
    assert "Hello World" in old["sources"]["components/application.py"]


def test_run_passes_checked_arguments(client, runner):
    project_id = save_project(client, [GREET_RUN])
    build_id = client.post(f"/projects/{project_id}/build").json()["build"]["manifest"][
        "id"
    ]

    response = client.post(
        f"/builds/{build_id}/run", json={"arguments": {"name": "Archie"}}
    )

    assert response.json()["value"] == "ran"
    source_dir, arguments = runner.calls[0]
    assert source_dir.name == "src" and source_dir.parent.name == build_id
    assert arguments == {"name": "Archie"}


@pytest.mark.parametrize(
    "arguments",
    [{}, {"name": 5}, {"name": "x", "extra": 1}],
)
def test_run_rejects_bad_arguments(client, runner, arguments):
    project_id = save_project(client, [GREET_RUN])
    build_id = client.post(f"/projects/{project_id}/build").json()["build"]["manifest"][
        "id"
    ]

    response = client.post(f"/builds/{build_id}/run", json={"arguments": arguments})

    assert response.status_code == 422
    assert runner.calls == []


def test_argument_type_checks():
    from archie.core.models import Parameter
    from archie.services.builds import InvalidArgumentsError
    from archie.services.builds import check_arguments

    params = [
        Parameter(name="i", type="Integer"),
        Parameter(name="f", type="Float"),
        Parameter(name="b", type="Boolean"),
    ]
    assert check_arguments(params, {"i": 1, "f": 2, "b": False}) == {
        "i": 1,
        "f": 2.0,
        "b": False,
    }
    with pytest.raises(InvalidArgumentsError):
        check_arguments(params, {"i": True, "f": 1.0, "b": False})
    with pytest.raises(InvalidArgumentsError):
        check_arguments(params, {"i": 1, "f": 1.0, "b": 0})


@pytest.mark.parametrize("build_id", ["missing", "0" * 32, "../../etc"])
def test_unknown_build(client, build_id):
    assert client.get(f"/builds/{build_id}").status_code == 404
    assert client.post(f"/builds/{build_id}/run", json={}).status_code == 404


def test_end_to_end_in_docker(tmp_path, docker_runner):
    client = TestClient(create_app(tmp_path, runner=docker_runner))
    project_id = save_project(client, [GREET_RUN])
    build_id = client.post(f"/projects/{project_id}/build").json()["build"]["manifest"][
        "id"
    ]

    result = client.post(
        f"/builds/{build_id}/run", json={"arguments": {"name": "Archie"}}
    ).json()

    assert result["status"] == "success"
    assert result["value"] == "Hello, Archie!"


def test_graph_endpoint(client):
    from conftest import DELEGATING_APP
    from conftest import GREETER

    created = client.post("/projects", json={"name": "Graph"}).json()
    project = created["project"]
    draft = {"id": "draft", "name": "Draft", "description": "Later."}
    project["components"] = [DELEGATING_APP, GREETER, draft]
    assert client.put(f"/projects/{created['id']}", json=project).status_code == 200

    graph = client.get(f"/projects/{created['id']}/graph").json()

    by_id = {c["id"]: c for c in graph["components"]}
    assert by_id["application"]["dependencies"] == [
        {"alias": "greeter", "component_id": "greeter", "missing": False}
    ]
    assert by_id["greeter"]["dependents"] == [
        {"component_id": "application", "alias": "greeter"}
    ]
    assert by_id["draft"]["reachable"] is False
    assert graph["construction_order"] == ["greeter", "application"]
    assert graph["cycles"] == []
    assert graph["diagnostics"] == []


def test_graph_endpoint_reports_cycles(client):
    from conftest import DELEGATING_APP
    from conftest import GREETER

    created = client.post("/projects", json={"name": "Cycle"}).json()
    project = created["project"]
    looping = {
        **GREETER,
        "dependencies": [{"name": "app", "component_id": "application"}],
    }
    project["components"] = [DELEGATING_APP, looping]
    client.put(f"/projects/{created['id']}", json=project)

    graph = client.get(f"/projects/{created['id']}/graph").json()
    build = client.post(f"/projects/{created['id']}/build").json()

    assert graph["cycles"] == [["application", "greeter", "application"]]
    assert graph["construction_order"] is None
    assert build["success"] is False
    assert [d["code"] for d in build["diagnostics"]] == ["circular_dependency"]
