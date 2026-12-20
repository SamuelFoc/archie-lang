"""Layer 12: Decimal/Date/DateTime/Duration, enums, constraints and errors."""

import pytest
from conftest import make_composed
from test_dataclasses import Scripted

from archie.compiler.builds import BuildStore
from archie.compiler.checks import check_implementation
from archie.compiler.provider import Implementation
from archie.compiler.python_target import plan_requests
from archie.core.literals import LiteralError
from archie.core.literals import check_literal
from archie.core.models import Project
from archie.llm.prompt import build_input
from archie.services.builds import InvalidArgumentsError
from archie.services.builds import build
from archie.services.builds import check_arguments
from archie.services.builds import run
from archie.services.builds import validate
from archie.services.testing import run_tests

ENUMS = [
    {
        "id": "order-status",
        "name": "OrderStatus",
        "description": "Where an order is.",
        "values": [{"name": "open"}, {"name": "shipped"}],
    }
]
ERRORS = [
    {
        "id": "invalid-order",
        "name": "InvalidOrder",
        "description": "The order cannot be invoiced.",
        "fields": [{"name": "reason", "type": "String"}],
    }
]
DATACLASSES = [
    {
        "id": "order-line",
        "name": "OrderLine",
        "description": "One line.",
        "fields": [
            {"name": "quantity", "type": "Integer", "min": "1"},
            {"name": "unitPrice", "type": "Decimal", "min": "0"},
        ],
    },
    {
        "id": "order",
        "name": "Order",
        "description": "An order.",
        "fields": [
            {"name": "lines", "type": "List[order-line]"},
            {"name": "status", "type": "order-status"},
            {"name": "placedAt", "type": "DateTime"},
        ],
    },
]
CALCULATOR = {
    "id": "calculator",
    "name": "Calculator",
    "description": "Totals orders.",
    "methods": [
        {
            "name": "total",
            "parameters": [{"name": "order", "type": "order"}],
            "returns": "Decimal",
            "description": "Sum of quantity * unitPrice; fails for empty or "
            "shipped orders.",
            "fails": ["invalid-order"],
            "tests": [
                {
                    "name": "two lines",
                    "arguments": {
                        "order": "Order(lines=[OrderLine(quantity=2, unitPrice=1.25),"
                        " OrderLine(quantity=1, unitPrice=0.5)], "
                        'status=OrderStatus.open, placedAt="2026-12-20T10:00:00Z")'
                    },
                    "expected": "3.00",
                },
                {
                    "name": "empty",
                    "arguments": {
                        "order": "Order(lines=[], status=OrderStatus.open, "
                        'placedAt="2026-12-20T10:00:00Z")'
                    },
                    "expected": 'InvalidOrder(reason="empty")',
                },
                {
                    "name": "wrong reason",
                    "arguments": {
                        "order": "Order(lines=[OrderLine(quantity=1, unitPrice=1)],"
                        " status=OrderStatus.shipped, "
                        'placedAt="2026-12-20T10:00:00Z")'
                    },
                    "expected": 'InvalidOrder(reason="empty")',
                },
            ],
        },
        {
            "name": "due",
            "parameters": [{"name": "order", "type": "order"}],
            "returns": "Date",
            "description": "14 days after placedAt.",
            "tests": [
                {
                    "name": "two weeks",
                    "arguments": {
                        "order": "Order(lines=[], status=OrderStatus.open, "
                        'placedAt="2026-12-20T23:30:00Z")'
                    },
                    "expected": '"2027-01-03"',
                }
            ],
        },
        {
            "name": "sloppy",
            "returns": "Duration",
            "description": "Fails with an error it does not declare.",
        },
    ],
}
APP = {
    "id": "application",
    "name": "Application",
    "description": "Entry point.",
    "dependencies": [{"name": "calculator", "target": "calculator"}],
    "methods": [
        {
            "name": "run",
            "parameters": [{"name": "order", "type": "order"}],
            "returns": "Decimal",
            "description": "Delegate to calculator.total.",
            "fails": ["invalid-order"],
        }
    ],
}
BODIES = {
    ("calculator", "total"): (
        "if not order.lines:\n"
        "    raise InvalidOrder(reason='empty')\n"
        "if order.status == OrderStatus.shipped:\n"
        "    raise InvalidOrder(reason='shipped')\n"
        "return sum((l.unitPrice * l.quantity for l in order.lines),"
        " decimal.Decimal('0'))",
        ["decimal"],
    ),
    ("calculator", "due"): (
        "return (order.placedAt + datetime.timedelta(days=14)).date()",
        ["datetime"],
    ),
    ("calculator", "sloppy"): ("return datetime.timedelta(minutes=90)", ["datetime"]),
    ("application", "run"): ("return self.calculator.total(order=order)", []),
}


