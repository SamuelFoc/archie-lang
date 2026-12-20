"""Run a project's declarative method tests against a build.

Tests come from the saved project; the build supplies the code. A test whose
method is missing from the build, or whose signature changed since the
build, is skipped as out of date. All tests run in one sandboxed container
(`archie_test_main.py`); every test gets freshly constructed objects.
"""

import math
import time
from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict

from archie.compiler.builds import Build
from archie.compiler.builds import BuildStore
from archie.compiler.python_target import TEST_ENTRY_FILE
from archie.compiler.python_target import method_signatures
from archie.core.literals import LiteralError
from archie.core.literals import check_literal
from archie.core.literals import expected_error
from archie.core.models import Method
from archie.core.models import MethodTest
from archie.core.models import Project
from archie.runtime.docker import DockerRunner

TestStatus = Literal["passed", "failed", "error", "skipped"]


class TestResult(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    owner_id: str
    owner: str
    method: str
    name: str
    status: TestStatus
    expected: Any = None
    actual: Any = None
    error: str | None = None
    # Display strings of declared errors: the one raised, the one expected.
    failure: str | None = None
    expected_failure: str | None = None
    duration_ms: int = 0


class TestSummary(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration_ms: int = 0


class TestReport(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    build_id: str
    composition: str
    results: list[TestResult]
    summary: TestSummary
    stderr: str = ""


def values_equal(actual: Any, expected: Any) -> bool:
    """Exact equality of JSON values; Floats within 1e-9 (relative or
    absolute). Booleans never equal numbers."""
    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(actual, int | float) and isinstance(expected, int | float):
        if isinstance(actual, int) and isinstance(expected, int):
            return actual == expected
        return math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(actual, list) and isinstance(expected, list):
        return len(actual) == len(expected) and all(
            values_equal(a, e) for a, e in zip(actual, expected, strict=True)
        )
    if isinstance(actual, dict) and isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            values_equal(actual[k], expected[k]) for k in actual
        )
    return actual == expected


def _owners(project: Project):
    """(owner, kind, method) for every testable method."""
    for c in project.components:
        for m in c.methods:
            yield c, "component", m
    for d in project.dataclasses:
        for f in d.factories:
            yield d, "factory", f
        for m in d.methods:
            yield d, "method", m


def run_tests(
    project: Project,
    build: Build,
    store: BuildStore,
    runner: DockerRunner,
    *,
    component_id: str | None = None,
    method: str | None = None,
) -> TestReport:
    started = time.monotonic()
    current = method_signatures(project, build.manifest.composition)
    built = build.manifest.method_signatures
    results: list[TestResult] = []
    calls: list[dict] = []
    pending: dict[int, tuple[TestResult, Any]] = {}

    def add(owner, m: Method, test: MethodTest, status: TestStatus, **extra):
        result = TestResult(
            owner_id=owner.id,
            owner=owner.name,
            method=m.name,
            name=test.name,
            status=status,
            **extra,
        )
        results.append(result)
        return result

    for owner, kind, m in _owners(project):
        if component_id is not None and owner.id != component_id:
            continue
        if method is not None and m.name != method:
            continue
        key = f"{owner.id}.{m.name}"
        for test in m.tests:
            if key not in built:
                add(owner, m, test, "skipped", error="not part of this build")
                continue
            if current.get(key) != built[key]:
                add(
                    owner,
                    m,
                    test,
                    "skipped",
                    error="out of date with this build: build again",
                )
                continue
            try:
                types = project.value_types()
                arguments = {
                    p.name: check_literal(test.arguments.get(p.name, ""), p.type, types)
                    for p in m.parameters
                }
                failure = (
                    expected_error(test.expected, m, types)
                    if test.expected.strip()
                    else None
                )
                expect_error = None
                expected = None
                if failure is not None:
                    error, fields = failure
                    expect_error = {"name": error.name, "fields": fields}
                elif m.returns != "Void":
                    expected = check_literal(test.expected, m.returns, types)
                receiver = (
                    check_literal(test.receiver, owner.id, types)
                    if kind == "method" and owner in project.dataclasses
                    else None
                )
            except LiteralError as exc:
                add(owner, m, test, "error", error=f"invalid test: {exc}")
                continue
            call_id = len(calls)
            calls.append(
                {
                    "id": call_id,
                    "kind": "component" if kind == "component" else kind,
                    "node": owner.id,
                    "dataclass": owner.name,
                    "method": m.name,
                    "arguments": arguments,
                    "receiver": receiver,
                    "expected": expected,
                    "expect_error": expect_error,
                }
            )
            result = add(owner, m, test, "error")
            if expect_error is not None:
                result.expected_failure = test.expected.strip()
            pending[call_id] = (result, expected)

    stderr = ""
    if calls:
        store.verify(build)
        run = runner.run(
            store.source_dir(build.manifest.id), calls, entry=TEST_ENTRY_FILE
        )
        stderr = run.stderr
        if run.status != "success" or not isinstance(run.value, list):
            for result, expected in pending.values():
                result.expected = expected
                result.error = run.error or "the test run failed"
        else:
            for outcome in run.value:
                result, expected = pending[outcome["id"]]
                result.expected = expected
                if outcome.get("failure") is not None:
                    result.failure = outcome["error"]
                    result.status = "passed" if outcome.get("matches") else "failed"
                    continue
                if not outcome["ok"]:
                    result.error = outcome["error"]
                    continue
                result.actual = outcome["value"]
                if result.expected_failure is not None:
                    result.status = "failed"  # Returned instead of failing.
                elif "matches" in outcome:
                    result.status = "passed" if outcome["matches"] else "failed"
                else:
                    result.status = (
                        "passed" if values_equal(result.actual, expected) else "failed"
                    )

    summary = TestSummary(
        total=len(results),
        passed=sum(r.status == "passed" for r in results),
        failed=sum(r.status == "failed" for r in results),
        errors=sum(r.status == "error" for r in results),
        skipped=sum(r.status == "skipped" for r in results),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    return TestReport(
        build_id=build.manifest.id,
        composition=build.manifest.composition,
        results=results,
        summary=summary,
        stderr=stderr[-20000:],
    )
