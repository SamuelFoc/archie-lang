"""The ImplementationProvider interface.

The compiler owns the program structure (classes, signatures, constructors,
dependency wiring, entry point). A provider only supplies the body of one
method at a time, plus the standard-library imports that body needs.
"""

from dataclasses import dataclass
from dataclasses import field
from typing import Protocol

from archie.core.models import Component
from archie.core.models import Dataclass
from archie.core.models import EnumType
from archie.core.models import ErrorType
from archie.core.models import Method


@dataclass(frozen=True)
class DependencyContract:
    """The public contract of a direct dependency, seen through its alias."""

    alias: str
    component_name: str  # Component or interface name.
    methods: list[Method]
    # "component" (a concrete component), "interface" (only the interface's
    # contract is known) or "map" (a Map[String, interface] of implementations).
    kind: str = "component"


@dataclass(frozen=True)
class Implementation:
    """A method body (target-language source, unindented) and its imports."""

    body: str
    imports: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ImplementationRequest:
    """Specification and compilation context for one method.

    Only the component's own contracts and its direct dependencies' public
    contracts are included; never other components or implementations.
    On a repair attempt, `previous` and `problems` describe the rejected
    implementation.
    """

    target: str
    # The owner of the method: a component, or a dataclass for dataclass
    # methods and factories.
    component: Component | Dataclass
    method: Method
    dependencies: list[DependencyContract] = field(default_factory=list)
    allowed_imports: tuple[str, ...] = ()
    # All dataclass definitions (methods may use any of them internally).
    dataclasses: tuple[Dataclass, ...] = ()
    # All enums and declared errors (Layer 12).
    enums: tuple[EnumType, ...] = ()
    errors: tuple[ErrorType, ...] = ()
    # A dataclass factory: no instance; receives the class as `cls`.
    factory: bool = False
    previous: Implementation | None = None
    problems: tuple[str, ...] = ()

    @property
    def owner_is_dataclass(self) -> bool:
        return isinstance(self.component, Dataclass)

    def type_names(self) -> dict[str, str]:
        """Dataclass, enum and error ID -> name, for displaying references."""
        return {t.id: t.name for t in [*self.dataclasses, *self.enums, *self.errors]}

    def error_names(self, ids) -> list[str]:
        names = {e.id: e.name for e in self.errors}
        return [names.get(i, i) for i in ids]


class UnsupportedBehaviorError(Exception):
    """The provider cannot implement the behavior as specified.

    Not retried: the specification must change.
    """


class ProviderError(Exception):
    """The provider failed (network, authentication, quota...)."""


class ImplementationProvider(Protocol):
    name: str
    label: str
    model: str | None

    def implement(self, request: ImplementationRequest) -> Implementation: ...
