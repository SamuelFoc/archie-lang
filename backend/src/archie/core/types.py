"""Archie type expressions.

A type reference is a string:

    String | Integer | Float | Boolean | Void     built-in types
    money                                          a dataclass, by stable ID
    List[T]                                        a list of T

Dataclasses are referenced by ID (like components), so renaming a dataclass
never breaks references. Whitespace is not significant: `List[ money ]` is
normalized to `List[money]`.
"""

import re
from dataclasses import dataclass

PRIMITIVES = ("String", "Integer", "Float", "Boolean", "Void")
_DATACLASS_ID = re.compile(r"^[a-z][a-z0-9]*([-_][a-z0-9]+)*$")
_LIST = re.compile(r"^List\[(.+)\]$")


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


TypeExpr = Named | ListOf


def parse(text: str) -> TypeExpr:
    """Parse a type reference; raise ValueError if it is malformed."""
    compact = re.sub(r"\s+", "", text)
    if match := _LIST.fullmatch(compact):
        item = parse(match[1])
        if item == Named("Void"):
            raise ValueError("List[Void] is not a valid type")
        return ListOf(item)
    if compact in PRIMITIVES or _DATACLASS_ID.fullmatch(compact):
        return Named(compact)
    raise ValueError(
        f"Invalid type {text!r}: use String, Integer, Float, Boolean, Void, "
        "a dataclass ID or List[...]"
    )


def format_type(expr: TypeExpr) -> str:
    if isinstance(expr, ListOf):
        return f"List[{format_type(expr.item)}]"
    return expr.name


def normalize(text: str) -> str:
    return format_type(parse(text))


def dataclass_ids(text: str) -> list[str]:
    """Dataclass IDs referenced by a type expression."""
    expr = parse(text)
    while isinstance(expr, ListOf):
        expr = expr.item
    return [] if expr.primitive else [expr.name]


def is_list(text: str) -> bool:
    return isinstance(parse(text), ListOf)


def display(text: str, names: dict[str, str]) -> str:
    """Human-readable form: dataclass IDs replaced by their names."""

    def show(expr: TypeExpr) -> str:
        if isinstance(expr, ListOf):
            return f"List[{show(expr.item)}]"
        return expr.name if expr.primitive else names.get(expr.name, expr.name)

    return show(parse(text))
