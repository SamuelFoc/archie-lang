"""Layer 3: multi-component validation, compilation and execution."""

import ast
from pathlib import Path

import pytest
from conftest import DELEGATING_APP
from conftest import GREETER
from conftest import make_composed
from test_runtime import write_build

from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.provider import Implementation
from archie.compiler.python_target import ENTRY_FILE
from archie.compiler.python_target import compile_project
from archie.core.storage import ProjectStorage
from archie.services.builds import validate

provider = DemoImplementationProvider()
EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "v0.0.3-greeter"


def codes(project) -> list[str]:
    return [d.code for d in validate(project)]


def with_deps(component: dict, *deps: tuple[str, str]) -> dict:
    return {
        **component,
        "dependencies": [{"name": a, "component_id": c} for a, c in deps],
    }


def test_composed_program_is_valid():
    assert validate(make_composed(DELEGATING_APP, GREETER)) == []


def test_example_project_builds():
    project = ProjectStorage().load(EXAMPLE)
    assert validate(project) == []
    assert compile_project(project, provider).diagnostics == []


def test_circular_dependency_blocks_build():
    project = make_composed(DELEGATING_APP, with_deps(GREETER, ("app", "application")))
    diagnostics = validate(project)
    assert [d.code for d in diagnostics] == ["circular_dependency"]
    assert "Application → Greeter → Application" in diagnostics[0].message


def test_self_dependency():
    project = make_composed(DELEGATING_APP, with_deps(GREETER, ("me", "greeter")))
    assert "depends on itself" in validate(project)[0].message


def test_unreachable_components_are_validated_but_not_compiled():
    draft = {"id": "draft", "name": "Draft", "description": "", "methods": []}
    project = make_composed(DELEGATING_APP, GREETER, draft)
    assert codes(project) == ["missing_responsibility"]

    project.components[2].description = "Not used yet."
    files = compile_project(project, provider).files
    assert "components/draft.py" not in files
    assert set(files) == {
        "components/__init__.py",
        "components/application.py",
        "components/greeter.py",
        ENTRY_FILE,
        "archie_test_main.py",
    }


def test_python_name_checks():
    clash = {**GREETER, "id": "a-b", "name": "Other"}
    project = make_composed(
        with_deps(DELEGATING_APP, ("greeter", "greeter"), ("lambda", "greeter")),
        GREETER,
        {**clash, "id": "a_b", "name": "Third"},
        clash,
    )
    messages = [d.message for d in validate(project) if d.code == "invalid_python_name"]
    assert any("'lambda'" in m for m in messages)
    assert any("same Python module" in m for m in messages)


def test_builtin_component_name_rejected():
    project = make_composed(DELEGATING_APP, {**GREETER, "name": "Exception"})
    project.components[0].dependencies = []
    assert "invalid_python_name" in codes(project)


def test_generated_constructor_injection():
    files = compile_project(make_composed(DELEGATING_APP, GREETER), provider).files
    app = files["components/application.py"]
    entry = files[ENTRY_FILE]

    assert "from components import greeter as _c_greeter\n" in app
    assert "    def __init__(self, greeter: _c_greeter.Greeter) -> None:\n" in app
    assert "        self.greeter = greeter\n" in app
    assert "        return self.greeter.greet(name=name)\n" in app
    assert entry.index("_c_greeter.Greeter()") < entry.index(
        "_c_application.Application("
    )
    for source in files.values():
        ast.parse(source)


@pytest.mark.parametrize(
    ("description", "error"),
    [
        (
            "Call nobody.greet with the supplied name and return its result.",
            "not a declared dependency",
        ),
        (
            "Call greeter.wave with the supplied name and return its result.",
            "no method 'wave'",
        ),
        (
            "Call greeter.greet and return its result.",
            "takes 1 argument(s), 0 supplied",
        ),
        (
            "Call greeter.greet with the supplied nom and return its result.",
            "'nom' is not a parameter",
        ),
    ],
)
def test_demo_delegation_errors(description, error):
    app = {
        **DELEGATING_APP,
        "methods": [{**DELEGATING_APP["methods"][0], "description": description}],
    }
    result = compile_project(make_composed(app, GREETER), provider)
    assert result.files == {}
    assert error in result.diagnostics[0].message


