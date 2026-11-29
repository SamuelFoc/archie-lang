"""The ImplementationProvider interface.

The compiler owns the program structure (classes, signatures, entry point).
A provider only supplies the body of one method at a time.
"""

from dataclasses import dataclass
from dataclasses import field
from typing import Protocol

from archie.core.models import Component
from archie.core.models import Method


@dataclass(frozen=True)
class DependencyContract:
    """The public contract of a direct dependency, seen through its alias."""

    alias: str
    component_name: str
    methods: list[Method]


@dataclass(frozen=True)
class ImplementationRequest:
    """Specification and compilation context for one method.

    Only the component's own contracts and its direct dependencies' public
    contracts are included; never other components or implementations.
    """

    target: str
    component: Component
    method: Method
    dependencies: list[DependencyContract] = field(default_factory=list)


@dataclass(frozen=True)
class Implementation:
    """A method body (target-language source, unindented) and its imports."""

    body: str
    imports: list[str] = field(default_factory=list)


class UnsupportedBehaviorError(Exception):
    """The provider cannot implement the requested behavior."""


class ImplementationProvider(Protocol):
    name: str

    def implement(self, request: ImplementationRequest) -> Implementation: ...
