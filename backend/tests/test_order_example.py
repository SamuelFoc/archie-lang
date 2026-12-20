"""The v0.1.1 example is self-consistent: a reference implementation passes
its tests and its expected runs, including the declared failure."""

import json
from pathlib import Path

from test_dataclasses import Scripted

from archie.compiler.builds import BuildStore
from archie.core.storage import ProjectStorage
from archie.services.builds import build
from archie.services.builds import run
from archie.services.testing import run_tests

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "v0.1.1-order-calculator"

REFERENCE = {
    ("invoice-calculator", "invoice"): (
        "if not order.lines:\n"
        "    raise InvalidOrder(reason='empty')\n"
        "if order.status == OrderStatus.shipped:\n"
        "    raise InvalidOrder(reason='shipped')\n"
        "subtotal = sum((l.unitPrice * l.quantity for l in order.lines), "
        "decimal.Decimal('0'))\n"
        "cents = decimal.Decimal('0.01')\n"
        "vat = (subtotal * self.vatRate).quantize(\n"
        "    cents, rounding=decimal.ROUND_HALF_UP)\n"
        "return Invoice(subtotal=subtotal, vat=vat, total=subtotal + vat, "
        "dueDate=(order.placedAt + self.paymentTerm).date())",
        ["decimal"],
    ),
    ("invoice-formatter", "format"): (
        "cents = decimal.Decimal('0.01')\n"
        "money = lambda d: str(d.quantize(cents))\n"
        "return '\\n'.join([f'Subtotal: {money(invoice.subtotal)}', "
        "f'VAT: {money(invoice.vat)}', f'Total: {money(invoice.total)}', "
        "f'Due: {invoice.dueDate.isoformat()}'])",
        ["decimal"],
    ),
    ("application", "run"): (
        "return self.formatter.format(invoice=self.calculator.invoice(order=order))",
        [],
    ),
}


def test_docker_order_example_is_consistent(tmp_path, docker_runner):
    project = ProjectStorage().load(EXAMPLE)
    store = BuildStore(tmp_path / "builds")
    built = build("p", project, Scripted(REFERENCE), store).build
    assert built is not None
    report = run_tests(project, built, store, docker_runner)
    assert [(r.name, r.status) for r in report.results if r.status != "passed"] == []
    assert report.summary.passed == 7

    spec = json.loads((EXAMPLE / "expected.json").read_text())
    for case in spec["runs"]:
        result = run(built, store, docker_runner, case["arguments"])
        assert result.value == case["result"], result
    for case in spec["failures"]:
        result = run(built, store, docker_runner, case["arguments"])
        assert result.status == "failed" and result.failure == case["failure"]