def test_demo_delegation_case_and_multiple_arguments():
    adder = {
        "id": "adder",
        "name": "Adder",
        "description": "Adds.",
        "methods": [
            {
                "name": "addAll",
                "parameters": [
                    {"name": "a", "type": "Integer"},
                    {"name": "b", "type": "Integer"},
                ],
                "returns": "Integer",
                "description": "Return the supplied parameter.",
            }
        ],
    }
    app = {
        "id": "application",
        "name": "Application",
        "description": "Entry.",
        "dependencies": [{"name": "myAdder", "component_id": "adder"}],
        "methods": [
            {
                "name": "run",
                "parameters": [
                    {"name": "x", "type": "Integer"},
                    {"name": "y", "type": "Integer"},
                ],
                "returns": "Integer",
                "description": "call myAdder.addAll with the supplied x and y "
                "and return its result.",
            }
        ],
    }
    result = compile_project(make_composed(app, adder), provider)
    # Adder itself is unsupported (two parameters) — but the delegation compiled.
    assert [d.method for d in result.diagnostics] == ["addAll"]


class ScriptedProvider:
    """Returns predefined bodies keyed by (component id, method name)."""

    name = "scripted"

    def __init__(self, bodies: dict[tuple[str, str], str]) -> None:
        self.bodies = bodies

    def implement(self, request):
        return Implementation(
            body=self.bodies[(request.component.id, request.method.name)]
        )


def test_docker_composed_greeting(tmp_path, docker_runner):
    src = write_build(tmp_path, make_composed(DELEGATING_APP, GREETER), provider)
    result = docker_runner.run(src, {"name": "Archie"})
    assert result.status == "success", result
    assert result.value == "Hello, Archie!"


def test_docker_shared_instances(tmp_path, docker_runner):
    """Diamond: application → left, right → shared. Shared is built once."""

    def component(cid, deps=(), returns="Integer"):
        return {
            "id": cid,
            "name": cid.capitalize(),
            "description": "x",
            "dependencies": [{"name": d, "component_id": d} for d in deps],
            "methods": [{"name": "ident", "returns": returns, "description": "x"}],
        }

    app = component("application", ["left", "right"], returns="Boolean")
    app["methods"][0]["name"] = "run"
    project = make_composed(
        app,
        component("left", ["shared"]),
        component("right", ["shared"]),
        component("shared"),
    )
    scripted = ScriptedProvider(
        {
            ("shared", "ident"): "return id(self)",
            ("left", "ident"): "return self.shared.ident()",
            ("right", "ident"): "return self.shared.ident()",
            ("application", "run"): "return self.left.ident() == self.right.ident()",
        }
    )
    src = write_build(tmp_path, project, scripted)
    result = docker_runner.run(src, {})
    assert result.status == "success", result
    assert result.value is True


def test_private_methods_are_hidden_from_consumers():
    from archie.compiler.python_target import plan_requests
    from archie.llm.prompt import build_input

    helper = {
        "name": "normalize",
        "parameters": [{"name": "name", "type": "String"}],
        "returns": "String",
        "description": "Strip surrounding whitespace.",
        "visibility": "private",
    }
    greeter = {**GREETER, "methods": [*GREETER["methods"], helper]}
    requests = {
        r.method.name: r for r in plan_requests(make_composed(DELEGATING_APP, greeter))
    }

    # The consumer's contract of greeter lists only public methods.
    run = requests["run"]
    assert [m.name for m in run.dependencies[0].methods] == ["greet"]
    assert "normalize" not in build_input(run)
    # The component itself still sees (and may call) its private method.
    assert "normalize(name: String) -> String (private)" in build_input(
        requests["greet"]
    )


def test_calling_a_private_dependency_method_is_rejected():
    from archie.compiler.checks import check_implementation
    from archie.compiler.provider import Implementation
    from archie.compiler.python_target import plan_requests

    helper = {**GREETER["methods"][0], "name": "secret", "visibility": "private"}
    greeter = {**GREETER, "methods": [*GREETER["methods"], helper]}
    run = next(
        r
        for r in plan_requests(make_composed(DELEGATING_APP, greeter))
        if r.method.name == "run"
    )
    problems = check_implementation(
        Implementation(body="return self.greeter.secret(name=name)"), run
    )
    assert any("no public method secret" in p for p in problems)


def test_entry_method_must_be_public():
    app = {
        **DELEGATING_APP,
        "methods": [{**DELEGATING_APP["methods"][0], "visibility": "private"}],
    }
    assert codes(make_composed(app, GREETER)) == ["private_entry_method"]


def test_visibility_defaults_to_public_and_round_trips(tmp_path):
    from archie.core.models import Method

    assert Method(name="m", returns="Void").visibility == "public"
    project = ProjectStorage().load(EXAMPLE)  # Files written before visibility existed.
    assert all(m.visibility == "public" for c in project.components for m in c.methods)
    project.components[1].methods[0].visibility = "private"
    ProjectStorage().save(project, tmp_path)
    assert ProjectStorage().load(tmp_path) == project
