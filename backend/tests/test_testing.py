"""Layer 9: declarative method tests."""

import ast
from pathlib import Path

import pytest
from conftest import GREETER
from conftest import make_composed
from fastapi.testclient import TestClient
from test_dataclasses import MONEY
from test_dataclasses import MONEY_BODIES
from test_dataclasses import SUM_APP
from test_dataclasses import Scripted
from test_dataclasses import project as money_project

from archie.api.app import create_app
from archie.compiler.builds import BuildStore
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.python_target import TEST_ENTRY_FILE
from archie.compiler.python_target import plan_requests
from archie.core.models import Project
from archie.llm.prompt import build_input
from archie.services.builds import build
from archie.services.builds import validate
from archie.services.testing import run_tests
from archie.services.testing import values_equal

DELEGATING = {
    "id": "application",
    "name": "Application",
    "description": "Entry point.",
    "dependencies": [{"name": "greeter", "target": "greeter"}],
    "methods": [
        {
            "name": "run",
            "parameters": [{"name": "name", "type": "String"}],
            "returns": "String",
            "description": "Call greeter.greet with the supplied name and return "
            "its result unchanged.",
            "tests": [
                {
                    "name": "archie",
                    "arguments": {"name": '"Archie"'},
                    "expected": '"Hello, Archie!"',
                },
            ],
        }
    ],
}


def greeter_with_tests(expected: str = '"Hello, Ann!"') -> dict:
    method = {
        **GREETER["methods"][0],
        "tests": [
            {"name": "ann", "arguments": {"name": '"Ann"'}, "expected": expected},
            {"name": "empty", "arguments": {"name": '""'}, "expected": '"Hello, !"'},
        ],
    }
    return {**GREETER, "methods": [method]}


def codes(project: Project) -> list[str]:
    return [d.code for d in validate(project)]


# --- Model and validation ------------------------------------------------


@pytest.mark.parametrize(
    ("test", "message"),
    [
        ({"name": "t", "arguments": {}, "expected": '"x"'}, "missing argument name"),
        (
            {"name": "t", "arguments": {"name": '"a"', "x": "1"}, "expected": '"x"'},
            "unknown argument x",
        ),
        ({"name": "t", "arguments": {"name": "1"}, "expected": '"x"'}, "argument name"),
        (
            {"name": "t", "arguments": {"name": '"a"'}, "expected": "1"},
            "expected value",
        ),
        (
            {
                "name": "t",
                "arguments": {"name": '"a"'},
                "expected": '"x"',
                "receiver": "1",
            },
            "only dataclass methods have a receiver",
        ),
    ],
)
def test_invalid_tests(test, message):
    greeter = {**GREETER, "methods": [{**GREETER["methods"][0], "tests": [test]}]}
    diagnostics = validate(make_composed(DELEGATING, greeter))
    found = [d.message for d in diagnostics if d.code == "invalid_test"]
    assert any(message in m for m in found), diagnostics


def test_valid_tests_and_duplicate_names():
    assert validate(make_composed(DELEGATING, greeter_with_tests())) == []
    greeter = greeter_with_tests()
    greeter["methods"][0]["tests"].append(greeter["methods"][0]["tests"][0])
    with pytest.raises(ValueError, match="Duplicate test name"):
        make_composed(DELEGATING, greeter)


def test_void_methods_have_no_expected_value():
    method = {
        "name": "noop",
        "returns": "Void",
        "description": "Do nothing.",
        "tests": [{"name": "t", "expected": "1"}],
    }
    greeter = {**GREETER, "methods": [*GREETER["methods"], method]}
    assert "invalid_test" in codes(make_composed(DELEGATING, greeter))


def test_dataclass_tests_need_a_receiver():
    add = {
        **MONEY["methods"][0],
        "tests": [
            {
                "name": "t",
                "arguments": {"other": 'Money(cents=1, currency="EUR")'},
                "expected": 'Money(cents=2, currency="EUR")',
            }
        ],
    }
    money = {**MONEY, "methods": [add, MONEY["methods"][1]]}
    diagnostics = validate(money_project(SUM_APP, dataclasses=[money]))
    assert any("receiver" in d.message for d in diagnostics)


# --- Comparison ----------------------------------------------------------


@pytest.mark.parametrize(
    ("actual", "expected", "equal"),
    [
        (0.30000000000000004, 0.3, True),
        (1.0, 1.1, False),
        (3, 3, True),
        (True, 1, False),
        ([1, {"a": 0.1 + 0.2}], [1, {"a": 0.3}], True),
        ({"a": 1}, {"a": 1, "b": 2}, False),
        (None, None, True),
    ],
)
def test_values_equal(actual, expected, equal):
    assert values_equal(actual, expected) is equal


# --- Generated test runner and prompt ------------------------------------


def test_build_contains_the_test_runner_and_signatures(tmp_path):
    store = BuildStore(tmp_path)
    project = make_composed(DELEGATING, greeter_with_tests())
    result = build("p", project, DemoImplementationProvider(), store).build
    runner = result.sources[TEST_ENTRY_FILE]
    assert "'greeter': lambda get: _c_greeter.Greeter()," in runner
    assert (
        "'application': lambda get: "
        "_c_application.Application(greeter=get('greeter'))," in runner
    )
    ast.parse(runner)
    assert result.manifest.method_signatures["greeter.greet"] == (
        "Greeter:method:greet(name:String)->String"
    )


