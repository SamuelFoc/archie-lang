"""Layer 5: dataclasses and List[T]."""

import ast
from pathlib import Path

import pytest
from conftest import make_composed
from test_runtime import write_build

from archie.compiler.checks import check_implementation
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.provider import Implementation
from archie.compiler.python_target import compile_project
from archie.compiler.python_target import plan_requests
from archie.core.models import Project
from archie.core.storage import ProjectStorage
from archie.core.types import display
from archie.core.types import normalize
from archie.llm.prompt import build_input
from archie.services.builds import InvalidArgumentsError
from archie.services.builds import check_arguments
from archie.services.builds import validate

MONEY = {
    "id": "money",
    "name": "Money",
    "description": "An amount of money in one currency.",
    "fields": [
        {"name": "cents", "type": "Integer"},
        {"name": "currency", "type": "String"},
    ],
    "factories": [
        {
            "name": "parse",
            "parameters": [{"name": "text", "type": "String"}],
            "returns": "money",
            "description": 'Parse "19.99 EUR" into cents and currency.',
        }
    ],
    "methods": [
        {
            "name": "add",
            "parameters": [{"name": "other", "type": "money"}],
            "returns": "money",
            "description": "Return the sum; fail if the currencies differ.",
        },
        {
            "name": "format",
            "returns": "String",
            "description": 'Return the amount as "19.99 EUR".',
        },
    ],
}
SUM_APP = {
    "id": "application",
    "name": "Application",
    "description": "Add up amounts.",
    "methods": [
        {
            "name": "run",
            "parameters": [{"name": "amounts", "type": "List[String]"}],
            "returns": "String",
            "description": "Parse each amount with Money.parse, add them and "
            "return the formatted total.",
        }
    ],
}


def project(*components: dict, dataclasses: list[dict]) -> Project:
    p = make_composed(*components)
    return Project.model_validate({**p.model_dump(), "dataclasses": dataclasses})


def codes(p: Project) -> list[str]:
    return [d.code for d in validate(p)]


class Scripted:
    name = "scripted"
    label = "Scripted"
    model = None

    def __init__(self, bodies: dict[tuple[str, str], tuple[str, list[str]]]) -> None:
        self.bodies = bodies
        self.requests = []

    def implement(self, request):
        self.requests.append(request)
        body, imports = self.bodies[(request.component.id, request.method.name)]
        return Implementation(body=body, imports=imports)


MONEY_BODIES = {
    ("money", "parse"): (
        "amount, currency = text.split()\n"
        "units, _, fraction = amount.partition('.')\n"
        "return cls(cents=int(units) * 100 + int((fraction + '00')[:2]), "
        "currency=currency)",
        [],
    ),
    ("money", "add"): (
        "if other.currency != self.currency:\n"
        "    raise ValueError('currency mismatch')\n"
        "return dataclasses.replace(self, cents=self.cents + other.cents)",
        ["dataclasses"],
    ),
    ("money", "format"): (
        "return f'{self.cents // 100}.{self.cents % 100:02d} {self.currency}'",
        [],
    ),
    ("application", "run"): (
        "total = Money.parse(text=amounts[0])\n"
        "for amount in amounts[1:]:\n"
        "    total = total.add(other=Money.parse(text=amount))\n"
        "return total.format()",
        [],
    ),
}


# --- Types ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "normal"),
    [
        ("String", "String"),
        ("List[ money ]", "List[money]"),
        ("List[List[Integer]]", "List[List[Integer]]"),
    ],
)
def test_type_normalization(text, normal):
    assert normalize(text) == normal


@pytest.mark.parametrize(
    "text", ["String!", "List[Void]", "Map[String]", "List[", "Money"]
)
def test_invalid_types(text):
    with pytest.raises(ValueError):
        normalize(text)


def test_display_uses_names():
    assert display("List[money]", {"money": "Money"}) == "List[Money]"


# --- Persistence ---------------------------------------------------------


