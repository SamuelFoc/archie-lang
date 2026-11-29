"""Project-level semantic validation (language rules, target-independent).

Structural rules (identifier syntax, local duplicates, Void parameters...) are
enforced by the Pydantic models. This module checks the rules that require
looking at the project as a whole and that must hold before a build.
"""

from archie.core.diagnostics import Diagnostic
from archie.core.models import Project


def validate_project(project: Project) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []

    def error(code: str, message: str, **where: str) -> None:
        diagnostics.append(
            Diagnostic(severity="error", code=code, message=message, **where)
        )

    seen_names: dict[str, str] = {}
    for component in project.components:
        if component.name in seen_names:
            error(
                "duplicate_component_name",
                f"Component name {component.name!r} is used more than once.",
                component_id=component.id,
            )
        seen_names.setdefault(component.name, component.id)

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

    root = next((c for c in project.components if c.id == project.root_component), None)
    if root is None:
        error(
            "missing_root",
            f"Root component {project.root_component!r} does not exist.",
        )
        return diagnostics

    if not any(m.name == project.entry_method for m in root.methods):
        error(
            "missing_entry_method",
            f"Root component {root.name} has no entry method {project.entry_method!r}.",
            component_id=root.id,
        )

    # Multi-component programs arrive in Layer 3.
    if root.dependencies:
        error(
            "dependencies_unsupported",
            "Dependencies are not supported yet; the root component must not "
            "declare any.",
            component_id=root.id,
        )

    return diagnostics
