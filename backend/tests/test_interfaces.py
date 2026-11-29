"""Layer 7: interfaces, settings, composition (bindings, instances, maps)."""

import ast
import json
from pathlib import Path

import pytest
from test_dataclasses import Scripted
from test_runtime import write_build

from archie.compiler.checks import check_implementation
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.provider import Implementation
from archie.compiler.python_target import compile_project
from archie.compiler.python_target import plan_requests
from archie.core.graph import DependencyGraph
from archie.core.models import Project
from archie.core.storage import ProjectStorage
from archie.llm.prompt import build_input
from archie.services.builds import validate

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "v0.0.7-checkout"


def checkout() -> Project:
    return ProjectStorage().load(EXAMPLE)


def codes(project: Project) -> list[str]:
    return [d.code for d in validate(project)]


def method(name, returns, description, params=()):
    return {
        "name": name,
        "parameters": [{"name": n, "type": t} for n, t in params],
        "returns": returns,
        "description": description,
    }


def greeter_project(bound: str) -> Project:
    """Demo-provider program: Application requires the Greeter interface."""
    greet = [("name", "String")]
    return Project.model_validate(
        {
            "schema_version": 1,
            "name": "Greeters",
            "root_component": "application",
            "entry_method": "run",
            "interfaces": [
                {
                    "id": "greeter",
                    "name": "Greeter",
                    "description": "Greet people.",
                    "methods": [method("greet", "String", "Greet the person.", greet)],
                }
            ],
            "components": [
                {
                    "id": "friendly-greeter",
                    "name": "FriendlyGreeter",
                    "description": "Friendly.",
                    "implements": ["greeter"],
                    "methods": [
                        method(
                            "greet",
                            "String",
                            "Return a friendly greeting using the supplied name.",
                            greet,
                        )
                    ],
                },
                {
                    "id": "formal-greeter",
                    "name": "FormalGreeter",
                    "description": "Formal.",
                    "implements": ["greeter"],
                    "methods": [
                        method(
                            "greet", "String", 'Return the string "Good day".', greet
                        )
                    ],
                },
                {
                    "id": "application",
                    "name": "Application",
                    "description": "Entry.",
                    "dependencies": [{"name": "greeter", "target": "greeter"}],
                    "methods": [
                        method(
                            "run",
                            "String",
                            "Call greeter.greet with the supplied name and return its "
                            "result unchanged.",
                            greet,
                        )
                    ],
                },
            ],
            "composition": {"bindings": [{"type": "greeter", "target": bound}]},
        }
    )


# --- Storage ---------------------------------------------------------------


def test_example_is_valid_and_round_trips(tmp_path):
    project = checkout()
    assert validate(project) == []
    ProjectStorage().save(project, tmp_path)
    assert (tmp_path / "composition.json").is_file()
    assert (tmp_path / "interfaces" / "discount-policy.json").is_file()
    assert ProjectStorage().load(tmp_path) == project


def test_empty_composition_has_no_file(tmp_path):
    project = greeter_project("friendly-greeter")
    project.composition.bindings = []
    ProjectStorage().save(project, tmp_path)
    assert not (tmp_path / "composition.json").exists()


def test_legacy_component_id_is_read_as_target():
    from archie.core.models import Dependency

    assert (
        Dependency.model_validate({"name": "g", "component_id": "greeter"}).target
        == "greeter"
    )


# --- Validation ------------------------------------------------------------


def test_unbound_interface():
    project = greeter_project("friendly-greeter")
    project.composition.bindings = []
    assert codes(project) == ["unbound_interface"]


def test_binding_must_implement_the_interface():
    project = greeter_project("friendly-greeter")
    project.components[0].implements = []
    assert codes(project) == ["binding_mismatch"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda m: m.update(name="hello"), "missing method greet"),
        (lambda m: m["parameters"][0].update(name="who"), "must have the signature"),
        (lambda m: m.update(returns="Integer"), "must have the signature"),
        (lambda m: m.update(visibility="private"), "must be public"),
    ],
)
def test_interface_conformance(change, message):
    data = greeter_project("friendly-greeter").model_dump()
    change(data["components"][0]["methods"][0])
    diagnostics = validate(Project.model_validate(data))
    assert any(
        d.code == "interface_mismatch" and message in d.message for d in diagnostics
    ), diagnostics


