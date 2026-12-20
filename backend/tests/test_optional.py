"""Layer 10: Optional types."""

import json
from pathlib import Path

import pytest
from test_dataclasses import Scripted
from test_dataclasses import project as dataclass_project
from test_runtime import write_build
from test_testing import run_project

from archie.compiler.cache import cache_key
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.python_target import plan_requests
from archie.compiler.python_target import python_literal
from archie.compiler.python_target import python_type
from archie.core.literals import LiteralError
from archie.core.literals import check_literal
from archie.core.models import Parameter
from archie.core.models import Project
from archie.core.storage import ProjectStorage
from archie.core.types import breaks_containment
from archie.core.types import dataclass_ids
from archie.core.types import display
from archie.core.types import is_collection
from archie.core.types import normalize
from archie.services.builds import InvalidArgumentsError
from archie.services.builds import check_arguments
from archie.services.builds import validate

REPORT = {
    "id": "report",
    "name": "Report",
    "description": "Facts about a text.",
    "fields": [
        {"name": "words", "type": "Integer"},
        {"name": "longest", "type": "Optional[String]"},
    ],
    "factories": [
        {
            "name": "parse",
            "parameters": [{"name": "text", "type": "String"}],
            "returns": "Optional[report]",
            "description": 'Parse "words:longest"; None if there is no colon.',
            "tests": [
                {"name": "no colon", "arguments": {"text": '"x"'}, "expected": "None"},
                {
                    "name": "parsed",
                    "arguments": {"text": '"2:bb"'},
                    "expected": 'Report(words=2, longest="bb")',
                },
            ],
        }
    ],
}
NODE = {
    "id": "node",
    "name": "Node",
    "description": "A linked list of integers.",
    "fields": [
        {"name": "value", "type": "Integer"},
        {"name": "next", "type": "Optional[node]"},
    ],
    "methods": [
        {
            "name": "last",
            "returns": "Integer",
            "description": "Return the value of the last node.",
            "tests": [
                {
                    "name": "two nodes",
                    "receiver": "Node(value=1, next=Node(value=2, next=None))",
                    "arguments": {},
                    "expected": "2",
                }
            ],
        }
    ],
}
APP = {
    "id": "application",
    "name": "Application",
    "description": "Analyze an optional text.",
    "methods": [
        {
            "name": "run",
            "parameters": [{"name": "text", "type": "Optional[String]"}],
            "returns": "Optional[report]",
            "description": "None for no text; otherwise count the words and find "
            "the longest one (None for no words).",
            "tests": [
                {"name": "no text", "arguments": {"text": "None"}, "expected": "None"},
                {
                    "name": "empty",
                    "arguments": {"text": '""'},
                    "expected": "Report(words=0, longest=None)",
                },
                {
                    "name": "wrong",
                    "arguments": {"text": '"a bb"'},
                    "expected": "Report(words=2, longest=None)",
                },
            ],
        }
    ],
}
BODIES = {
    ("report", "parse"): (
        "if ':' not in text:\n"
        "    return None\n"
        "words, longest = text.split(':', 1)\n"
        "return cls(words=int(words), longest=longest)",
        [],
    ),
    ("node", "last"): (
        "node = self\nwhile node.next is not None:\n    node = node.next\n"
        "return node.value",
        [],
    ),
    ("application", "run"): (
        "if text is None:\n"
        "    return None\n"
        "words = text.split()\n"
        "return Report(words=len(words), "
        "longest=max(words, key=len) if words else None)",
        [],
    ),
}


def optional_project() -> Project:
    return dataclass_project(APP, dataclasses=[REPORT, NODE])


# --- Types and literals --------------------------------------------------


