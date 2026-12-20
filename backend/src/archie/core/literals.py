"""Python-style literal values (state initial values, settings, tests).

Only literals are allowed: numbers, strings, True/False, None (for Optional
types), lists [...], maps {"key": ...} with string keys, dataclass and error
values built from literals with keyword arguments, e.g.
`Cart(items=[], total=0.0)`, and enum values `OrderStatus.paid`. Dates,
date-times and durations are ISO strings typed by context
(`"2026-12-20"`, `"2026-12-20T14:30:00Z"`, `"PT1H30M"`); Decimals are
numbers, read exactly from the source text (`12.50`). Calls to anything
else, names, operators and other expressions are rejected: Archie has no
user-written code.

`check_literal` returns the value as plain JSON data (the run boundary's
form: dataclass values as objects, Decimals, dates and durations as
strings, enum values as their names), which the compiler turns back into
Python.
"""

import ast
import math
from decimal import Decimal
from typing import Any

from archie.core.models import Dataclass
from archie.core.models import EnumType
from archie.core.models import ErrorType
from archie.core.types import ListOf
from archie.core.types import MapOf
from archie.core.types import OptionalOf
from archie.core.types import parse
from archie.core.values import format_datetime
from archie.core.values import format_duration
from archie.core.values import parse_date
from archie.core.values import parse_datetime
from archie.core.values import parse_decimal
from archie.core.values import parse_duration

ValueType = Dataclass | EnumType | ErrorType


class LiteralError(ValueError):
    pass


def _number(node: ast.expr) -> int | float | None:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _number(node.operand)
        return None if inner is None else -inner
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    return None


def check_literal(text: str, type_ref: str, types: list[ValueType]) -> Any:
    """Parse `text` and check it against `type_ref`; raise LiteralError.
    `types` are the project's value types (dataclasses, enums, errors)."""
    if not text.strip():
        raise LiteralError("an initial value is required")
    source = text.strip()
    try:
        node = ast.parse(source, mode="eval").body
    except SyntaxError:
        raise LiteralError(f"{text!r} is not a valid literal") from None
    by_id = {t.id: t for t in types}
    return _Checker(source, by_id).check(node, parse(type_ref), type_ref)


def expected_error(
    text: str, method, types: list[ValueType]
) -> tuple[ErrorType, dict] | None:
    """If a test's expected value is an error value (`InvalidOrder(...)`) of
    an error the method declares (or InvalidValue), return the error and its
    checked fields; None for an ordinary expected value."""
    from archie.core.models import INVALID_VALUE

    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError:
        return None
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
        return None
    errors = {t.id: t for t in types if isinstance(t, ErrorType)}
    declared = [errors[e] for e in method.fails if e in errors] + [INVALID_VALUE]
    error = next((e for e in declared if e.name == node.func.id), None)
    if error is None:
        return None
    return error, check_literal(text, error.id, [*types, INVALID_VALUE])


def decimal_bound(text: str, type_ref: str) -> Decimal:
    """A field's min/max literal as a Decimal (checked against its type)."""
    value = check_literal(text, type_ref, [])
    return Decimal(str(value))


