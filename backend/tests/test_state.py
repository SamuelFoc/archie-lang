"""Layer 6: component state, Map[String, V], transactional serialized calls."""

import ast
import json
from pathlib import Path

import pytest
from test_dataclasses import Scripted
from test_runtime import write_build

from archie.compiler.checks import check_implementation
from archie.compiler.provider import Implementation
from archie.compiler.python_target import compile_project
from archie.compiler.python_target import plan_requests
from archie.core.literals import LiteralError
from archie.core.literals import check_literal
from archie.core.models import Dataclass
from archie.core.models import Project
from archie.core.storage import ProjectStorage
from archie.llm.prompt import build_input
from archie.services.builds import check_arguments
from archie.services.builds import validate

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "v0.0.6-cart"

BODIES = {
    ("cart", "add"): (
        "return dataclasses.replace(self, items=[*self.items, item], "
        "total=self.total + price)",
        ["dataclasses"],
    ),
    ("cart-service", "add"): (
        "cart = self.carts.get(purchase.owner, Cart(items=[], total=0.0))\n"
        "self.carts = {**self.carts, purchase.owner: "
        "cart.add(item=purchase.item, price=purchase.price)}",
        [],
    ),
    ("cart-service", "totals"): (
        "return {owner: cart.total for owner, cart in self.carts.items()}",
        [],
    ),
    ("application", "run"): (
        "for purchase in purchases:\n"
        "    self.cartService.add(purchase=purchase)\n"
        "return self.cartService.totals()",
        [],
    ),
}


def example() -> Project:
    return ProjectStorage().load(EXAMPLE)


def codes(project: Project) -> list[str]:
    return [d.code for d in validate(project)]


CART = Dataclass.model_validate(
    json.loads((EXAMPLE / "dataclasses/cart.json").read_text())
)


# --- Literals --------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "type_ref", "value"),
    [
        ("0", "Float", 0.0),
        ("-2", "Integer", -2),
        ('"EUR"', "String", "EUR"),
        ("True", "Boolean", True),
        ("[]", "List[String]", []),
        ('{"a": [1, 2]}', "Map[String, List[Integer]]", {"a": [1, 2]}),
        ('Cart(items=["x"], total=1.5)', "cart", {"items": ["x"], "total": 1.5}),
        (
            "{'ann': Cart(items=[], total=0)}",
            "Map[String, cart]",
            {"ann": {"items": [], "total": 0.0}},
        ),
    ],
)
def test_valid_literals(text, type_ref, value):
    assert check_literal(text, type_ref, [CART]) == value


@pytest.mark.parametrize(
    ("text", "type_ref", "message"),
    [
        ("", "Float", "required"),
        ("1.5", "Integer", "whole number"),
        ("1", "Boolean", "True or False"),
        ("[1]", "List[String]", "string"),
        ("{1: 2}", "Map[String, Integer]", "keys must be strings"),
        ("Cart(items=[])", "cart", "exactly the fields"),
        ("Cart([], 0.0)", "cart", "keyword arguments"),
        ("Money(cents=1)", "cart", "expected a Cart value"),
        ("len([])", "Integer", "number"),
        ("1 + 2", "Integer", "number"),
        ("[x for x in y]", "List[String]", "list"),
        ("import os", "Integer", "not a valid literal"),
    ],
)
def test_invalid_literals(text, type_ref, message):
    with pytest.raises(LiteralError, match=message):
        check_literal(text, type_ref, [CART])


# --- Model and validation -------------------------------------------------


def test_example_is_valid():
    assert validate(example()) == []


def test_names_unique_across_state_methods_and_dependencies():
    data = example().model_dump()
    service = (
        data["components"][1]
        if data["components"][1]["id"] == "cart-service"
        else data["components"][0]
    )
    service["state"].append({**service["state"][0], "name": "totals"})
    with pytest.raises(ValueError, match="collision"):
        Project.model_validate(data)


def test_state_validation():
    project = example()
    service = next(c for c in project.components if c.id == "cart-service")
    service.state[0].initial = "[]"
    service.methods[1].uses[0].name = "ghost"
    assert codes(project) == ["invalid_initial_value", "unknown_state"]


def test_dataclass_methods_have_no_state():
    project = example()
    cart = next(d for d in project.dataclasses if d.id == "cart")
    cart.methods[0].uses = [{"name": "items", "writes": False}]
    assert "state_in_dataclass" in codes(project)


def test_round_trip(tmp_path: Path):
    ProjectStorage().save(example(), tmp_path)
    assert ProjectStorage().load(tmp_path) == example()


# --- Compilation ------------------------------------------------------------


