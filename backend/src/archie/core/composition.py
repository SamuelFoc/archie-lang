"""Resolving dependencies through the composition.

A dependency target is one of:

- a component ID: that component's default instance;
- a named instance ID (`instance userCache = Cache(maxSize=100)`);
- an interface ID: whatever the composition binds it to;
- `Map[String, <interface id>]`: the map the composition binds.

Resolution yields *nodes*: the objects that exist at run time. Every
component has a default node (its own ID, default settings); each named
instance is a node of its component with overridden settings.
"""

import re
from dataclasses import dataclass
from dataclasses import field

from archie.core.models import Binding
from archie.core.models import Component
from archie.core.models import Interface
from archie.core.models import Project

_MAP = re.compile(r"^Map\[String, ?([a-z][a-z0-9]*(?:[-_][a-z0-9]+)*)\]$")


def map_interface(target: str) -> str | None:
    """`Map[String, x]` -> `x`; anything else -> None."""
    match = _MAP.fullmatch(target)
    return match[1] if match else None


def normalize_binding_type(type_ref: str) -> str:
    interface = map_interface(type_ref)
    return f"Map[String, {interface}]" if interface else type_ref


class ResolutionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Node:
    id: str  # Component ID (default instance) or named instance ID.
    component: Component
    name: str  # Display name: component or instance name.
    settings: dict[str, str] = field(default_factory=dict)  # Overrides only.


@dataclass(frozen=True)
class Resolved:
    """A resolved dependency: one node, or a map of key -> node."""

    node: str | None = None
    nodes: dict[str, str] | None = None
    interface: Interface | None = None  # Set when the target is an interface.

    @property
    def all_nodes(self) -> list[str]:
        return [self.node] if self.node else list((self.nodes or {}).values())


class Resolver:
    """Resolves dependencies through one composition (`default` or a named
    one, e.g. `testing`)."""

    def __init__(self, project: Project, composition: str = "default") -> None:
        self.project = project
        self.composition_name = composition
        chosen = project.composition_named(composition)
        self.components = {c.id: c for c in project.components}
        self.interfaces = {i.id: i for i in project.interfaces}
        self.instances = {i.id: i for i in chosen.instances}
        self.bindings: dict[str, Binding] = {}
        for b in chosen.bindings:
            self.bindings.setdefault(normalize_binding_type(b.type), b)

    def implementers(self, interface_id: str) -> list[Component]:
        return [c for c in self.project.components if interface_id in c.implements]

    def automatic_binding(self, interface_id: str) -> str | None:
        """Without a binding, an interface with exactly one implementing
        component resolves to that component (its default instance)."""
        if interface_id in self.bindings:
            return None
        candidates = self.implementers(interface_id)
        return candidates[0].id if len(candidates) == 1 else None

    def node(self, node_id: str) -> Node | None:
        if node_id in self.components:
            c = self.components[node_id]
            return Node(id=c.id, component=c, name=c.name)
        instance = self.instances.get(node_id)
        if instance and instance.component in self.components:
            return Node(
                id=instance.id,
                component=self.components[instance.component],
                name=instance.name,
                settings=dict(instance.settings),
            )
        return None

    def _concrete(self, target: str) -> str:
        if self.node(target) is None:
            raise ResolutionError(
                "missing_dependency", f"unknown component or instance {target!r}"
            )
        return target

    def resolve(self, target: str) -> Resolved:
        if interface_id := map_interface(target):
            interface = self.interfaces.get(interface_id)
            if interface is None:
                raise ResolutionError(
                    "missing_dependency", f"unknown interface {interface_id!r}"
                )
            binding = self.bindings.get(f"Map[String, {interface_id}]")
            if binding is None or binding.targets is None:
                raise ResolutionError(
                    "unbound_interface",
                    f"Map[String, {interface.name}] is not bound in the "
                    f"{self.composition_name} composition",
                )
            return Resolved(
                nodes={k: self._concrete(v) for k, v in binding.targets.items()},
                interface=interface,
            )
        if target in self.interfaces:
            interface = self.interfaces[target]
            binding = self.bindings.get(target)
            if binding is None or binding.target is None:
                automatic = self.automatic_binding(target)
                if automatic is not None:
                    return Resolved(node=automatic, interface=interface)
                candidates = [c.name for c in self.implementers(target)]
                hint = (
                    f" (implementations: {', '.join(candidates)}; choose one with bind)"
                    if candidates
                    else " and no component implements it"
                )
                raise ResolutionError(
                    "unbound_interface",
                    f"interface {interface.name} is not bound in the "
                    f"{self.composition_name} composition{hint}",
                )
            return Resolved(node=self._concrete(binding.target), interface=interface)
        return Resolved(node=self._concrete(target))

    def dependencies(self, node: Node) -> list[tuple[str, Resolved]]:
        """(alias, resolution) for each dependency; raises ResolutionError."""
        return [(d.name, self.resolve(d.target)) for d in node.component.dependencies]

    def construction_order(self, root: str) -> list[Node]:
        """Nodes reachable from `root`, dependency-first, deterministic.
        Assumes a valid, acyclic project."""
        order: list[Node] = []
        seen: set[str] = set()

        def visit(node_id: str) -> None:
            if node_id in seen:
                return
            seen.add(node_id)
            node = self.node(node_id)
            assert node is not None
            for _, resolved in self.dependencies(node):
                for dependency in resolved.all_nodes:
                    visit(dependency)
            order.append(node)

        visit(root)
        return order