def order_project(**overrides) -> Project:
    p = make_composed(APP, CALCULATOR)
    return Project.model_validate(
        {
            **p.model_dump(),
            "enums": ENUMS,
            "errors": ERRORS,
            "dataclasses": DATACLASSES,
            **overrides,
        }
    )


def codes(p: Project) -> list[str]:
    return [d.code for d in validate(p)]


# --- Literals and validation ---------------------------------------------


def test_literals_of_new_types():
    types = order_project().value_types()
    assert check_literal("12.50", "Decimal", types) == "12.50"
    assert check_literal('"2026-12-20"', "Date", types) == "2026-12-20"
    assert check_literal('"2026-12-20T10:00:00+00:00"', "DateTime", types) == (
        "2026-12-20T10:00:00Z"
    )
    assert check_literal('"PT90M"', "Duration", types) == "PT1H30M"
    assert check_literal("OrderStatus.open", "order-status", types) == "open"
    for text, type_ref in [
        ("OrderStatus.closed", "order-status"),
        ('"2026-12-20T10:00:00+01:00"', "DateTime"),
        ('"P1H"', "Duration"),
        ("OrderLine(quantity=0, unitPrice=1)", "order-line"),
    ]:
        with pytest.raises(LiteralError):
            check_literal(text, type_ref, types)


def test_project_with_errors_and_enums_is_valid():
    assert codes(order_project()) == []


def test_validation_of_errors_enums_and_constraints():
    p = order_project(
        enums=[{**ENUMS[0], "values": []}],
        errors=[{**ERRORS[0], "description": ""}],
    )
    found = codes(p)
    assert "empty_enum" in found and "missing_responsibility" in found
    bad = [
        {**DATACLASSES[0], "fields": [{"name": "q", "type": "String", "min": "1"}]},
        DATACLASSES[1],
    ]
    assert "invalid_constraint" in codes(order_project(dataclasses=bad))
    calc = {
        **CALCULATOR,
        "methods": [{**CALCULATOR["methods"][0], "fails": ["nope"]}],
    }
    p = make_composed(APP, calc)
    p = Project.model_validate(
        {**p.model_dump(), "enums": ENUMS, "errors": ERRORS, "dataclasses": DATACLASSES}
    )
    assert "unknown_error" in codes(p)


def test_undeclared_raise_is_rejected():
    request = next(
        r for r in plan_requests(order_project()) if r.method.name == "sloppy"
    )
    problems = check_implementation(
        Implementation(body="raise InvalidOrder(reason='x')"), request
    )
    assert any("not declared in fails" in p for p in problems)
    ok = check_implementation(
        Implementation(body="raise InvalidValue(message='x')"), request
    )
    assert not any("InvalidValue" in p for p in ok)


def test_prompt_lists_errors_enums_and_fails():
    request = next(
        r for r in plan_requests(order_project()) if r.method.name == "total"
    )
    prompt = build_input(request)
    assert "fails InvalidOrder" in prompt
    assert "OrderStatus: open, shipped" in prompt
    assert "InvalidOrder(reason: String)" in prompt


def test_run_arguments_check_new_types_and_bounds():
    p = order_project()
    shapes = [*p.dataclasses]
    from archie.compiler.builds import DataclassShape

    shapes = [DataclassShape(id=d.id, name=d.name, fields=d.fields) for d in shapes]
    shapes.append(
        DataclassShape(
            id="order-status", name="OrderStatus", fields=[], values=["open", "shipped"]
        )
    )
    params = p.components[0].methods[0].parameters
    good = {
        "order": {
            "lines": [{"quantity": 1, "unitPrice": "2.50"}],
            "status": "open",
            "placedAt": "2026-12-20T10:00:00Z",
        }
    }
    assert check_arguments(params, good, shapes)["order"]["lines"][0] == {
        "quantity": 1,
        "unitPrice": "2.50",
    }
    for bad in [
        {**good["order"], "status": "lost"},
        {**good["order"], "placedAt": "2026-12-20T10:00:00+02:00"},
        {**good["order"], "lines": [{"quantity": 0, "unitPrice": "1"}]},
    ]:
        with pytest.raises(InvalidArgumentsError):
            check_arguments(params, {"order": bad}, shapes)