def test_dataclasses_round_trip(tmp_path: Path):
    p = project(SUM_APP, dataclasses=[MONEY])
    storage = ProjectStorage()

    storage.save(p, tmp_path)

    assert (tmp_path / "dataclasses" / "money.json").is_file()
    assert storage.load(tmp_path) == p

    p.dataclasses = []
    storage.save(p, tmp_path)
    assert not (tmp_path / "dataclasses" / "money.json").exists()


def test_projects_without_dataclasses_have_no_directory(tmp_path: Path):
    ProjectStorage().save(make_composed(SUM_APP), tmp_path)
    assert not (tmp_path / "dataclasses").exists()
    assert ProjectStorage().load(tmp_path).dataclasses == []


def test_duplicate_member_names_are_structural():
    bad = {**MONEY, "methods": [{**MONEY["methods"][1], "name": "cents"}]}
    with pytest.raises(ValueError, match="Duplicate field, factory or method name"):
        project(SUM_APP, dataclasses=[bad])


# --- Validation ----------------------------------------------------------


def test_money_project_is_valid():
    assert validate(project(SUM_APP, dataclasses=[MONEY])) == []


def test_unknown_types_and_components_as_types():
    app = {**SUM_APP, "methods": [{**SUM_APP["methods"][0], "returns": "price"}]}
    assert codes(project(app, dataclasses=[MONEY])) == ["unknown_type"]
    app = {**SUM_APP, "methods": [{**SUM_APP["methods"][0], "returns": "application"}]}
    messages = [d.message for d in validate(project(app, dataclasses=[MONEY]))]
    assert "Components are not value types" in messages[0]


def test_factory_must_return_its_dataclass():
    bad = {**MONEY, "factories": [{**MONEY["factories"][0], "returns": "String"}]}
    assert codes(project(SUM_APP, dataclasses=[bad])) == ["factory_return"]


def test_type_names_are_unique():
    clash = {**MONEY, "name": "Application"}
    assert "duplicate_component_name" in codes(project(SUM_APP, dataclasses=[clash]))
    builtin = {**MONEY, "name": "String"}
    assert "duplicate_component_name" in codes(project(SUM_APP, dataclasses=[builtin]))


def test_recursive_dataclasses():
    node = {
        "id": "node",
        "name": "Node",
        "description": "A tree node.",
        "fields": [{"name": "parent", "type": "node"}],
    }
    assert codes(project(SUM_APP, dataclasses=[node])) == ["recursive_dataclass"]
    tree = {**node, "fields": [{"name": "children", "type": "List[node]"}]}
    assert codes(project(SUM_APP, dataclasses=[tree])) == []


def test_python_reserved_dataclass_names():
    assert "invalid_python_name" in codes(
        project(SUM_APP, dataclasses=[{**MONEY, "name": "math"}])
    )


# --- Compilation ---------------------------------------------------------


def test_generated_values_module():
    p = project(SUM_APP, dataclasses=[MONEY])
    result = compile_project(p, Scripted(MONEY_BODIES))

    assert result.diagnostics == []
    values = result.files["archie_values.py"]
    assert "@dataclasses.dataclass(frozen=True)\nclass Money:" in values
    assert "    cents: int\n    currency: str\n" in values
    assert "    @classmethod\n    def parse(cls, text: str) -> Money:" in values
    assert "    def add(self, other: Money) -> Money:" in values
    app = result.files["components/application.py"]
    assert "from archie_values import Money\n" in app
    assert "def run(self, amounts: list[str]) -> str:" in app
    entry = result.files["archie_main.py"]
    assert "import archie_values as _v" in entry
    assert "PARAMETERS = {'amounts': list[str]}" in entry
    for source in result.files.values():
        ast.parse(source)


