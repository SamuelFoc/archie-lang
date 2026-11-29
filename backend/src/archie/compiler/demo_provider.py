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
    "Call <dependency>.<method> with the supplied <parameters> and return its "
    "result unchanged.",
]

_STRING = re.compile(r'return the string "(?P<text>[^"]*)"')
_PARAMETER = re.compile(r"return the supplied (parameter|value|argument)")
_GREETING = re.compile(r"return a (friendly )?greeting using the supplied name")
_DELEGATE = re.compile(
    r"call (?P<alias>\w+)\.(?P<method>\w+)"
    r"( with the supplied (?P<args>\w+((, | and |, and )\w+)*))?"
    r" and return its result( unchanged)?",
    re.IGNORECASE,  # Captured identifiers keep their original case.
)


def _normalize(description: str) -> str:
    text = description.strip().replace("“", '"').replace("”", '"')
    text = re.sub(r"\s+", " ", text).rstrip(".").strip()
    return text


class DemoImplementationProvider:
    name = "demo"
    label = "Demo"
    model = None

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

        if match := _DELEGATE.fullmatch(text):
            return self._delegate(request, match)

        supported = "; ".join(SUPPORTED_BEHAVIORS)
        raise UnsupportedBehaviorError(
            f"The Demo provider does not support this behavior description. "
            f"Supported descriptions: {supported}"
        )

    def _delegate(
        self, request: ImplementationRequest, match: re.Match[str]
    ) -> Implementation:
        method = request.method
        alias, target_name = match["alias"], match["method"]
        dependency = next((d for d in request.dependencies if d.alias == alias), None)
        if dependency is None:
            raise UnsupportedBehaviorError(
                f"{alias!r} is not a declared dependency of {request.component.name}."
            )
        target = next((m for m in dependency.methods if m.name == target_name), None)
        if target is None:
            raise UnsupportedBehaviorError(
                f"{dependency.component_name} has no method {target_name!r}."
            )
        names = re.split(r", and |, | and ", match["args"]) if match["args"] else []
        own = {p.name: p for p in method.parameters}
        for name in names:
            if name not in own:
                raise UnsupportedBehaviorError(f"{name!r} is not a parameter.")
        if len(names) != len(target.parameters):
            raise UnsupportedBehaviorError(
                f"{dependency.component_name}.{target.name} takes "
                f"{len(target.parameters)} argument(s), {len(names)} supplied."
            )
        for name, param in zip(names, target.parameters, strict=True):
            if own[name].type != param.type:
                raise UnsupportedBehaviorError(
                    f"{name} is {own[name].type.value} but "
                    f"{dependency.component_name}.{target.name} expects "
                    f"{param.name}: {param.type.value}."
                )
        if target.returns != method.returns:
            raise UnsupportedBehaviorError(
                f"{dependency.component_name}.{target.name} returns "
                f"{target.returns.value} but {method.name} returns "
                f"{method.returns.value}."
            )
        args = ", ".join(
            f"{p.name}={n}" for n, p in zip(names, target.parameters, strict=True)
        )
        call = f"self.{alias}.{target.name}({args})"
        body = call if method.returns.value == "Void" else f"return {call}"
        return Implementation(body=body)