def test_generated_state_lock_and_wrapper():
    files = compile_project(example(), Scripted(BODIES)).files
    service = files["components/cart_service.py"]

    assert "import threading" in service
    assert "        self.carts = {}\n" in service
    assert "        self._archie_lock = threading.RLock()\n" in service
    assert "    def add(self, purchase: Purchase) -> None:" in service
    assert (
        "        with self._archie_lock:\n            _archie_saved = (self.carts, )"
        in service
    )
    assert "                return self._archie_add(purchase=purchase)" in service
    assert (
        "                (self.carts, ) = _archie_saved\n                raise"
        in service
    )
    assert "    def _archie_add(self, purchase: Purchase) -> None:" in service
    # Read-only: serialized, no snapshot.
    assert "    def totals(self) -> dict[str, float]:" in service
    assert "            return self._archie_totals()" in service
    app = files["components/application.py"]
    assert "_archie_lock" not in app  # No state: unchanged.
    for source in files.values():
        ast.parse(source)


def test_prompt_describes_state_and_access():
    requests = {(r.component.id, r.method.name): r for r in plan_requests(example())}
    add = build_input(requests[("cart-service", "add")])
    assert "self.carts: Map[String, Cart] = {}" in add
    assert "It may replace: carts." in add
    assert "never modify a value in place" in add
    totals = build_input(requests[("cart-service", "totals")])
    assert "It must not change state." in totals
    run = build_input(requests[("application", "run")])
    assert "add(purchase: Purchase) -> Void uses *carts" in run


def _check(method: str, body: str) -> list[str]:
    request = next(
        r
        for r in plan_requests(example())
        if (r.component.id, r.method.name) == ("cart-service", method)
    )
    return check_implementation(Implementation(body=body), request)


@pytest.mark.parametrize(
    ("method", "body", "expected"),
    [
        ("totals", "self.carts = {}\nreturn {}", "declares read-only access"),
        ("add", "self.carts['x'] = Cart(items=[], total=0.0)", "Item assignment"),
        ("add", "self.carts.update({})", "changes state in place"),
        ("add", "del self.carts['x']", "Item assignment"),
        ("totals", "self.add(purchase=None)\nreturn {}", "declare 'uses *carts'"),
    ],
)
def test_state_access_checks(method, body, expected):
    problems = _check(method, body)
    assert any(expected in p for p in problems), problems


def test_undeclared_state_access():
    project = example()
    service = next(c for c in project.components if c.id == "cart-service")
    service.methods[1].uses = []
    request = next(r for r in plan_requests(project) if r.method.name == "totals")
    problems = check_implementation(
        Implementation(body="return dict(self.carts)"), request
    )
    assert any("does not declare" in p for p in problems)


def test_valid_state_bodies_pass():
    for method in ["add", "totals"]:
        assert _check(method, BODIES[("cart-service", method)][0]) == []


def test_map_arguments():
    from archie.core.models import Parameter

    params = [Parameter(name="m", type="Map[String, Integer]")]
    assert check_arguments(params, {"m": {"a": 1}}) == {"m": {"a": 1}}
    with pytest.raises(ValueError):
        check_arguments(params, {"m": {"a": "1"}})


# --- Execution in Docker ------------------------------------------------------


def test_docker_cart(tmp_path, docker_runner):
    src = write_build(tmp_path, example(), Scripted(BODIES))
    run = json.loads((EXAMPLE / "expected.json").read_text())["runs"][0]
    result = docker_runner.run(src, run["arguments"])
    assert result.status == "success", result
    assert result.value == run["result"]


def test_docker_failed_call_leaves_state_unchanged(tmp_path, docker_runner):
    project = example()
    service = next(c for c in project.components if c.id == "cart-service")
    failing = service.methods[0].model_copy(
        update={"name": "addThenFail", "description": "Add, then fail."}
    )
    service.methods.append(failing)
    app = next(c for c in project.components if c.id == "application")
    app.methods[
        0
    ].description = "Add the first purchase, try addThenFail with the rest."
    bodies = {
        **BODIES,
        ("cart-service", "addThenFail"): (
            BODIES[("cart-service", "add")][0] + "\nraise ValueError('boom')",
            [],
        ),
        ("application", "run"): (
            "self.cartService.add(purchase=purchases[0])\n"
            "for purchase in purchases[1:]:\n"
            "    try:\n"
            "        self.cartService.addThenFail(purchase=purchase)\n"
            "    except ValueError:\n"
            "        pass\n"
            "return self.cartService.totals()",
            [],
        ),
    }
    src = write_build(tmp_path, project, Scripted(bodies))
    purchases = json.loads((EXAMPLE / "expected.json").read_text())["runs"][0][
        "arguments"
    ]
    result = docker_runner.run(src, purchases)
    assert result.status == "success", result
    assert result.value == {"ann": 1.5}  # Only the first purchase survived.
