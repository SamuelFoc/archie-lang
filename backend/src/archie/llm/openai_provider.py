"""OpenAI implementation provider (Responses API, structured output)."""

from collections.abc import Callable

from pydantic import BaseModel
from pydantic import Field

from archie.compiler.provider import Implementation
from archie.compiler.provider import ImplementationRequest
from archie.compiler.provider import ProviderError
from archie.compiler.provider import UnsupportedBehaviorError
from archie.llm.prompt import INSTRUCTIONS
from archie.llm.prompt import build_input


class GeneratedMethod(BaseModel):
    """Structured response required from the model."""

    body: str = Field(description="Python statements of the method body.")
    imports: list[str] = Field(description="Standard-library modules used.")
    problem: str | None = Field(
        description="Why the specification cannot be implemented, or null."
    )


# (instructions, input, reasoning effort) -> GeneratedMethod. Injected in tests.
Completion = Callable[[str, str, str | None], GeneratedMethod]

REASONING_EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")


class OpenAIImplementationProvider:
    name = "openai"
    label = "OpenAI"
    reasoning_efforts = REASONING_EFFORTS

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 120,
        reasoning_effort: str | None = None,
        complete: Completion | None = None,
    ) -> None:
        """reasoning_effort None means the model's default."""
        self.model = model
        self.reasoning_effort = reasoning_effort
        if complete is None:
            from openai import OpenAI

            client = OpenAI(
                api_key=api_key, base_url=base_url, timeout=timeout, max_retries=2
            )

            def complete(
                instructions: str, input: str, effort: str | None
            ) -> GeneratedMethod:
                extra = {"reasoning": {"effort": effort}} if effort else {}
                response = client.responses.parse(
                    model=model,
                    instructions=instructions,
                    input=input,
                    text_format=GeneratedMethod,
                    store=False,
                    **extra,
                )
                if response.output_parsed is None:
                    raise ProviderError("The model returned no structured output.")
                return response.output_parsed

        self._complete = complete

    def with_reasoning_effort(
        self, effort: str | None
    ) -> "OpenAIImplementationProvider":
        """A copy using another reasoning effort, sharing the same client."""
        if effort is not None and effort not in REASONING_EFFORTS:
            raise ValueError(f"Unknown reasoning effort: {effort!r}")
        copy = object.__new__(OpenAIImplementationProvider)
        copy.__dict__.update(self.__dict__, reasoning_effort=effort)
        return copy

    def implement(self, request: ImplementationRequest) -> Implementation:
        import openai

        try:
            result = self._complete(
                INSTRUCTIONS, build_input(request), self.reasoning_effort
            )
        except ProviderError:
            raise
        except openai.APIError as exc:
            raise ProviderError(_describe(exc)) from exc
        if result.problem:
            raise UnsupportedBehaviorError(result.problem)
        return Implementation(body=result.body, imports=result.imports)


def _describe(exc: Exception) -> str:
    import openai

    if isinstance(exc, openai.AuthenticationError):
        return "Authentication failed; check OPENAI_API_KEY."
    if isinstance(exc, openai.RateLimitError):
        return "Rate limit or quota exceeded."
    if isinstance(exc, openai.NotFoundError):
        return "Model not found; check ARCHIE_OPENAI_MODEL."
    if isinstance(exc, openai.APIConnectionError):
        return "Could not connect to the OpenAI API."
    status = getattr(exc, "status_code", None)
    return f"OpenAI API error{f' ({status})' if status else ''}: {exc}"