def test_requests_and_prompt_include_dataclasses():
    p = project(SUM_APP, dataclasses=[MONEY])
    requests = {(r.component.id, r.method.name): r for r in plan_requests(p)}

    assert requests[("money", "parse")].factory is True
    run_prompt = build_input(requests[("application", "run")])
    assert "Money(cents: Integer, currency: String)" in run_prompt
    assert "factory Money.parse(text: String) -> Money" in run_prompt
    assert "method add(other: Money) -> Money" in run_prompt
    parse_prompt = build_input(requests[("money", "parse")])
    assert "Factory of dataclass Money" in parse_prompt
    assert "def parse(cls, text: str) -> Money" in parse_prompt


def test_dataclass_methods_cannot_mutate():
    p = project(SUM_APP, dataclasses=[MONEY])
    add = next(r for r in plan_requests(p) if r.method.name == "add")

    problems = check_implementation(
        Implementation(body="self.cents += 1\nreturn self"), add
    )
    assert any("dataclasses are immutable" in x for x in problems)
    ok = check_implementation(
        Implementation(body=MONEY_BODIES[("money", "add")][0], imports=["dataclasses"]),
        add,
    )
    assert ok == []


def test_argument_checks_for_structured_values():
    from archie.compiler.builds import DataclassShape
    from archie.core.models import DataclassField
    from archie.core.models import Parameter

    shapes = [
        DataclassShape(
            id="money",
            name="Money",
            fields=[
                DataclassField(name="cents", type="Integer"),
                DataclassField(name="currency", type="String"),
            ],
        )
    ]
    params = [Parameter(name="prices", type="List[money]")]
    good = {"prices": [{"cents": 1, "currency": "EUR"}]}
    assert check_arguments(params, good, shapes) == good
    for bad in [
        {"prices": {"cents": 1}},
        {"prices": [{"cents": "1", "currency": "EUR"}]},
        {"prices": [{"cents": 1}]},
    ]:
        with pytest.raises(InvalidArgumentsError, match="must be a List\\[Money\\]"):
            check_arguments(params, bad, shapes)


# --- Execution in Docker -------------------------------------------------


def test_docker_money_sum(tmp_path, docker_runner):
    src = write_build(
        tmp_path, project(SUM_APP, dataclasses=[MONEY]), Scripted(MONEY_BODIES)
    )
    result = docker_runner.run(src, {"amounts": ["19.99 EUR", "0.01 EUR"]})
    assert result.status == "success", result
    assert result.value == "20.00 EUR"


def test_docker_dataclass_round_trip(tmp_path, docker_runner):
    """Dataclass in, dataclass out: JSON is decoded to and encoded from Money."""
    echo = {
        "id": "application",
        "name": "Application",
        "description": "Echo.",
        "methods": [
            {
                "name": "run",
                "parameters": [{"name": "prices", "type": "List[money]"}],
                "returns": "List[money]",
                "description": "Return the supplied parameter.",
            }
        ],
    }
    plain = {**MONEY, "factories": [], "methods": []}
    src = write_build(
        tmp_path, project(echo, dataclasses=[plain]), DemoImplementationProvider()
    )
    value = [{"cents": 1999, "currency": "EUR"}]
    result = docker_runner.run(src, {"prices": value})
    assert result.status == "success", result
    assert result.value == value


def test_docker_return_type_is_checked_for_dataclasses(tmp_path, docker_runner):
    bodies = {**MONEY_BODIES, ("application", "run"): ("return 'not money'", [])}
    app = {**SUM_APP, "methods": [{**SUM_APP["methods"][0], "returns": "money"}]}
    src = write_build(tmp_path, project(app, dataclasses=[MONEY]), Scripted(bodies))
    result = docker_runner.run(src, {"amounts": ["1.00 EUR"]})
    assert result.status == "error"
    assert "must return Money" in result.error


def test_legacy_constructors_key_is_read_as_factories():
    from archie.core.models import Dataclass

    legacy = {**MONEY, "constructors": MONEY["factories"]}
    del legacy["factories"]
    d = Dataclass.model_validate(legacy)
    assert [f.name for f in d.factories] == ["parse"]
    assert "constructors" not in d.model_dump()
