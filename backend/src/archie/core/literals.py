"""Python-style literal values (initial values of component state).

Only literals are allowed: numbers, strings, True/False, None (for Optional
types), lists [...], maps
{"key": ...} with string keys, and dataclass values built from literals with
keyword arguments, e.g. `Cart(items=[], total=0.0)`. Calls to anything else,
names, operators and other expressions are rejected: Archie has no
user-written code.

`check_literal` returns the value as plain JSON data (dataclass values as
objects with their fields), which the compiler turns back into Python.
"""

import ast
import math
from typing import Any

from archie.core.models import Dataclass
from archie.core.types import ListOf
from archie.core.types import MapOf
from archie.core.types import OptionalOf
from archie.core.types import parse


class LiteralError(ValueError):
    pass


def _number(node: ast.expr) -> int | float | None:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _number(node.operand)
        return None if inner is None else -inner
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    return None


def check_literal(text: str, type_ref: str, dataclasses: list[Dataclass]) -> Any:
    """Parse `text` and check it against `type_ref`; raise LiteralError."""
    if not text.strip():
        raise LiteralError("an initial value is required")
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError:
        raise LiteralError(f"{text!r} is not a valid literal") from None
    by_id = {d.id: d for d in dataclasses}
    return _check(node, parse(type_ref), by_id, type_ref)


def _check(node: ast.expr, expr, by_id: dict[str, Dataclass], label: str) -> Any:
    def fail(message: str) -> LiteralError:
        return LiteralError(message)

    if isinstance(expr, OptionalOf):
        if isinstance(node, ast.Constant) and node.value is None:
            return None
        return _check(node, expr.item, by_id, label)

    if isinstance(node, ast.Constant) and node.value is None:
        raise fail(f"None is allowed only for Optional types, not {label}")

    if isinstance(expr, ListOf):
        if not isinstance(node, ast.List):
            raise fail(f"expected a list [...] for {label}")
        return [_check(item, expr.item, by_id, label) for item in node.elts]

    if isinstance(expr, MapOf):
        if not isinstance(node, ast.Dict):
            raise fail(f"expected a map {{...}} for {label}")
        result = {}
        for key, value in zip(node.keys, node.values, strict=True):
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                raise fail("map keys must be strings")
            result[key.value] = _check(value, expr.value, by_id, label)
        return result

    name = expr.name
    if name == "String":
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        raise fail('expected a string such as "text"')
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
    if name == "Void":
        raise fail("Void has no values")

    dataclass = by_id.get(name)
    if dataclass is None:
        raise fail(f"unknown type {name!r}")
    if not (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.args
    ):
        raise fail(f"expected {dataclass.name}(field=...) with keyword arguments only")
    if node.func.id != dataclass.name:
        raise fail(f"expected a {dataclass.name} value, got {node.func.id}(...)")
    given = {k.arg: k.value for k in node.keywords}
    expected = [f.name for f in dataclass.fields]
    if None in given or set(given) != set(expected):
        raise fail(
            f"{dataclass.name}(...) needs exactly the fields "
            f"{', '.join(expected) or '(none)'}"
        )
    return {
        f.name: _check(
            given[f.name], parse(f.type), by_id, f"{dataclass.name}.{f.name}"
        )
        for f in dataclass.fields
    }
