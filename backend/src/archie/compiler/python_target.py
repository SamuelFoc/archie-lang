"""Python compilation target.

Generates deterministic Python source: a `components` package with one
module per reachable component, plus an entry-point script that constructs
the dependency hierarchy (one shared instance per component) and calls the
entry method. Only method bodies come from the provider.

Generated modules refer to each other only through private module aliases
(`_c_<module>`), so component names and IDs never shadow standard-library
modules or the names the entry point uses.
"""

import builtins
import keyword
import re
from dataclasses import dataclass
from dataclasses import field

from archie.compiler.checks import ALLOWED_IMPORTS
from archie.compiler.generation import EventSink
from archie.compiler.generation import MethodKey
from archie.compiler.generation import generate
from archie.compiler.provider import DependencyContract
from archie.compiler.provider import Implementation
from archie.compiler.provider import ImplementationProvider
from archie.compiler.provider import ImplementationRequest
from archie.core.diagnostics import Diagnostic
from archie.core.graph import DependencyGraph
from archie.core.models import ArchieType
from archie.core.models import Component
from archie.core.models import Method
from archie.core.models import Project
from archie.core.models import Visibility

TARGET = "python"
ENTRY_FILE = "archie_main.py"
PACKAGE = "components"
RESULT_MARKER = "__ARCHIE_RESULT__"

PYTHON_TYPES = {
    ArchieType.STRING: "str",
    ArchieType.INTEGER: "int",
    ArchieType.FLOAT: "float",
    ArchieType.BOOLEAN: "bool",
    ArchieType.VOID: "None",
}

_BUILTINS = set(dir(builtins))
_IMPORT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")


def module_name(component: Component) -> str:
    return component.id.replace("-", "_")


def module_alias(component: Component) -> str:
    return f"_c_{module_name(component)}"


def check_names(project: Project) -> list[Diagnostic]:
    """Python-specific checks: keywords, builtins and emitted-symbol clashes."""
    diagnostics: list[Diagnostic] = []

    def error(message: str, **where: str) -> None:
        diagnostics.append(
            Diagnostic(
                severity="error", code="invalid_python_name", message=message, **where
            )
        )

    modules: dict[str, str] = {}
    for c in project.components:
        # A class named like a builtin would shadow it inside its own module.
        if keyword.iskeyword(c.name) or c.name in _BUILTINS:
            error(
                f"Component name {c.name!r} cannot be used in Python.",
                component_id=c.id,
            )
        other = modules.setdefault(module_name(c), c.id)
        if other != c.id:
            error(
                f"Component IDs {other!r} and {c.id!r} map to the same Python module.",
                component_id=c.id,
            )
        for d in c.dependencies:
            if keyword.iskeyword(d.name):
                error(
                    f"Dependency alias {d.name!r} in {c.name} cannot be used in "
                    "Python.",
                    component_id=c.id,
                )
        for m in c.methods:
            if keyword.iskeyword(m.name):
                error(
                    f"Method name {m.name!r} cannot be used in Python.",
                    component_id=c.id,
                    method=m.name,
                )
            for p in m.parameters:
                if keyword.iskeyword(p.name) or p.name.startswith("_c_"):
                    error(
                        f"Parameter name {p.name!r} in {c.name}.{m.name} cannot be "
                        "used in Python.",
                        component_id=c.id,
                        method=m.name,
                    )
    return diagnostics


@dataclass
class CompileResult:
    files: dict[str, str] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    attempts: int = 0  # Provider calls made.


def _comment(text: str, indent: str) -> list[str]:
    return [f"{indent}# {line}".rstrip() for line in text.strip().splitlines()]


def _signature(method: Method) -> str:
    params = ["self"] + [f"{p.name}: {PYTHON_TYPES[p.type]}" for p in method.parameters]
    return f"def {method.name}({', '.join(params)}) -> {PYTHON_TYPES[method.returns]}:"


def _indent(body: str, indent: str) -> list[str]:
    return [f"{indent}{line}".rstrip() for line in body.strip("\n").splitlines()]


def plan_requests(project: Project) -> list[ImplementationRequest]:
    """One request per method of every reachable component, in construction
    order. Each request carries only its direct dependencies' contracts."""
    by_id = {c.id: c for c in project.components}
    graph = DependencyGraph(project)
    requests = []
    for component_id in graph.construction_order():
        component = by_id[component_id]
        contracts = [
            DependencyContract(
                alias=e.alias,
                component_name=by_id[e.dependency].name,
                # Consumers only ever see public methods.
                methods=[
                    m
                    for m in by_id[e.dependency].methods
                    if m.visibility == Visibility.PUBLIC
                ],
            )
            for e in graph.direct(component_id)
        ]
        for method in component.methods:
            requests.append(
                ImplementationRequest(
                    target=TARGET,
                    component=component,
                    method=method,
                    dependencies=contracts,
                    allowed_imports=ALLOWED_IMPORTS,
                )
            )
    return requests


