"""Layer 9 preparation: named compositions and automatic binding."""

from pathlib import Path

from fastapi.testclient import TestClient
from test_interfaces import greeter_project
from test_runtime import write_build

from archie.api.app import create_app
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.python_target import compile_project
from archie.core.composition import Resolver
from archie.core.models import Composition
from archie.core.models import Project
from archie.core.storage import ProjectStorage
from archie.services.builds import validate


def codes(project: Project, composition: str = "default") -> list[str]:
    return [d.code for d in validate(project, composition)]


def two_compositions() -> Project:
    project = greeter_project("friendly-greeter")
    project.compositions = {
        "testing": Composition.model_validate(
            {"bindings": [{"type": "greeter", "target": "formal-greeter"}]}
        )
    }
    return project


def test_named_compositions_round_trip(tmp_path: Path):
    project = two_compositions()
    ProjectStorage().save(project, tmp_path)
    assert (tmp_path / "compositions" / "testing.json").is_file()
    loaded = ProjectStorage().load(tmp_path)
    assert loaded.compositions == project.compositions
    assert loaded.composition == project.composition

    project.compositions = {}
    ProjectStorage().save(project, tmp_path)
    assert not (tmp_path / "compositions" / "testing.json").exists()


def test_each_composition_resolves_its_own_bindings():
    project = two_compositions()
    assert Resolver(project).resolve("greeter").node == "friendly-greeter"
    assert Resolver(project, "testing").resolve("greeter").node == "formal-greeter"
    assert project.composition_names() == ["default", "testing"]


def test_default_name_is_reserved():
    data = two_compositions().model_dump()
    data["compositions"] = {"default": {"instances": [], "bindings": []}}
    try:
        Project.model_validate(data)
    except ValueError as exc:
        assert "default" in str(exc)
    else:
        raise AssertionError("expected a validation error")


def test_automatic_binding_with_one_implementation():
    project = greeter_project("friendly-greeter")
    project.composition.bindings = []
    project.components = [c for c in project.components if c.id != "formal-greeter"]
    assert validate(project) == []
    assert Resolver(project).resolve("greeter").node == "friendly-greeter"


def test_several_implementations_need_a_binding():
    project = greeter_project("friendly-greeter")
    project.composition.bindings = []
    diagnostics = validate(project)
    assert [d.code for d in diagnostics] == ["unbound_interface"]
    assert "FriendlyGreeter, FormalGreeter" in diagnostics[0].message
    assert "choose one with bind" in diagnostics[0].message


def test_named_compositions_are_validated():
    project = two_compositions()
    project.compositions["testing"].bindings[0].target = "nobody"
    diagnostics = validate(project)
    assert any(d.message.startswith("In the testing composition:") for d in diagnostics)
    assert "unknown_composition" in codes(project, "missing")


def test_compile_with_a_named_composition():
    demo = DemoImplementationProvider()
    default = compile_project(two_compositions(), demo).files["archie_main.py"]
    testing = compile_project(two_compositions(), demo, composition="testing").files[
        "archie_main.py"
    ]
    assert "FriendlyGreeter()" in default
    assert "FormalGreeter()" in testing


def test_docker_build_per_composition(tmp_path, docker_runner):
    demo = DemoImplementationProvider()
    project = two_compositions()
    friendly = write_build(tmp_path / "a", project, demo)
    assert docker_runner.run(friendly, {"name": "Archie"}).value == "Hello, Archie!"
    from archie.compiler.python_target import assemble
    from archie.compiler.python_target import plan_requests

    requests = plan_requests(project, "testing")
    files = assemble(
        project,
        {(r.component.id, r.method.name): demo.implement(r) for r in requests},
        "testing",
    )
    out = tmp_path / "b"
    for name, content in files.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(content, encoding="utf-8")
    assert docker_runner.run(out, {"name": "Archie"}).value == "Good day"


def test_api_builds_with_a_composition(tmp_path):
    client = TestClient(create_app(tmp_path))
    created = client.post("/projects", json={"name": "Two"}).json()
    data = two_compositions().model_dump(mode="json")
    assert client.put(f"/projects/{created['id']}", json=data).status_code == 200

    body = client.post(
        f"/projects/{created['id']}/build", json={"composition": "testing"}
    ).json()
    assert body["success"] is True
    assert body["build"]["manifest"]["composition"] == "testing"
    assert "FormalGreeter()" in body["build"]["sources"]["archie_main.py"]
