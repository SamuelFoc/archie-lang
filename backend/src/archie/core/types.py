"""Archie type expressions.

A type reference is a string:

    String | Integer | Float | Boolean | Void     built-in types
    money                                          a dataclass, by stable ID
    List[T]                                        a list of T
    Map[String, V]                                 string keys to V values

Dataclasses are referenced by ID (like components), so renaming a dataclass
never breaks references. Whitespace is not significant: `List[ money ]` is
normalized to `List[money]`.
"""

import re
from dataclasses import dataclass

PRIMITIVES = ("String", "Integer", "Float", "Boolean", "Void")
_DATACLASS_ID = re.compile(r"^[a-z][a-z0-9]*([-_][a-z0-9]+)*$")
_LIST = re.compile(r"^List\[(.+)\]$")
_MAP = re.compile(r"^Map\[(.+)\]$")


@dataclass(frozen=True)
class Named:
    """A built-in type or a dataclass ID."""

    name: str

    @property
    def primitive(self) -> bool:
        return self.name in PRIMITIVES


@dataclass(frozen=True)
class ListOf:
    item: "TypeExpr"


@dataclass(frozen=True)
class MapOf:
    """A map from String keys (JSON object keys are strings) to values."""

    value: "TypeExpr"


TypeExpr = Named | ListOf | MapOf


def _split_top_level(text: str) -> list[str]:
    """Split on commas that are not nested inside brackets."""
    parts, depth, start = [], 0, 0
    for i, char in enumerate(text):
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return parts


def parse(text: str) -> TypeExpr:
    """Parse a type reference; raise ValueError if it is malformed."""
    compact = re.sub(r"\s+", "", text)
    if match := _MAP.fullmatch(compact):
        parts = _split_top_level(match[1])
        if len(parts) != 2:
            raise ValueError(f"Invalid type {text!r}: use Map[String, V]")
        if parse(parts[0]) != Named("String"):
            raise ValueError("Map keys must be String")
        value = parse(parts[1])
        if value == Named("Void"):
            raise ValueError("Map values cannot be Void")
        return MapOf(value)
    if match := _LIST.fullmatch(compact):
        item = parse(match[1])
        if item == Named("Void"):
            raise ValueError("List[Void] is not a valid type")
        return ListOf(item)
    if compact in PRIMITIVES or _DATACLASS_ID.fullmatch(compact):
        return Named(compact)
    raise ValueError(
        f"Invalid type {text!r}: use String, Integer, Float, Boolean, Void, "
        "a dataclass ID, List[...] or Map[String, ...]"
    )


def format_type(expr: TypeExpr) -> str:
    if isinstance(expr, ListOf):
        return f"List[{format_type(expr.item)}]"
    if isinstance(expr, MapOf):
        return f"Map[String, {format_type(expr.value)}]"
    return expr.name


def _innermost(expr: TypeExpr) -> Named:
    while not isinstance(expr, Named):
        expr = expr.item if isinstance(expr, ListOf) else expr.value
    return expr


def normalize(text: str) -> str:
    return format_type(parse(text))


def dataclass_ids(text: str) -> list[str]:
    """Dataclass IDs referenced by a type expression."""
    inner = _innermost(parse(text))
    return [] if inner.primitive else [inner.name]


def is_list(text: str) -> bool:
    """A collection (List or Map): breaks direct containment cycles."""
    return isinstance(parse(text), ListOf | MapOf)


def display(text: str, names: dict[str, str]) -> str:
    """Human-readable form: dataclass IDs replaced by their names."""

    def show(expr: TypeExpr) -> str:
        if isinstance(expr, ListOf):
            return f"List[{show(expr.item)}]"
        if isinstance(expr, MapOf):
            return f"Map[String, {show(expr.value)}]"
        return expr.name if expr.primitive else names.get(expr.name, expr.name)

    return show(parse(text))
