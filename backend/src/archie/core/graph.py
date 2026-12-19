"""Dependency graph derived from component declarations.

Edges point from consumer to dependency component, after resolving
instances and interface bindings (see archie.core.composition). Targets that
cannot be resolved are reported as missing and excluded from traversal.
"""

from dataclasses import dataclass

from archie.core.models import Project


@dataclass(frozen=True)
class Edge:
    consumer: str
    alias: str
    dependency: str


class DependencyGraph:
    def __init__(self, project: Project, composition: str = "default") -> None:
        self.project = project
        from archie.core.composition import ResolutionError
        from archie.core.composition import Resolver

        self.ids: list[str] = [c.id for c in project.components]
        self.edges: list[Edge] = []
        self.missing: list[Edge] = []
        # Why each missing edge is missing: (consumer, alias) -> (code, message).
        self.problems: dict[tuple[str, str], tuple[str, str]] = {}
        resolver = Resolver(project, composition)
        for component in project.components:
            for dep in component.dependencies:
                try:
                    resolved = resolver.resolve(dep.target)
                except ResolutionError as exc:
                    self.missing.append(Edge(component.id, dep.name, dep.target))
                    self.problems[(component.id, dep.name)] = (exc.code, str(exc))
                    continue
                # Edges between components: instances share their component's
                # dependencies, so cycles and reachability are per component.
                targets = dict.fromkeys(
                    resolver.node(n).component.id for n in resolved.all_nodes
                )
                for target in targets:
                    self.edges.append(Edge(component.id, dep.name, target))

    def direct(self, component_id: str) -> list[Edge]:
        return [e for e in self.edges if e.consumer == component_id]

    def reverse(self, component_id: str) -> list[Edge]:
        return [e for e in self.edges if e.dependency == component_id]

    def _successors(self, component_id: str) -> list[str]:
        # Distinct dependency IDs, in declaration order.
        return list(dict.fromkeys(e.dependency for e in self.direct(component_id)))

    def transitive(self, component_id: str) -> set[str]:
        """All components reachable from component_id, excluding itself
        unless it lies on a cycle."""
        seen: set[str] = set()
        stack = self._successors(component_id)
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.add(current)
                stack.extend(self._successors(current))
        return seen

    def reachable_from_root(self) -> set[str]:
        root = self.project.root_component
        if root not in self.ids:
            return set()
        return self.transitive(root) | {root}

    def cycles(self) -> list[list[str]]:
        """One representative path per cycle, e.g. ["a", "b", "a"].

        Deterministic: components are visited in project order.
        """
        cycles: list[list[str]] = []
        state: dict[str, str] = {}  # "active" while on the stack, then "done"
        path: list[str] = []
        reported: set[frozenset[str]] = set()

        def visit(node: str) -> None:
            state[node] = "active"
            path.append(node)
            for nxt in self._successors(node):
                if state.get(nxt) == "active":
                    cycle = path[path.index(nxt) :] + [nxt]
                    key = frozenset(cycle)
                    if key not in reported:
                        reported.add(key)
                        cycles.append(cycle)
                elif nxt not in state:
                    visit(nxt)
            path.pop()
            state[node] = "done"

        for component_id in self.ids:
            if component_id not in state:
                visit(component_id)
        return cycles

    def construction_order(self) -> list[str]:
        """Dependency-first order of the root closure.

        Raises ValueError if the closure contains a cycle. Ties are broken by
        project order, so the result is deterministic.
        """
        reachable = self.reachable_from_root()
        order: list[str] = []
        state: dict[str, str] = {}

        def visit(node: str) -> None:
            if state.get(node) == "done":
                return
            if state.get(node) == "active":
                raise ValueError(f"Dependency cycle through {node!r}")
            state[node] = "active"
            for nxt in self._successors(node):
                visit(nxt)
            state[node] = "done"
            order.append(node)

        for component_id in self.ids:
            if component_id in reachable:
                visit(component_id)
        return order