@pytest.mark.parametrize(
    ("text", "normal"),
    [
        ("Optional[ String ]", "Optional[String]"),
        ("List[Optional[money]]", "List[Optional[money]]"),
        (
            "Optional[Map[String, List[Integer]]]",
            "Optional[Map[String, List[Integer]]]",
        ),
    ],
)
def test_optional_types_normalize(text, normal):
    assert normalize(text) == normal


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Optional[Void]", "Optional[Void]"),
        ("Optional[Optional[String]]", "Optional[Optional"),
        ("Optional[]", "Invalid type"),
    ],
)
def test_invalid_optional_types(text, message):
    with pytest.raises(ValueError, match=message.replace("[", r"\[")):
        normalize(text)


def test_type_helpers():
    assert dataclass_ids("Optional[List[money]]") == ["money"]
    assert display("Optional[money]", {"money": "Money"}) == "Optional[Money]"
    assert breaks_containment("Optional[node]")
    assert not breaks_containment("node")
    assert is_collection("Optional[List[String]]")
    assert not is_collection("Optional[String]")
    assert python_type("Optional[List[node]]", {"node": "Node"}) == "list[Node] | None"
    assert python_type("List[Optional[Integer]]", {}) == "list[int | None]"


@pytest.mark.parametrize(
    ("text", "type_ref", "value"),
    [
        ("None", "Optional[String]", None),
        ('"x"', "Optional[String]", "x"),
        ("[1, None]", "List[Optional[Integer]]", [1, None]),
        ("None", "Optional[List[Integer]]", None),
        ("Report(words=1, longest=None)", "report", {"words": 1, "longest": None}),
    ],
)
def test_none_literals(text, type_ref, value):
    dataclasses = optional_project().dataclasses
    assert check_literal(text, type_ref, dataclasses) == value
    rendered = python_literal(value, type_ref, dataclasses)
    assert rendered == text.replace('"', "'")


@pytest.mark.parametrize(
    ("text", "type_ref"),
    [
        ("None", "String"),
        ("[None]", "List[Integer]"),
        ("Report(words=None, longest=None)", "report"),
    ],
)
def test_none_is_only_for_optional(text, type_ref):
    with pytest.raises(LiteralError, match="None is allowed only for Optional"):
        check_literal(text, type_ref, optional_project().dataclasses)


# --- Validation ----------------------------------------------------------


def test_optional_project_is_valid():
    """Includes a self-referential Optional field and an Optional factory."""
    assert validate(optional_project()) == []


def test_direct_self_containment_is_still_an_error():
    node = {**NODE, "fields": [{"name": "next", "type": "node"}], "methods": []}
    project = dataclass_project(APP, dataclasses=[REPORT, node])
    diagnostics = [d for d in validate(project) if d.code == "recursive_dataclass"]
    assert diagnostics and "Optional" in diagnostics[0].message


def test_factories_return_their_dataclass_or_optional_of_it():
    factory = {**REPORT["factories"][0], "returns": "List[report]", "tests": []}
    project = dataclass_project(APP, dataclasses=[{**REPORT, "factories": [factory]}])
    messages = [d.message for d in validate(project) if d.code == "factory_return"]
    assert messages == ["Factory Report.parse must return Report or Optional[Report]."]


def test_test_expectations_check_optional_types():
    method = {
        **APP["methods"][0],
        "tests": [{"name": "t", "arguments": {"text": "None"}, "expected": "0"}],
    }
    project = dataclass_project({**APP, "methods": [method]}, dataclasses=[REPORT])
    assert [d.code for d in validate(project)] == ["invalid_test"]


# --- Run boundary ---------------------------------------------------------


def test_run_arguments_accept_null_only_for_optional():
    run = optional_project().components[0].methods[0]
    assert check_arguments(run.parameters, {"text": None}) == {"text": None}
    assert check_arguments(run.parameters, {"text": "a"}) == {"text": "a"}
    with pytest.raises(InvalidArgumentsError):
        check_arguments(run.parameters, {})  # Optional is not omittable.
    shapes = optional_project().dataclasses
    node = Parameter(name="n", type="node")
    nested = {"value": 1, "next": {"value": 2, "next": None}}
    assert check_arguments([node], {"n": nested}, shapes) == {"n": nested}
    with pytest.raises(InvalidArgumentsError):
        check_arguments([node], {"n": None}, shapes)


