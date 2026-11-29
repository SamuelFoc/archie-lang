"""Deterministic demonstration provider.

It recognizes a small, fixed set of behavior descriptions and returns
hand-written Python for each. It is not a natural-language compiler: every
other description is rejected with UnsupportedBehaviorError.
"""

import re

from archie.compiler.provider import Implementation
from archie.compiler.provider import ImplementationRequest
from archie.compiler.provider import UnsupportedBehaviorError
from archie.core.models import ArchieType

SUPPORTED_BEHAVIORS = [
    'Return the string "<text>".',
    "Return the supplied parameter.",
    "Return a friendly greeting using the supplied name.",
]

_STRING = re.compile(r'return the string "(?P<text>[^"]*)"')
_PARAMETER = re.compile(r"return the supplied (parameter|value|argument)")
_GREETING = re.compile(r"return a (friendly )?greeting using the supplied name")


def _normalize(description: str) -> str:
    text = description.strip().replace("“", '"').replace("”", '"')
    text = re.sub(r"\s+", " ", text).rstrip(".").strip()
    return text


class DemoImplementationProvider:
    name = "demo"

    def implement(self, request: ImplementationRequest) -> Implementation:
        method = request.method
        text = _normalize(method.description)
        lowered = text.lower()
        params = method.parameters

        if match := _STRING.fullmatch(lowered):
            if method.returns != ArchieType.STRING:
                raise UnsupportedBehaviorError(
                    "Returning a string requires return type String."
                )
            # Take the literal from the original text to keep its case.
            start, end = match.span("text")
            return Implementation(body=f"return {text[start:end]!r}")

        if _PARAMETER.fullmatch(lowered):
            if len(params) != 1:
                raise UnsupportedBehaviorError(
                    "Returning the supplied parameter requires exactly one parameter."
                )
            if params[0].type != method.returns:
                raise UnsupportedBehaviorError(
                    f"Parameter {params[0].name} is {params[0].type.value} but the "
                    f"method returns {method.returns.value}."
                )
            return Implementation(body=f"return {params[0].name}")

        if _GREETING.fullmatch(lowered):
            if (
                len(params) != 1
                or params[0].type != ArchieType.STRING
                or method.returns != ArchieType.STRING
            ):
                raise UnsupportedBehaviorError(
                    "A greeting requires exactly one String parameter and return "
                    "type String."
                )
            return Implementation(body=f'return f"Hello, {{{params[0].name}}}!"')

        supported = "; ".join(SUPPORTED_BEHAVIORS)
        raise UnsupportedBehaviorError(
            f"The Demo provider does not support this behavior description. "
            f"Supported descriptions: {supported}"
        )