class _Checker:
    def __init__(self, source: str, by_id: dict[str, ValueType]) -> None:
        self.source = source
        self.by_id = by_id

    def check(self, node: ast.expr, expr, label: str) -> Any:
        fail = LiteralError

        if isinstance(expr, OptionalOf):
            if isinstance(node, ast.Constant) and node.value is None:
                return None
            return self.check(node, expr.item, label)

        if isinstance(node, ast.Constant) and node.value is None:
            raise fail(f"None is allowed only for Optional types, not {label}")

        if isinstance(expr, ListOf):
            if not isinstance(node, ast.List):
                raise fail(f"expected a list [...] for {label}")
            return [self.check(item, expr.item, label) for item in node.elts]

        if isinstance(expr, MapOf):
            if not isinstance(node, ast.Dict):
                raise fail(f"expected a map {{...}} for {label}")
            result = {}
            for key, value in zip(node.keys, node.values, strict=True):
                if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                    raise fail("map keys must be strings")
                result[key.value] = self.check(value, expr.value, label)
            return result

        name = expr.name
        if name == "String":
            return self.string(node, 'expected a string such as "text"')
        if name == "Boolean":
            if isinstance(node, ast.Constant) and isinstance(node.value, bool):
                return node.value
            raise fail("expected True or False")
        if name in ("Integer", "Float"):
            number = _number(node)
            if number is None or isinstance(number, bool):
                raise fail(f"expected a number for {name}")
            if name == "Integer":
                if not isinstance(number, int):
                    raise fail("expected a whole number for Integer")
                return number
            if not math.isfinite(number):
                raise fail("Float values must be finite")
            return float(number)
        if name == "Decimal":
            if _number(node) is None:
                raise fail("expected a decimal number such as 12.50 for Decimal")
            # Exact: from the source text, not the (binary) float value.
            segment = ast.get_source_segment(self.source, node) or ""
            try:
                return str(parse_decimal(segment.replace(" ", "")))
            except ValueError as exc:
                raise fail(str(exc)) from None
        if name in ("Date", "DateTime", "Duration"):
            text = self.string(node, f'expected a string such as "{_EXAMPLE[name]}"')
            try:
                if name == "Date":
                    return parse_date(text).isoformat()
                if name == "DateTime":
                    return format_datetime(parse_datetime(text))
                return format_duration(parse_duration(text))
            except ValueError as exc:
                raise fail(str(exc)) from None
        if name == "Void":
            raise fail("Void has no values")

        kind = self.by_id.get(name)
        if kind is None:
            raise fail(f"unknown type {name!r}")
        if isinstance(kind, EnumType):
            return self.enum_value(node, kind)
        return self.record(node, kind)

    @staticmethod
    def string(node: ast.expr, message: str) -> str:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        raise LiteralError(message)

    @staticmethod
    def enum_value(node: ast.expr, enum: EnumType) -> str:
        values = [v.name for v in enum.values]
        if not (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == enum.name
        ):
            raise LiteralError(
                f"expected {enum.name}.<value> ({', '.join(values) or 'no values'})"
            )
        if node.attr not in values:
            raise LiteralError(f"{enum.name} has no value {node.attr!r}")
        return node.attr

    def record(self, node: ast.expr, kind: Dataclass | ErrorType) -> dict:
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and not node.args
        ):
            raise LiteralError(
                f"expected {kind.name}(field=...) with keyword arguments only"
            )
        if node.func.id != kind.name:
            raise LiteralError(f"expected a {kind.name} value, got {node.func.id}(...)")
        given = {k.arg: k.value for k in node.keywords}
        expected = [f.name for f in kind.fields]
        if None in given or set(given) != set(expected):
            raise LiteralError(
                f"{kind.name}(...) needs exactly the fields "
                f"{', '.join(expected) or '(none)'}"
            )
        result = {}
        for f in kind.fields:
            label = f"{kind.name}.{f.name}"
            value = self.check(given[f.name], parse(f.type), label)
            check_bounds(value, f, label, LiteralError)
            result[f.name] = value
        return result


_EXAMPLE = {
    "Date": "2026-12-20",
    "DateTime": "2026-12-20T14:30:00Z",
    "Duration": "PT1H",
}


def check_bounds(value: Any, field, label: str, error=ValueError) -> None:
    """Raise `error` if a numeric field value is outside its min/max."""
    if value is None or isinstance(value, bool) or not (field.min or field.max):
        return
    number = Decimal(str(value))
    bound_type = bound_type_of(field.type)
    if field.min and number < decimal_bound(field.min, bound_type):
        raise error(f"{label} must be ≥ {field.min}")
    if field.max and number > decimal_bound(field.max, bound_type):
        raise error(f"{label} must be ≤ {field.max}")


def bound_type_of(type_ref: str) -> str:
    """The numeric type bounds are written in (Optional[T] -> T)."""
    expr = parse(type_ref)
    return expr.item.name if isinstance(expr, OptionalOf) else getattr(expr, "name", "")
