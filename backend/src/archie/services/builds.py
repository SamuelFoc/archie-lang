"""Validate, build and run projects. Glue between core, compiler and runtime."""

import math
from dataclasses import dataclass
from typing import Any

from archie.compiler import python_target
from archie.compiler.builds import Build
from archie.compiler.builds import BuildStore
from archie.compiler.generation import EventSink
from archie.compiler.provider import ImplementationProvider
from archie.core.diagnostics import Diagnostic
from archie.core.diagnostics import has_errors
from archie.core.models import ArchieType
from archie.core.models import Parameter
from archie.core.models import Project
from archie.core.validation import validate_project
from archie.runtime.docker import DockerRunner
from archie.runtime.docker import RunResult


class InvalidArgumentsError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def validate(project: Project) -> list[Diagnostic]:
    diagnostics = validate_project(project)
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
) -> BuildOutcome:
    """Validate, generate and store a build of a source snapshot."""
    effort = getattr(provider, "reasoning_effort", None)
    emit(
        "build_started",
        {
            "provider": provider.label,
            "model": provider.model,
            "reasoning_effort": effort,
        },
    )
    diagnostics = validate(project)
    if has_errors(diagnostics):
        emit("validation_failed", {"diagnostics": _dump(diagnostics)})
        return BuildOutcome(diagnostics=diagnostics, build=None)

    result = python_target.compile_project(
        project, provider, max_attempts=max_attempts, workers=workers, emit=emit
    )
    diagnostics += result.diagnostics
    if has_errors(diagnostics):
        return BuildOutcome(diagnostics=diagnostics, build=None)

    root = next(c for c in project.components if c.id == project.root_component)
    entry = next(m for m in root.methods if m.name == project.entry_method)
    created = store.create(
        result.files,
        project_id=project_id,
        project_name=project.name,
        provider=provider.name,
        model=provider.model,
        reasoning_effort=effort,
        provider_calls=result.attempts,
        target=python_target.TARGET,
        root_component=root.id,
        entry_method=entry.name,
        entry_parameters=entry.parameters,
        entry_returns=entry.returns,
    )
    return BuildOutcome(diagnostics=diagnostics, build=created)


def _dump(diagnostics: list[Diagnostic]) -> list[dict[str, Any]]:
    return [d.model_dump() for d in diagnostics]


def _matches(value: Any, archie_type: ArchieType) -> Any:
    """Return the value converted to the declared type, or raise TypeError."""
    if archie_type == ArchieType.STRING and isinstance(value, str):
        return value
    if archie_type == ArchieType.BOOLEAN and isinstance(value, bool):
        return value
    if isinstance(value, bool):
        raise TypeError
    if archie_type == ArchieType.INTEGER and isinstance(value, int):
        return value
    if archie_type == ArchieType.FLOAT and isinstance(value, int | float):
        # JSON cannot distinguish 3 from 3.0, so whole numbers are accepted.
        if math.isfinite(value):
            return float(value)
    raise TypeError


def check_arguments(
    parameters: list[Parameter], arguments: dict[str, Any]
) -> dict[str, Any]:
    problems = []
    names = {p.name for p in parameters}
    for extra in sorted(set(arguments) - names):
        problems.append(f"Unexpected argument {extra!r}.")
    checked = {}
    for p in parameters:
        if p.name not in arguments:
            problems.append(f"Missing argument {p.name!r}.")
            continue
        try:
            checked[p.name] = _matches(arguments[p.name], p.type)
        except TypeError:
            problems.append(f"Argument {p.name!r} must be a {p.type.value}.")
    if problems:
        raise InvalidArgumentsError(problems)
    return checked


def run(
    build_: Build, store: BuildStore, runner: DockerRunner, arguments: dict[str, Any]
) -> RunResult:
    checked = check_arguments(build_.manifest.entry_parameters, arguments)
    return runner.run(store.source_dir(build_.manifest.id), checked)
