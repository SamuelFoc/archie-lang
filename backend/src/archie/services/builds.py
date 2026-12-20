"""Validate, build and run projects. Glue between core, compiler and runtime."""

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from archie.compiler import python_target
from archie.compiler.builds import Build
from archie.compiler.builds import BuildStatistics
from archie.compiler.builds import BuildStore
from archie.compiler.builds import DataclassShape
from archie.compiler.cache import COMPILER_VERSION
from archie.compiler.generation import EventSink
from archie.compiler.provider import ImplementationProvider
from archie.core.diagnostics import Diagnostic
from archie.core.diagnostics import has_errors
from archie.core.models import Parameter
from archie.core.models import Project
from archie.core.storage import source_hash
from archie.core.types import ListOf
from archie.core.types import MapOf
from archie.core.types import OptionalOf
from archie.core.types import display
from archie.core.types import format_type
from archie.core.types import parse
from archie.core.validation import validate_project
from archie.core.values import format_datetime
from archie.core.values import format_duration
from archie.core.values import parse_date
from archie.core.values import parse_datetime
from archie.core.values import parse_decimal
from archie.core.values import parse_duration
from archie.llm.prompt import PROMPT_VERSION
from archie.runtime.docker import DockerRunner
from archie.runtime.docker import RunResult


class InvalidArgumentsError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def validate(project: Project, composition: str = "default") -> list[Diagnostic]:
    diagnostics = validate_project(project, composition)
    diagnostics += python_target.check_names(project)
    return diagnostics


@dataclass
class BuildOutcome:
    diagnostics: list[Diagnostic]
    build: Build | None


def _ignore(event: str, data: dict[str, Any]) -> None:
    pass


def build(
    project_id: str,
    project: Project,
    provider: ImplementationProvider,
    store: BuildStore,
    *,
    max_attempts: int = 3,
    workers: int = 1,
    emit: EventSink = _ignore,
    cache=None,
    regenerate: bool = False,
    composition: str = "default",
) -> BuildOutcome:
    """Validate, generate and store a build of a source snapshot. With a
    cache, unchanged method contexts reuse validated implementations."""
    import time

    started = time.monotonic()
    effort = getattr(provider, "reasoning_effort", None)
    emit(
        "build_started",
        {
            "provider": provider.label,
            "model": provider.model,
            "reasoning_effort": effort,
        },
    )
    diagnostics = validate(project, composition)
    if has_errors(diagnostics):
        emit("validation_failed", {"diagnostics": _dump(diagnostics)})
        return BuildOutcome(diagnostics=diagnostics, build=None)

    result = python_target.compile_project(
        project,
        provider,
        max_attempts=max_attempts,
        workers=workers,
        emit=emit,
        cache=cache,
        regenerate=regenerate,
        composition=composition,
    )
    diagnostics += result.diagnostics
    if has_errors(diagnostics):
        return BuildOutcome(diagnostics=diagnostics, build=None)

    root = next(c for c in project.components if c.id == project.root_component)
    entry = next(m for m in root.methods if m.name == project.entry_method)
    created = store.create(
        result.files,
        source=project.model_dump_json(indent=2) + "\n",
        project_id=project_id,
        project_name=project.name,
        provider=provider.name,
        model=provider.model,
        reasoning_effort=effort,
        provider_calls=result.attempts,
        source_hash=source_hash(project),
        method_keys=result.keys,
        statistics=BuildStatistics(
            generated=result.generated,
            cached=result.cached,
            provider_calls=result.attempts,
            failed=result.failed,
            duration_ms=int((time.monotonic() - started) * 1000),
        ),
        compiler_version=COMPILER_VERSION,
        prompt_version=PROMPT_VERSION,
        target=python_target.TARGET,
        root_component=root.id,
        entry_method=entry.name,
        entry_parameters=entry.parameters,
        entry_returns=entry.returns,
        composition=composition,
        method_signatures=python_target.method_signatures(project, composition),
        dataclasses=[
            DataclassShape(id=d.id, name=d.name, fields=d.fields)
            for d in project.dataclasses
        ]
        + [
            DataclassShape(
                id=e.id, name=e.name, fields=[], values=[v.name for v in e.values]
            )
            for e in project.enums
        ],
    )
    return BuildOutcome(diagnostics=diagnostics, build=created)