def test_composition_validation():
    project = checkout()
    instance = project.composition.instances[0]
    instance.settings = {"percent": "1.5", "ghost": "1"}
    project.composition.bindings.append(project.composition.bindings[0].model_copy())
    found = codes(project)
    assert "invalid_setting" in found
    assert "unknown_setting" in found
    assert "duplicate_binding" in found


def test_only_interfaces_can_be_bound():
    project = checkout()
    project.composition.bindings[0].type = "checkout"
    assert "invalid_binding" in codes(project)


def test_interfaces_are_not_value_types():
    project = checkout()
    project.components[-1].methods[0].returns = "discount-policy"
    messages = [d.message for d in validate(project)]
    assert any("Interfaces are not value types" in m for m in messages)


def test_cycles_through_bindings():
    project = greeter_project("friendly-greeter")
    friendly = project.components[0]
    friendly.dependencies = [{"name": "app", "target": "application"}]
    assert "circular_dependency" in codes(project)


def test_graph_follows_bindings():
    graph = DependencyGraph(checkout())
    assert {(e.consumer, e.dependency) for e in graph.edges} == {
        ("checkout", "percent-discount"),
        ("application", "checkout"),
    }
    assert "no-discount" not in graph.reachable_from_root()


# --- Compilation ------------------------------------------------------------


CHECKOUT_BODIES = {
    ("no-discount", "discount"): ("return 0.0", []),
    ("percent-discount", "discount"): (
        "return order.subtotal * self.percent / 100",
        [],
    ),
    ("checkout", "total"): (
        "net = order.subtotal - self.discounts.discount(order=order)\n"
        "return round(net * (1 + self.taxPercent / 100), 2)",
        [],
    ),
    ("application", "run"): (
        "return self.checkout.total(order=Order(subtotal=subtotal))",
        [],
    ),
}


def test_generated_interfaces_settings_and_construction():
    files = compile_project(checkout(), Scripted(CHECKOUT_BODIES)).files

    interfaces = files["archie_interfaces.py"]
    assert "class DiscountPolicy(typing.Protocol):" in interfaces
    assert "    def discount(self, order: Order) -> float:" in interfaces

    percent = files["components/percent_discount.py"]
    assert "def __init__(self, *, percent: int = 10) -> None:" in percent
    assert "self.percent = percent  # setting (read-only)" in percent

    checkout_source = files["components/checkout.py"]
    assert "from archie_interfaces import DiscountPolicy" in checkout_source
    assert (
        "def __init__(self, discounts: DiscountPolicy, *, taxPercent: int = 21)"
        in checkout_source
    )

    entry = files["archie_main.py"]
    assert (
        "_n_summer_sale = _c_percent_discount.PercentDiscount(percent=20)"
        "  # instance summerSale" in entry
    )
    assert "_n_checkout = _c_checkout.Checkout(discounts=_n_summer_sale)" in entry
    assert "no_discount" not in entry  # Not bound, not reachable: not built.
    for source in files.values():
        ast.parse(source)


def test_consumers_see_only_the_interface():
    requests = {(r.component.id, r.method.name): r for r in plan_requests(checkout())}
    prompt = build_input(requests[("checkout", "total")])
    assert "self.discounts: DiscountPolicy (an interface" in prompt
    assert "PercentDiscount" not in prompt
    own = build_input(requests[("percent-discount", "discount")])
    assert "self.percent: Integer (default 10)" in own


