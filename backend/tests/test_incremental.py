"""Layer 8: incremental compilation (content-addressed implementation cache)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archie.api.app import create_app
from archie.compiler.builds import BuildStore
from archie.compiler.cache import ImplementationCache
from archie.compiler.cache import cache_key
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.python_target import compile_project
from archie.compiler.python_target import plan_requests
from archie.core.models import Project
from archie.core.storage import ProjectStorage
from archie.core.storage import source_hash
from archie.services.builds import build

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "v0.0.8-greetings"


class Counting(DemoImplementationProvider):
    """The Demo provider, counting calls per method."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def implement(self, request):
        self.calls.append(f"{request.component.name}.{request.method.name}")
        return super().implement(request)


def example() -> Project:
    return ProjectStorage().load(EXAMPLE)


def compile_with(project, provider, cache, **kwargs):
    return compile_project(project, provider, cache=cache, **kwargs)


@pytest.fixture
def cache(tmp_path: Path) -> ImplementationCache:
    return ImplementationCache(tmp_path / "cache")


def test_identical_rebuild_makes_no_provider_calls(cache):
    provider = Counting()
    first = compile_with(example(), provider, cache)
    assert (first.generated, first.cached) == (4, 0)
    provider.calls.clear()

    second = compile_with(example(), provider, cache)

    assert provider.calls == []
    assert (second.generated, second.cached, second.attempts) == (0, 4, 0)
    assert second.files == first.files
    assert second.keys == first.keys


def component(project: Project, component_id: str):
    return next(c for c in project.components if c.id == component_id)


def test_changed_spec_regenerates_only_affected_contexts(cache):
    provider = Counting()
    compile_with(example(), provider, cache)
    provider.calls.clear()

    project = example()
    component(project, "application").methods[
        1
    ].description = "Call greeter.banner and return its result."
    result = compile_with(project, provider, cache)

    # title changed; run sees title among its component's other methods, so
    # its context changed too. The dependency (Greeter) is unaffected.
    assert sorted(provider.calls) == ["Application.run", "Application.title"]
    assert (result.generated, result.cached) == (2, 2)


def test_dependency_contract_changes_invalidate_consumers(cache):
    provider = Counting()
    compile_with(example(), provider, cache)
    provider.calls.clear()

    project = example()
    component(project, "greeter").methods[1].description = 'Return the string "Hi".'
    compile_with(project, provider, cache)

    # Every method that sees banner's contract: Greeter's own methods and the
    # consumers of Greeter's public contract.
    assert sorted(provider.calls) == [
        "Application.run",
        "Application.title",
        "Greeter.banner",
        "Greeter.greet",
    ]


def test_editor_metadata_does_not_invalidate(cache):
    provider = Counting()
    compile_with(example(), provider, cache)
    provider.calls.clear()

    project = example()
    project.folders = ["people"]
    project.components[0].folder = "people"

    assert compile_with(project, provider, cache).cached == 4
    assert provider.calls == []
    assert source_hash(project) == source_hash(example())


def test_implementations_behind_interfaces_do_not_invalidate_consumers(cache):
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from test_interfaces import greeter_project

    provider = Counting()
    compile_with(greeter_project("friendly-greeter"), provider, cache)
    provider.calls.clear()

    # Change the implementation's spec and switch the binding: Application
    # only knows the Greeter interface, so its method is reused.
    project = greeter_project("formal-greeter")
    project.components[0].methods[0].description = "Return the supplied parameter."
    compile_with(project, provider, cache)

    # Application only knows the Greeter contract: reused. FormalGreeter is
    # built for the first time; FriendlyGreeter is no longer reachable.
    assert provider.calls == ["FormalGreeter.greet"]


def test_keys_include_provider_configuration():
    request = plan_requests(example())[0]
    demo = DemoImplementationProvider()

    class Other(DemoImplementationProvider):
        name = "other"

    assert cache_key(request, demo) == cache_key(request, DemoImplementationProvider())
    assert cache_key(request, demo) != cache_key(request, Other())


def test_regenerate_ignores_the_cache(cache):
    provider = Counting()
    compile_with(example(), provider, cache)
    provider.calls.clear()
    assert compile_with(example(), provider, cache, regenerate=True).generated == 4
    assert len(provider.calls) == 4


def test_invalid_or_corrupt_entries_are_regenerated(cache):
    provider = Counting()
    first = compile_with(example(), provider, cache)
    key = first.keys["Greeter.greet"]
    path = cache._path(key)
    # A cached body that no longer passes the checks.
    path.write_text(
        path.read_text().replace("return f", "return eval("), encoding="utf-8"
    )
    other = cache._path(first.keys["Greeter.banner"])
    other.write_text("{not json", encoding="utf-8")
    provider.calls.clear()

    result = compile_with(example(), provider, cache)

    assert sorted(provider.calls) == ["Greeter.banner", "Greeter.greet"]
    assert result.files == first.files


def test_failed_generation_is_not_cached(cache):
    project = example()
    component(project, "greeter").methods[0].description = "Solve world hunger."
    provider = Counting()
    assert compile_with(project, provider, cache).failed == 1
    provider.calls.clear()
    compile_with(project, provider, cache)
    assert "Greeter.greet" in provider.calls  # Tried again, not cached.


def test_build_manifest_records_hashes_keys_and_statistics(tmp_path, cache):
    store = BuildStore(tmp_path / "builds")
    provider = Counting()
    first = build("p", example(), provider, store, cache=cache).build
    second = build("p", example(), provider, store, cache=cache).build

    m = second.manifest
    assert m.source_hash == source_hash(example())
    assert set(m.file_hashes) == set(m.files)
    assert m.method_keys == first.manifest.method_keys
    assert (
        m.statistics.generated,
        m.statistics.cached,
        m.statistics.provider_calls,
    ) == (0, 4, 0)
    assert m.compiler_version and m.prompt_version
    # Both builds remain; newest first.
    assert [b.id for b in store.list("p")] == [second.manifest.id, first.manifest.id]


def test_api_lists_builds_and_reports_source_hash(tmp_path):
    client = TestClient(create_app(tmp_path))
    created = client.post("/projects", json={"name": "Inc"}).json()
    project = created["project"]
    project["components"][0]["description"] = "Entry."
    project["components"][0]["methods"] = [
        {"name": "run", "returns": "String", "description": 'Return the string "Hi".'}
    ]
    saved = client.put(f"/projects/{created['id']}", json=project).json()

    first = client.post(f"/projects/{created['id']}/build").json()["build"]["manifest"]
    second = client.post(f"/projects/{created['id']}/build").json()["build"]["manifest"]
    again = client.post(
        f"/projects/{created['id']}/build", json={"regenerate": True}
    ).json()["build"]["manifest"]

    assert first["statistics"]["generated"] == 1
    assert second["statistics"] == {**second["statistics"], "generated": 0, "cached": 1}
    assert again["statistics"]["generated"] == 1
    assert saved["source_hash"] == first["source_hash"]
    listed = client.get(f"/projects/{created['id']}/builds").json()
    assert [b["id"] for b in listed] == [again["id"], second["id"], first["id"]]
    # A previous build is still runnable (fetchable with its sources).
    assert client.get(f"/builds/{first['id']}").status_code == 200
