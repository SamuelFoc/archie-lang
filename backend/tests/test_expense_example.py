"""The v0.1.0 example is self-consistent: a reference implementation passes
its tests (testing composition) and its expected runs (default composition)."""

import json
from pathlib import Path

from test_dataclasses import Scripted

from archie.compiler.builds import BuildStore
from archie.core.storage import ProjectStorage
from archie.services.builds import build
from archie.services.testing import run_tests

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "v0.1.0-expense-report"

REFERENCE = {
    ("expense", "parse"): (
        "parts = [p.strip() for p in line.split(';')]\n"
        "if len(parts) != 3 or not parts[0]:\n"
        "    return None\n"
        "match = re.fullmatch(r'(\\d+)(?:\\.(\\d{1,2}))?', parts[1])\n"
        "if match is None:\n"
        "    return None\n"
        "cents = int(match[1]) * 100 + int((match[2] or '').ljust(2, '0'))\n"
        "return cls(category=parts[0].lower(), cents=cents, note=parts[2])",
        ["re"],
    ),
    ("euro-formatter", "format"): (
        "return f'{cents // 100}.{cents % 100:02d} €'",
        [],
    ),
    ("plain-formatter", "format"): ("return str(cents)", []),
    ("expense-analyzer", "summarize"): (
        "expenses = [Expense.parse(line=line) for line in lines]\n"
        "valid = [e for e in expenses if e is not None]\n"
        "totals = {}\n"
        "for e in valid:\n"
        "    totals[e.category] = totals.get(e.category, 0) + e.cents\n"
        "largest = None\n"
        "for e in valid:\n"
        "    if largest is None or e.cents > largest.cents:\n"
        "        largest = e\n"
        "return ExpenseSummary(total=sum(e.cents for e in valid), "
        "byCategory=totals, largest=largest, skipped=len(expenses) - len(valid))",
        [],
    ),
    ("report-writer", "write"): (
        "money = lambda cents: self.formatter.format(cents=cents)\n"
        "lines = [f'Total: {money(summary.total)}']\n"
        "for category in sorted(summary.byCategory):\n"
        "    lines.append(f'{category}: {money(summary.byCategory[category])}')\n"
        "largest = summary.largest\n"
        "if largest is None:\n"
        "    lines.append('Largest: (none)')\n"
        "else:\n"
        "    amount = money(largest.cents)\n"
        "    lines.append(f'Largest: {largest.category} {amount} ({largest.note})')\n"
        "lines.append(f'Skipped: {summary.skipped}')\n"
        "return '\\n'.join(lines)",
        [],
    ),
    ("application", "run"): (
        "return self.writer.write(summary=self.analyzer.summarize(lines=lines))",
        [],
    ),
}


def test_docker_expense_example_is_consistent(tmp_path, docker_runner):
    project = ProjectStorage().load(EXAMPLE)
    store = BuildStore(tmp_path / "builds")
    provider = Scripted(REFERENCE)

    testing = build("p", project, provider, store, composition="testing").build
    assert testing is not None
    report = run_tests(project, testing, store, docker_runner)
    statuses = {(r.owner, r.name): r.status for r in report.results}
    # EuroFormatter is not part of the testing build (PlainFormatter is bound).
    skipped = sorted(k for k, v in statuses.items() if v == "skipped")
    assert skipped == [("EuroFormatter", n) for n in ("cents only", "euros", "zero")]
    assert [k for k, v in statuses.items() if v not in ("passed", "skipped")] == []
    assert report.summary.passed == 11

    default = build("p", project, provider, store).build
    assert default is not None
    euro = run_tests(
        project, default, store, docker_runner, component_id="euro-formatter"
    )
    assert [r.status for r in euro.results] == ["passed"] * 3
    source = store.source_dir(default.manifest.id)
    for run in json.loads((EXAMPLE / "expected.json").read_text())["runs"]:
        assert docker_runner.run(source, run["arguments"]).value == run["result"]
