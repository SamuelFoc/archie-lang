"""Generate method implementations with validation, repair and progress events."""

import dataclasses
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from dataclasses import field
from typing import Any

from archie.compiler.checks import check_implementation
from archie.compiler.provider import Implementation
from archie.compiler.provider import ImplementationProvider
from archie.compiler.provider import ImplementationRequest
from archie.compiler.provider import ProviderError
from archie.compiler.provider import UnsupportedBehaviorError
from archie.core.diagnostics import Diagnostic

MethodKey = tuple[str, str]  # (component id, method name)
EventSink = Callable[[str, dict[str, Any]], None]


def _ignore(event: str, data: dict[str, Any]) -> None:
    pass


@dataclass
class GenerationResult:
    implementations: dict[MethodKey, Implementation] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    attempts: int = 0


def key_of(request: ImplementationRequest) -> MethodKey:
    return (request.component.id, request.method.name)


def _label(request: ImplementationRequest) -> dict[str, str]:
    return {
        "component_id": request.component.id,
        "component": request.component.name,
        "method": request.method.name,
    }


def _generate_one(
    request: ImplementationRequest,
    provider: ImplementationProvider,
    max_attempts: int,
    emit: EventSink,
) -> tuple[Implementation | None, Diagnostic | None, int]:
    where = _label(request)
    name = f"{request.component.name}.{request.method.name}"

    def failure(code: str, message: str) -> Diagnostic:
        return Diagnostic(
            severity="error",
            code=code,
            message=f"{name}: {message}",
            component_id=request.component.id,
            method=request.method.name,
        )

    emit("method_started", where)
    for attempt in range(1, max_attempts + 1):
        try:
            impl = provider.implement(request)
        except UnsupportedBehaviorError as exc:
            emit("method_failed", {**where, "reason": str(exc)})
            return None, failure("unsupported_behavior", str(exc)), attempt
        except ProviderError as exc:
            emit("method_failed", {**where, "reason": f"Provider error: {exc}"})
            return None, failure("provider_error", str(exc)), attempt

        problems = check_implementation(impl, request)
        if not problems:
            emit("method_completed", {**where, "attempts": attempt})
            return impl, None, attempt

        if attempt < max_attempts:
            emit("method_repair", {**where, "attempt": attempt, "problems": problems})
            request = dataclasses.replace(
                request, previous=impl, problems=tuple(problems)
            )
        else:
            message = (
                f"Generated code was rejected after {attempt} attempt(s): "
                + " ".join(problems)
            )
            emit("method_failed", {**where, "reason": message, "problems": problems})
            return None, failure("generation_failed", message), attempt
    raise AssertionError("unreachable")


def generate(
    requests: list[ImplementationRequest],
    provider: ImplementationProvider,
    *,
    max_attempts: int = 3,
    workers: int = 1,
    emit: EventSink = _ignore,
) -> GenerationResult:
    """Generate every method. Methods are independent, so they may run in
    parallel; results are reported in request order."""
    emit("generation_started", {"methods": [_label(r) for r in requests]})
    result = GenerationResult()

    def run(request: ImplementationRequest):
        return _generate_one(request, provider, max_attempts, emit)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        outcomes = list(pool.map(run, requests))

    for request, (impl, diagnostic, attempts) in zip(requests, outcomes, strict=True):
        result.attempts += attempts
        if impl is not None:
            result.implementations[key_of(request)] = impl
        if diagnostic is not None:
            result.diagnostics.append(diagnostic)
    return result