def test_settings_are_read_only():
    request = next(
        r for r in plan_requests(checkout()) if r.component.id == "percent-discount"
    )
    problems = check_implementation(
        Implementation(body="self.percent = 5\nreturn 0.0"), request
    )
    assert any("settings are read-only" in p for p in problems)
    assert (
        check_implementation(
            Implementation(body=CHECKOUT_BODIES[("percent-discount", "discount")][0]),
            request,
        )
        == []
    )


def _pricing_project() -> Project:
    data = checkout().model_dump()
    # Only the discount components; Checkout would need an unbound DiscountPolicy.
    data["components"] = [
        c for c in data["components"] if c["id"] in {"no-discount", "percent-discount"}
    ]
    data["components"].append(
        {
            "id": "application",
            "name": "Application",
            "description": "Price by plan.",
            "dependencies": [
                {"name": "policies", "target": "Map[String, discount-policy]"}
            ],
            "methods": [
                method(
                    "run",
                    "Float",
                    "Return the subtotal minus the discount of the plan's policy.",
                    [("plan", "String"), ("subtotal", "Float")],
                )
            ],
        }
    )
    data["composition"] = {
        "instances": [
            {
                "id": "staff",
                "name": "staff",
                "component": "percent-discount",
                "settings": {"percent": "30"},
            }
        ],
        "bindings": [
            {
                "type": "Map[String, discount-policy]",
                "targets": {
                    "basic": "no-discount",
                    "premium": "percent-discount",
                    "employee": "staff",
                },
            }
        ],
    }
    return Project.model_validate(data)


def test_map_binding_generation_and_checks():
    project = _pricing_project()
    assert validate(project) == []
    files = compile_project(
        project,
        Scripted({**CHECKOUT_BODIES, ("application", "run"): ("return 0.0", [])}),
    ).files
    entry = files["archie_main.py"]
    assert (
        "policies={'basic': _n_no_discount, 'premium': _n_percent_discount, "
        "'employee': _n_staff}" in entry
    )
    app = files["components/application.py"]
    assert "policies: dict[str, DiscountPolicy]" in app
    run = next(r for r in plan_requests(project) if r.component.id == "application")
    assert "dict[str, DiscountPolicy] (a map" in build_input(run)
    body = (
        "policy = self.policies.get(plan, self.policies['basic'])\n"
        "return subtotal - policy.discount(order=Order(subtotal=subtotal))"
    )
    assert check_implementation(Implementation(body=body), run) == []


# --- Execution in Docker -------------------------------------------------------


def test_docker_switching_the_binding_changes_behavior(tmp_path, docker_runner):
    demo = DemoImplementationProvider()
    friendly = write_build(
        tmp_path / "friendly", greeter_project("friendly-greeter"), demo
    )
    formal = write_build(tmp_path / "formal", greeter_project("formal-greeter"), demo)
    assert docker_runner.run(friendly, {"name": "Archie"}).value == "Hello, Archie!"
    assert docker_runner.run(formal, {"name": "Archie"}).value == "Good day"


def test_docker_checkout_example(tmp_path, docker_runner):
    src = write_build(tmp_path, checkout(), Scripted(CHECKOUT_BODIES))
    for run in json.loads((EXAMPLE / "expected.json").read_text())["runs"]:
        result = docker_runner.run(src, run["arguments"])
        assert result.status == "success", result
        assert result.value == run["result"]


def test_docker_map_binding(tmp_path, docker_runner):
    bodies = {
        **CHECKOUT_BODIES,
        ("application", "run"): (
            "policy = self.policies.get(plan, self.policies['basic'])\n"
            "return subtotal - policy.discount(order=Order(subtotal=subtotal))",
            [],
        ),
    }
    src = write_build(tmp_path, _pricing_project(), Scripted(bodies))
    results = {
        plan: docker_runner.run(src, {"plan": plan, "subtotal": 100.0}).value
        for plan in ["basic", "premium", "employee", "unknown"]
    }
    assert results == {
        "basic": 100.0,
        "premium": 90.0,
        "employee": 70.0,
        "unknown": 100.0,
    }
