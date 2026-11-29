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
    attempts: int = 0  # Provider calls made.
    keys: dict[MethodKey, str] = field(default_factory=dict)  # Cache keys.
    generated: int = 0  # Methods implemented by the provider in this build.
    cached: int = 0  # Methods reused from the cache.
    failed: int = 0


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
    cache=None,
    regenerate: bool = False,
) -> tuple[Implementation | None, Diagnostic | None, int, str | None, bool]:
    """(implementation, diagnostic, provider calls, cache key, from cache)."""
    where = _label(request)
    name = f"{request.component.name}.{request.method.name}"
    key = None
    if cache is not None:
        from archie.compiler.cache import cache_key

        key = cache_key(request, provider)
        cached = None if regenerate else cache.get(key)
        # Re-check before reuse: the checks may have become stricter.
        if cached is not None and not check_implementation(cached, request):
            emit("method_cached", where)
            return cached, None, 0, key, True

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
            return None, failure("unsupported_behavior", str(exc)), attempt, key, False
        except ProviderError as exc:
            emit("method_failed", {**where, "reason": f"Provider error: {exc}"})
            return None, failure("provider_error", str(exc)), attempt, key, False

        problems = check_implementation(impl, request)
        if not problems:
            if cache is not None and key is not None:
                cache.put(key, impl, provider)  # Only validated results.
            emit("method_completed", {**where, "attempts": attempt})
            return impl, None, attempt, key, False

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
            return None, failure("generation_failed", message), attempt, key, False
    raise AssertionError("unreachable")


def generate(
    requests: list[ImplementationRequest],
    provider: ImplementationProvider,
    *,
    max_attempts: int = 3,
    workers: int = 1,
    emit: EventSink = _ignore,
    cache=None,
    regenerate: bool = False,
) -> GenerationResult:
    """Generate every method. Methods are independent, so they may run in
    parallel; results are reported in request order."""
    emit("generation_started", {"methods": [_label(r) for r in requests]})
    result = GenerationResult()

    def run(request: ImplementationRequest):
        return _generate_one(request, provider, max_attempts, emit, cache, regenerate)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        outcomes = list(pool.map(run, requests))

    for request, (impl, diagnostic, attempts, key, from_cache) in zip(
        requests, outcomes, strict=True
    ):
        result.attempts += attempts
        if key is not None:
            result.keys[key_of(request)] = key
        if impl is not None:
            result.implementations[key_of(request)] = impl
            if from_cache:
                result.cached += 1
            else:
                result.generated += 1
        if diagnostic is not None:
            result.diagnostics.append(diagnostic)
            result.failed += 1
    emit(
        "generation_finished",
        {
            "generated": result.generated,
            "cached": result.cached,
            "failed": result.failed,
            "provider_calls": result.attempts,
        },
    )
    return result