def test_changed_dataclass_definitions_change_cache_keys():
    """Methods that use a dataclass are recompiled when it changes."""
    demo = DemoImplementationProvider()

    def keys(project):
        return {
            (r.component.id, r.method.name): cache_key(r, demo)
            for r in plan_requests(project)
        }

    before = keys(optional_project())
    project = optional_project()
    project.dataclasses[0].fields[1].type = "String"
    after = keys(project)
    assert before[("application", "run")] != after[("application", "run")]


# --- Docker -------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "value"),
    [
        (None, None),
        ("", {"words": 0, "longest": None}),
        ("a bb", {"words": 2, "longest": "bb"}),
    ],
)
def test_docker_optional_values_cross_the_boundary(
    tmp_path, docker_runner, text, value
):
    src = write_build(tmp_path, optional_project(), Scripted(BODIES))
    result = docker_runner.run(src, {"text": text})
    assert result.status == "success", result
    assert result.value == value


def test_docker_returning_none_for_a_required_type_is_an_error(tmp_path, docker_runner):
    run = ("return Report(words=None, longest=None)", [])
    bodies = {**BODIES, ("application", "run"): run}
    src = write_build(tmp_path, optional_project(), Scripted(bodies))
    result = docker_runner.run(src, {"text": "x"})
    assert result.status == "error"


def test_docker_tests_with_none(tmp_path, docker_runner):
    project = optional_project()
    report, _, _ = run_project(tmp_path, project, Scripted(BODIES), docker_runner)
    statuses = {r.name: r.status for r in report.results}
    assert statuses == {
        "no text": "passed",
        "empty": "passed",
        "wrong": "failed",
        "no colon": "passed",
        "parsed": "passed",
        "two nodes": "passed",
    }
    wrong = next(r for r in report.results if r.name == "wrong")
    assert wrong.actual == {"words": 2, "longest": "bb"}


# --- The v0.0.10 example ---------------------------------------------------

TEXT_ANALYZER = (
    Path(__file__).resolve().parents[2] / "examples" / "v0.0.10-text-analyzer"
)
REFERENCE = {
    ("word-counter", "count"): ("return len(text.split())", []),
    ("text-analyzer", "analyze"): (
        "words = text.split()\n"
        "pieces = re.split(r'[.!?]', text)\n"
        "return TextReport(\n"
        "    words=self.wordCounter.count(text=text),\n"
        "    characters=len(text),\n"
        "    sentences=sum(1 for p in pieces if p.strip()),\n"
        "    longestWord=max(words, key=len) if words else None,\n"
        ")",
        ["re"],
    ),
    ("report-formatter", "format"): (
        "longest = report.longestWord\n"
        "if longest is None:\n"
        "    longest = '(none)'\n"
        "return (f'Words: {report.words}, characters: {report.characters}, '\n"
        "        f'sentences: {report.sentences}, longest word: {longest}')",
        [],
    ),
    ("application", "run"): (
        "return self.formatter.format(report=self.analyzer.analyze(text=text))",
        [],
    ),
}


def test_docker_text_analyzer_example_is_consistent(tmp_path, docker_runner):
    """A reference implementation passes the example's tests and runs."""
    project = ProjectStorage().load(TEXT_ANALYZER)
    report, built, store = run_project(
        tmp_path, project, Scripted(REFERENCE), docker_runner
    )
    assert [r.name for r in report.results if r.status != "passed"] == []
    assert report.summary.passed == 8

    expected = json.loads((TEXT_ANALYZER / "expected.json").read_text())
    source = store.source_dir(built.manifest.id)
    for run in expected["runs"]:
        result = docker_runner.run(source, run["arguments"])
        assert result.value == run["result"]