def render_component(
    component: Component,
    dependencies: list[tuple[str, Component]],
    implementations: dict[MethodKey, Implementation],
) -> str:
    """Deterministic module source for one component.

    `dependencies` pairs each alias with the referenced component.
    """
    imports: set[str] = set()
    methods: list[list[str]] = []
    for method in component.methods:
        impl = implementations[(component.id, method.name)]
        for name in impl.imports:
            if not _IMPORT.fullmatch(name):
                raise ValueError(f"Invalid import from provider: {name!r}")
            imports.add(name)
        methods.append(
            [
                f"    {_signature(method)}",
                *_comment(method.description, "        "),
                *_indent(impl.body, "        "),
            ]
        )

    lines = [f"# Generated by Archie from component {component.id!r}. Do not edit.", ""]
    lines += [f"import {name}" for name in sorted(imports)]
    dep_modules = sorted({module_name(dep) for _, dep in dependencies})
    lines += [f"from {PACKAGE} import {m} as _c_{m}" for m in dep_modules]
    if imports or dep_modules:
        lines.append("")
    lines += ["", f"class {component.name}:"]
    body: list[list[str]] = []
    if component.description.strip():
        body.append(_comment(component.description, "    "))
    if dependencies:
        params = ", ".join(
            f"{alias}: {module_alias(dep)}.{dep.name}" for alias, dep in dependencies
        )
        body.append(
            [f"    def __init__(self, {params}) -> None:"]
            + [f"        self.{alias} = {alias}" for alias, _ in dependencies]
        )
    body += methods
    if not body:
        body.append(["    pass"])
    for i, block in enumerate(body):
        if i:
            lines.append("")
        lines += block
    return "\n".join(lines) + "\n"


_RETURN_CHECKS = {
    ArchieType.STRING: "isinstance(value, str)",
    ArchieType.INTEGER: "isinstance(value, int) and not isinstance(value, bool)",
    ArchieType.FLOAT: "isinstance(value, float) and math.isfinite(value)",
    ArchieType.BOOLEAN: "isinstance(value, bool)",
    ArchieType.VOID: "value is None",
}


def _entry_point(
    order: list[Component],
    dependencies: dict[str, list[tuple[str, Component]]],
    root: Component,
    method: Method,
) -> str:
    imports = "\n".join(
        f"from {PACKAGE} import {module_name(c)} as {module_alias(c)}" for c in order
    )
    construct = []
    for c in order:
        args = ", ".join(
            f"{alias}={module_alias(dep)}_instance" for alias, dep in dependencies[c.id]
        )
        construct.append(
            f"    {module_alias(c)}_instance = {module_alias(c)}.{c.name}({args})"
        )
    construct.append(f"    return {module_alias(root)}_instance")
    construction = "\n".join(construct)
    return f'''# Generated by Archie. Do not edit.
# Reads entry arguments as JSON from stdin and prints the result envelope.

import json
import math
import sys
import traceback

{imports}

MARKER = {RESULT_MARKER!r}


def construct():
    # Dependency-first; one shared instance per component.
{construction}


def main() -> None:
    arguments = json.load(sys.stdin)
    try:
        value = construct().{method.name}(**arguments)
        if not ({_RETURN_CHECKS[method.returns]}):
            raise TypeError(
                "{root.name}.{method.name} must return {method.returns.value}, "
                f"got {{type(value).__name__}}"
            )
        envelope = {{"ok": True, "value": value}}
    except Exception as exc:
        traceback.print_exc()
        envelope = {{"ok": False, "error": f"{{type(exc).__name__}}: {{exc}}"}}
    sys.stdout.flush()
    print()
    print(MARKER + json.dumps(envelope))


if __name__ == "__main__":
    main()
'''


def compile_project(
    project: Project,
    provider: ImplementationProvider,
    *,
    max_attempts: int = 3,
    workers: int = 1,
    emit: EventSink | None = None,
) -> CompileResult:
    """Compile a validated project: only components reachable from the root."""
    kwargs = {"emit": emit} if emit else {}
    generated = generate(
        plan_requests(project),
        provider,
        max_attempts=max_attempts,
        workers=workers,
        **kwargs,
    )
    if generated.diagnostics:
        return CompileResult(
            diagnostics=generated.diagnostics, attempts=generated.attempts
        )

    return CompileResult(
        files=assemble(project, generated.implementations),
        attempts=generated.attempts,
    )


def assemble(
    project: Project, implementations: dict[MethodKey, Implementation]
) -> dict[str, str]:
    """Render the program from already-accepted method implementations."""
    by_id = {c.id: c for c in project.components}
    graph = DependencyGraph(project)
    order = [by_id[i] for i in graph.construction_order()]
    dependencies = {
        c.id: [(e.alias, by_id[e.dependency]) for e in graph.direct(c.id)]
        for c in order
    }
    root = by_id[project.root_component]
    entry = next(m for m in root.methods if m.name == project.entry_method)

    files: dict[str, str] = {f"{PACKAGE}/__init__.py": ""}
    for component in order:
        files[f"{PACKAGE}/{module_name(component)}.py"] = render_component(
            component, dependencies[component.id], implementations
        )
    files[ENTRY_FILE] = _entry_point(order, dependencies, root, entry)
    return files
