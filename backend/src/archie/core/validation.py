"""Project-level semantic validation (language rules, target-independent).

Structural rules (identifier syntax, local duplicates, alias/method
collisions, Void parameters...) are enforced by the Pydantic models. This
module checks rules that require the whole project and must hold before a
build. All components are checked, including unreachable ones.
"""

from collections import Counter

from archie.core.diagnostics import Diagnostic
from archie.core.graph import DependencyGraph
from archie.core.models import Project
from archie.core.models import Visibility


def validate_project(project: Project) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []

    def error(code: str, message: str, **where: str) -> None:
        diagnostics.append(
            Diagnostic(severity="error", code=code, message=message, **where)
        )

    names = {c.id: c.name for c in project.components}

    for component_id, count in Counter(c.id for c in project.components).items():
        if count > 1:
            error(
                "duplicate_component_id",
                f"Component ID {component_id!r} is used {count} times.",
                component_id=component_id,
            )

    seen_names: set[str] = set()
    for component in project.components:
        if component.name in seen_names:
            error(
                "duplicate_component_name",
                f"Component name {component.name!r} is used more than once.",
                component_id=component.id,
            )
        seen_names.add(component.name)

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
            f"Root component {project.root_component!r} does not exist.",
        )
    else:
        entry = next((m for m in root.methods if m.name == project.entry_method), None)
        if entry is None:
            error(
                "missing_entry_method",
                f"Root component {root.name} has no entry method "
                f"{project.entry_method!r}.",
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