def _dump(diagnostics: list[Diagnostic]) -> list[dict[str, Any]]:
    return [d.model_dump() for d in diagnostics]


def _convert(value: Any, type_ref: str, shapes: dict[str, DataclassShape]) -> Any:
    """Return the JSON value checked against an Archie type, or raise TypeError.

    Floats accept whole JSON numbers (JSON cannot distinguish 3 from 3.0);
    booleans are never numbers. Dataclasses are JSON objects with exactly
    their fields; lists are arrays; Optional accepts null.
    """
    expr = parse(type_ref)
    if isinstance(expr, OptionalOf):
        return (
            None if value is None else _convert(value, format_type(expr.item), shapes)
        )
    if isinstance(expr, ListOf):
        if not isinstance(value, list):
            raise TypeError
        item = format_type(expr.item)
        return [_convert(v, item, shapes) for v in value]
    if isinstance(expr, MapOf):
        if not isinstance(value, dict):
            raise TypeError
        item = format_type(expr.value)
        return {k: _convert(v, item, shapes) for k, v in value.items()}
    if not expr.primitive:
        shape = shapes[expr.name]
        if getattr(shape, "values", None):  # An enum: one of its value names.
            if not isinstance(value, str) or value not in shape.values:
                raise TypeError
            return value
        if not isinstance(value, dict) or set(value) != {f.name for f in shape.fields}:
            raise TypeError
        converted = {
            f.name: _convert(value[f.name], f.type, shapes) for f in shape.fields
        }
        for f in shape.fields:
            _check_bounds(converted[f.name], f, shape.name)
        return converted
    if expr.name == "String" and isinstance(value, str):
        return value
    if expr.name == "Boolean" and isinstance(value, bool):
        return value
    if isinstance(value, bool):
        raise TypeError
    if expr.name == "Integer" and isinstance(value, int):
        return value
    if expr.name == "Float" and isinstance(value, int | float):
        if math.isfinite(value):
            return float(value)
    if expr.name == "Decimal" and isinstance(value, str | int):
        try:
            return str(parse_decimal(str(value)))
        except ValueError:
            raise TypeError from None
    if isinstance(value, str):
        try:
            if expr.name == "Date":
                return parse_date(value).isoformat()
            if expr.name == "DateTime":
                return format_datetime(parse_datetime(value))
            if expr.name == "Duration":
                return format_duration(parse_duration(value))
        except ValueError:
            raise TypeError from None
    raise TypeError


class _BoundError(TypeError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _check_bounds(value: Any, field, owner: str) -> None:
    """A dataclass field's min/max (numeric fields; None passes)."""
    if value is None or not (field.min or field.max):
        return
    from archie.core.literals import bound_type_of
    from archie.core.literals import decimal_bound

    kind = bound_type_of(field.type)
    number = Decimal(str(value))
    if field.min and number < decimal_bound(field.min, kind):
        raise _BoundError(f"{owner}.{field.name} must be ≥ {field.min}")
    if field.max and number > decimal_bound(field.max, kind):
        raise _BoundError(f"{owner}.{field.name} must be ≤ {field.max}")


def check_arguments(
    parameters: list[Parameter],
    arguments: dict[str, Any],
    dataclasses: list[DataclassShape] | None = None,
) -> dict[str, Any]:
    shapes = {d.id: d for d in dataclasses or []}
    names = {d.id: d.name for d in dataclasses or []}
    problems = []
    expected = {p.name for p in parameters}
    for extra in sorted(set(arguments) - expected):
        problems.append(f"Unexpected argument {extra!r}.")
    checked = {}
    for p in parameters:
        if p.name not in arguments:
            problems.append(f"Missing argument {p.name!r}.")
            continue
        try:
            checked[p.name] = _convert(arguments[p.name], p.type, shapes)
        except _BoundError as exc:
            problems.append(f"Argument {p.name!r}: {exc.message}.")
        except TypeError:
            problems.append(f"Argument {p.name!r} must be a {display(p.type, names)}.")
    if problems:
        raise InvalidArgumentsError(problems)
    return checked


def run(
    build_: Build, store: BuildStore, runner: DockerRunner, arguments: dict[str, Any]
) -> RunResult:
    manifest = build_.manifest
    checked = check_arguments(
        manifest.entry_parameters, arguments, manifest.dataclasses
    )
    store.verify(build_)
    return runner.run(store.source_dir(build_.manifest.id), checked)