# --- Docker --------------------------------------------------------------


@pytest.fixture
def built(tmp_path):
    project = order_project()
    store = BuildStore(tmp_path / "builds")
    outcome = build("p", project, Scripted(BODIES), store)
    assert outcome.diagnostics == [], outcome.diagnostics
    return project, outcome.build, store


def test_docker_run_success_and_declared_failure(built, docker_runner):
    _, b, store = built
    order = {
        "lines": [{"quantity": 3, "unitPrice": "0.10"}],
        "status": "open",
        "placedAt": "2026-12-20T10:00:00Z",
    }
    result = run(b, store, docker_runner, {"order": order})
    assert result.status == "success", result
    assert result.value == "0.30"
    result = run(b, store, docker_runner, {"order": {**order, "status": "shipped"}})
    assert result.status == "failed", result
    assert result.failure == {"error": "InvalidOrder", "fields": {"reason": "shipped"}}


def test_docker_tests_with_expected_errors(built, docker_runner):
    project, b, store = built
    report = run_tests(project, b, store, docker_runner)
    status = {r.name: r for r in report.results}
    assert status["two lines"].status == "passed", status["two lines"]
    assert status["empty"].status == "passed", status["empty"]
    assert status["wrong reason"].status == "failed"
    assert status["wrong reason"].failure == "InvalidOrder(reason='shipped')"
    assert status["two weeks"].status == "passed", status["two weeks"]


def test_docker_undeclared_error_is_internal(tmp_path, docker_runner):
    # Application.run no longer declares InvalidOrder, but its dependency
    # still fails with it: the runtime wrapper turns it into an internal error.
    from archie.compiler.python_target import assemble

    project = order_project()
    app = {
        **APP,
        "methods": [{**APP["methods"][0], "fails": []}],
    }
    project = Project.model_validate(
        {**project.model_dump(), "components": [app, CALCULATOR]}
    )
    impls = {k: Implementation(body=b, imports=i) for k, (b, i) in BODIES.items()}
    files = assemble(project, impls)
    src = tmp_path / "src"
    for name, text in files.items():
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_text(text)
    order = {"lines": [], "status": "open", "placedAt": "2026-12-20T10:00:00Z"}
    result = docker_runner.run(src, {"order": order})
    assert result.status == "error", result
    assert "UndeclaredError" in result.error


def test_docker_constraint_violation_inside_program(tmp_path, docker_runner):
    from archie.compiler.python_target import assemble

    project = order_project()
    impls = {k: Implementation(body=b, imports=i) for k, (b, i) in BODIES.items()}
    impls[("application", "run")] = Implementation(
        body="return OrderLine(quantity=0, unitPrice=decimal.Decimal('1')).unitPrice",
        imports=["decimal"],
    )
    files = assemble(project, impls)
    src = tmp_path / "src"
    for name, text in files.items():
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_text(text)
    order = {"lines": [], "status": "open", "placedAt": "2026-12-20T10:00:00Z"}
    result = docker_runner.run(src, {"order": order})
    assert result.status == "failed", result
    assert result.failure["error"] == "InvalidValue"
    assert "quantity must be ≥ 1" in result.failure["fields"]["message"]


def test_description_only_classes_are_valid_python():
    import ast

    from archie.compiler.python_target import render_interfaces
    from archie.compiler.python_target import render_values

    p = order_project(
        errors=[{**ERRORS[0], "fields": []}],
        interfaces=[{"id": "pricing", "name": "Pricing", "description": "Prices."}],
    )
    impls = {k: Implementation(body=b, imports=i) for k, (b, i) in BODIES.items()}
    ast.parse(render_values(p, impls))
    ast.parse(render_interfaces(p))
