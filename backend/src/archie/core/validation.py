"""Project-level semantic validation (language rules, target-independent).

Structural rules (identifier syntax, local duplicates, alias/method
collisions, Void parameters...) are enforced by the Pydantic models. This
module checks rules that require the whole project and must hold before a
build. All components are checked, including unreachable ones.
"""

from collections import Counter

from archie.core.diagnostics import Diagnostic
from archie.core.graph import DependencyGraph
from archie.core.literals import LiteralError
from archie.core.literals import check_literal
from archie.core.models import Method
from archie.core.models import Project
from archie.core.models import Visibility
from archie.core.types import PRIMITIVES
from archie.core.types import dataclass_ids
from archie.core.types import is_list


def validate_project(project: Project) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []

    def error(code: str, message: str, **where: str) -> None:
        diagnostics.append(
            Diagnostic(severity="error", code=code, message=message, **where)
        )

    names = {c.id: c.name for c in project.components}

    for component_id, count in Counter(
        [c.id for c in project.components] + [d.id for d in project.dataclasses]
    ).items():
        if count > 1:
            error(
                "duplicate_component_id",
                f"ID {component_id!r} is used {count} times.",
                component_id=component_id,
            )

    # Component and dataclass names share one namespace with built-in types.
    seen_names: set[str] = {*PRIMITIVES, "List"}
    for item in [*project.components, *project.dataclasses]:
        if item.name in seen_names:
            error(
                "duplicate_component_name",
                f"Name {item.name!r} is already used by another component, "
                "dataclass or built-in type.",
                component_id=item.id,
            )
        seen_names.add(item.name)

    _validate_dataclasses(project, error)
    _validate_state(project, error)

    for component in project.components:
        if not component.description.strip():
            error(
                "missing_responsibility",
                f"Component {component.name} has no responsibility description.",
                component_id=component.id,
            )
        for method in component.methods:
            if not method.description.strip():
                error(
                    "missing_behavior",
                    f"Method {component.name}.{method.name} has no behavior "
                    "description.",
                    component_id=component.id,
                    method=method.name,
                )

    graph = DependencyGraph(project)
    for edge in graph.missing:
        error(
            "missing_dependency",
            f"{names[edge.consumer]}.{edge.alias} refers to unknown component "
            f"{edge.dependency!r}.",
            component_id=edge.consumer,
        )
    for cycle in graph.cycles():
        path = " → ".join(names.get(i, i) for i in cycle)
        message = (
            f"Component {path.split(' → ')[0]} depends on itself."
            if len(cycle) == 2
            else f"Circular dependency: {path}."
        )
        error("circular_dependency", message, component_id=cycle[0])

    root = next((c for c in project.components if c.id == project.root_component), None)
    if root is None:
        error(
            "missing_root",
            f"No entry point: component {project.root_component!r} does not "
            "exist. Mark a method of another component as the entry point.",
        )
    else:
        entry = next((m for m in root.methods if m.name == project.entry_method), None)
        if entry is None:
            error(
                "missing_entry_method",
                f"No entry point: {root.name} has no method "
                f"{project.entry_method!r}. Mark a method as the entry point.",
                component_id=root.id,
            )
        elif entry.visibility == Visibility.PRIVATE:
            error(
                "private_entry_method",
                f"Entry method {root.name}.{entry.name} must be public.",
                component_id=root.id,
                method=entry.name,
            )

    return diagnostics


def _type_uses(project: Project):
    """Every type reference: (owner id, method name or None, label, type)."""
    for owner in [*project.components, *project.dataclasses]:
        methods: list[Method] = [*owner.methods, *getattr(owner, "factories", [])]
        for m in methods:
            yield owner.id, m.name, f"{owner.name}.{m.name} return type", m.returns
            for p in m.parameters:
                yield owner.id, m.name, f"{owner.name}.{m.name}({p.name})", p.type
    for d in project.dataclasses:
        for f in d.fields:
            yield d.id, None, f"{d.name}.{f.name}", f.type
    for c in project.components:
        for f in c.state:
            yield c.id, None, f"{c.name} state {f.name}", f.type


def _validate_dataclasses(project: Project, error) -> None:
    known = {d.id: d for d in project.dataclasses}
    component_ids = {c.id for c in project.components}

    for owner_id, method, label, type_ref in _type_uses(project):
        for ref in dataclass_ids(type_ref):
            if ref in known:
                continue
            hint = " Components are not value types." if ref in component_ids else ""
            where = {"component_id": owner_id} | ({"method": method} if method else {})
            error("unknown_type", f"{label} uses unknown type {ref!r}.{hint}", **where)

    for d in project.dataclasses:
        if not d.description.strip():
            error(
                "missing_responsibility",
                f"Dataclass {d.name} has no description.",
                component_id=d.id,
            )
        for m in [*d.factories, *d.methods]:
            if not m.description.strip():
                error(
                    "missing_behavior",
                    f"{d.name}.{m.name} has no behavior description.",
                    component_id=d.id,
                    method=m.name,
                )
        for c in d.factories:
            if c.returns != d.id:
                error(
                    "factory_return",
                    f"Factory {d.name}.{c.name} must return {d.name}.",
                    component_id=d.id,
                    method=c.name,
                )

    # A dataclass may not contain itself through direct (non-list) fields:
    # such a value could never be constructed.
    direct = {
        d.id: [f.type for f in d.fields if not is_list(f.type) and f.type in known]
        for d in project.dataclasses
    }
    reported: set[frozenset[str]] = set()

    def visit(node: str, path: list[str]) -> None:
        for nxt in direct.get(node, []):
            if nxt in path:
                cycle = path[path.index(nxt) :] + [nxt]
                if frozenset(cycle) not in reported:
                    reported.add(frozenset(cycle))
                    error(
                        "recursive_dataclass",
                        "Dataclass contains itself: "
                        + " → ".join(known[i].name for i in cycle)
                        + ". Use a List field instead.",
                        component_id=cycle[0],
                    )
            else:
                visit(nxt, [*path, nxt])

    for d in project.dataclasses:
        visit(d.id, [d.id])


def _validate_state(project: Project, error) -> None:
    known_types = {d.id for d in project.dataclasses}
    for c in project.components:
        declared = {f.name for f in c.state}
        for f in c.state:
            if any(ref not in known_types for ref in dataclass_ids(f.type)):
                continue  # Reported as unknown_type.
            try:
                check_literal(f.initial, f.type, project.dataclasses)
            except LiteralError as exc:
                error(
                    "invalid_initial_value",
                    f"{c.name} state {f.name}: {exc}.",
                    component_id=c.id,
                )
        for m in c.methods:
            for use in m.uses:
                if use.name not in declared:
                    error(
                        "unknown_state",
                        f"{c.name}.{m.name} uses unknown state {use.name!r}.",
                        component_id=c.id,
                        method=m.name,
                    )
    for d in project.dataclasses:
        for m in [*d.factories, *d.methods]:
            if m.uses:
                error(
                    "state_in_dataclass",
                    f"{d.name}.{m.name} declares state use, but dataclasses have "
                    "no state.",
                    component_id=d.id,
                    method=m.name,
                )