def test_tests_are_examples_in_the_prompt():
    project = make_composed(DELEGATING, greeter_with_tests())
    request = next(r for r in plan_requests(project) if r.method.name == "greet")
    prompt = build_input(request)
    assert 'ann: greet(name="Ann") == "Hello, Ann!"' in prompt
    assert "never special-case the example values" not in prompt  # instructions
    consumer = next(r for r in plan_requests(project) if r.method.name == "run")
    assert 'greet(name="Ann")' not in build_input(consumer)  # consumers: no tests


# --- Running tests in Docker ---------------------------------------------


def run_project(tmp_path, project, provider, docker_runner, **scope):
    store = BuildStore(tmp_path / "builds")
    built = build("p", project, provider, store).build
    assert built is not None
    return run_tests(project, built, store, docker_runner, **scope), built, store


def test_docker_passing_and_failing_tests(tmp_path, docker_runner):
    project = make_composed(DELEGATING, greeter_with_tests(expected='"Hi, Ann!"'))
    demo = DemoImplementationProvider()
    report, _, _ = run_project(tmp_path, project, demo, docker_runner)

    by_name = {(r.method, r.name): r for r in report.results}
    assert by_name[("greet", "empty")].status == "passed"
    failed = by_name[("greet", "ann")]
    assert failed.status == "failed"
    assert (failed.expected, failed.actual) == ("Hi, Ann!", "Hello, Ann!")
    # A component test with its dependencies constructed.
    assert by_name[("run", "archie")].status == "passed"
    assert (report.summary.passed, report.summary.failed) == (2, 1)


def test_docker_scoped_and_out_of_date_tests(tmp_path, docker_runner):
    project = make_composed(DELEGATING, greeter_with_tests())
    report, built, store = run_project(
        tmp_path,
        project,
        DemoImplementationProvider(),
        docker_runner,
        component_id="greeter",
    )
    assert {r.owner for r in report.results} == {"Greeter"}

    # Change Greeter.greet's signature after the build: its tests are out of
    # date for this build; Application's test still runs.
    greeter = next(c for c in project.components if c.id == "greeter")
    greeter.methods[0].parameters[0].type = "Integer"
    report = run_tests(project, built, store, docker_runner)
    statuses = {(r.owner, r.name): (r.status, r.error) for r in report.results}
    assert statuses[("Application", "archie")] == ("passed", None)
    assert statuses[("Greeter", "ann")][0] == "skipped"
    assert "out of date" in statuses[("Greeter", "ann")][1]


def test_docker_dataclass_tests(tmp_path, docker_runner):
    def money(cents: int, currency: str = "EUR") -> str:
        return f'Money(cents={cents}, currency="{currency}")'

    parse = {
        **MONEY["factories"][0],
        "tests": [
            {
                "name": "parse",
                "arguments": {"text": '"19.99 EUR"'},
                "expected": money(1999),
            }
        ],
    }
    add = {
        **MONEY["methods"][0],
        "tests": [
            {
                "name": "add",
                "receiver": money(1),
                "arguments": {"other": money(2)},
                "expected": money(3),
            },
            {
                "name": "currencies differ",
                "receiver": money(1),
                "arguments": {"other": money(2, "USD")},
                "expected": money(3),
            },
        ],
    }
    dataclass = {**MONEY, "factories": [parse], "methods": [add, MONEY["methods"][1]]}
    project = money_project(SUM_APP, dataclasses=[dataclass])
    report, _, _ = run_project(tmp_path, project, Scripted(MONEY_BODIES), docker_runner)

    statuses = {r.name: r for r in report.results}
    assert statuses["parse"].status == "passed"
    assert statuses["add"].status == "passed"
    assert statuses["currencies differ"].status == "error"
    assert "currency mismatch" in statuses["currencies differ"].error


def test_api_runs_tests(tmp_path, docker_runner):
    client = TestClient(create_app(tmp_path, runner=docker_runner))
    created = client.post("/projects", json={"name": "Tested"}).json()
    data = make_composed(DELEGATING, greeter_with_tests()).model_dump(mode="json")
    assert client.put(f"/projects/{created['id']}", json=data).status_code == 200
    built = client.post(f"/projects/{created['id']}/build").json()["build"]
    build_id = built["manifest"]["id"]

    report = client.post(f"/builds/{build_id}/test").json()
    assert report["summary"] == {**report["summary"], "total": 3, "passed": 3}
    one = client.post(
        f"/builds/{build_id}/test", json={"component_id": "greeter", "method": "greet"}
    ).json()
    assert one["summary"]["total"] == 2


def test_tests_change_the_cache_key_and_source_hash():
    from archie.compiler.cache import cache_key
    from archie.core.storage import source_hash

    without = make_composed(DELEGATING, GREETER)
    with_tests = make_composed(DELEGATING, greeter_with_tests())
    demo = DemoImplementationProvider()
    key = lambda p: cache_key(  # noqa: E731
        next(r for r in plan_requests(p) if r.method.name == "greet"), demo
    )
    assert key(without) != key(with_tests)
    assert source_hash(without) != source_hash(with_tests)


def test_example_word_counter_is_valid():
    from archie.core.storage import ProjectStorage

    example = Path(__file__).resolve().parents[2] / "examples" / "v0.0.9-word-counter"
    project = ProjectStorage().load(example)
    assert validate(project) == []
    tests = [t for c in project.components for m in c.methods for t in m.tests]
    assert len(tests) >= 3
