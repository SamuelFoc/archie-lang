"""Python compilation target.

Generates deterministic Python source:

- `archie_values.py`: one frozen dataclass per Archie dataclass (only if the
  project has any). Constructors become class methods.
- `components/<module>.py`: one module per component reachable from the root.
- `archie_main.py`: the entry point. It decodes JSON arguments into Python
  values, constructs the dependency hierarchy (one shared instance per
  component), calls the entry method, checks and encodes the result.

Only method bodies come from the provider. Component modules refer to each
other only through private module aliases (`_c_<module>`); dataclasses are
imported by name so generated code can write `Money(...)` directly.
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
from archie.core.models import Component
from archie.core.models import Dataclass
from archie.core.models import Method
from archie.core.models import Project
from archie.core.models import Visibility
from archie.core.types import ListOf
from archie.core.types import display
from archie.core.types import parse

TARGET = "python"
ENTRY_FILE = "archie_main.py"
PACKAGE = "components"
VALUES_MODULE = "archie_values"
RESULT_MARKER = "__ARCHIE_RESULT__"

PYTHON_TYPES = {
    "String": "str",
    "Integer": "int",
    "Float": "float",
    "Boolean": "bool",
    "Void": "None",
}

_BUILTINS = set(dir(builtins))
_IMPORT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
# Names a dataclass may not take: they are imported into generated modules.
_RESERVED_TYPE_NAMES = {
    *ALLOWED_IMPORTS,
    "dataclasses",
    "typing",
    VALUES_MODULE,
    PACKAGE,
}


def module_name(component: Component) -> str:
    return component.id.replace("-", "_")


def module_alias(component: Component) -> str:
    return f"_c_{module_name(component)}"


def python_type(type_ref: str, names: dict[str, str], prefix: str = "") -> str:
    """Python annotation for an Archie type; dataclass IDs become class names."""

    def render(expr) -> str:
        if isinstance(expr, ListOf):
            return f"list[{render(expr.item)}]"
        if expr.primitive:
            return PYTHON_TYPES[expr.name]
        return prefix + names[expr.name]

    return render(parse(type_ref))


def check_names(project: Project) -> list[Diagnostic]:
    """Python-specific checks: keywords, builtins and emitted-symbol clashes."""
    diagnostics: list[Diagnostic] = []

    def error(message: str, **where: str) -> None:
        diagnostics.append(
            Diagnostic(
                severity="error", code="invalid_python_name", message=message, **where
            )
        )

    def check_methods(owner, methods: list[Method]) -> None:
        for m in methods:
            if keyword.iskeyword(m.name):
                error(
                    f"Method name {m.name!r} cannot be used in Python.",
                    component_id=owner.id,
                    method=m.name,
                )
            for p in m.parameters:
                if keyword.iskeyword(p.name) or p.name.startswith("_c_"):
                    error(
                        f"Parameter name {p.name!r} in {owner.name}.{m.name} cannot be "
                        "used in Python.",
                        component_id=owner.id,
                        method=m.name,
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
        check_methods(c, c.methods)

    for d in project.dataclasses:
        if keyword.iskeyword(d.name) or d.name in _BUILTINS | _RESERVED_TYPE_NAMES:
            error(
                f"Dataclass name {d.name!r} cannot be used in Python.",
                component_id=d.id,
            )
        for f in d.fields:
            if keyword.iskeyword(f.name):
                error(
                    f"Field name {f.name!r} in {d.name} cannot be used in Python.",
                    component_id=d.id,
                )
        check_methods(d, [*d.constructors, *d.methods])
    return diagnostics


@dataclass
class CompileResult:
    files: dict[str, str] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    attempts: int = 0  # Provider calls made.


def _comment(text: str, indent: str) -> list[str]:
    return [f"{indent}# {line}".rstrip() for line in text.strip().splitlines()]


def _signature(method: Method, names: dict[str, str], receiver: str = "self") -> str:
    params = [receiver] + [
        f"{p.name}: {python_type(p.type, names)}" for p in method.parameters
    ]
    returns = python_type(method.returns, names)
    return f"def {method.name}({', '.join(params)}) -> {returns}:"


def _indent(body: str, indent: str) -> list[str]:
    return [f"{indent}{line}".rstrip() for line in body.strip("\n").splitlines()]


def plan_requests(project: Project) -> list[ImplementationRequest]:
    """One request per method: every dataclass constructor and method, then
    every method of each reachable component in construction order. Each
    component request carries only its direct dependencies' public contracts."""
    dataclasses = tuple(project.dataclasses)
    common = {
        "target": TARGET,
        "allowed_imports": ALLOWED_IMPORTS,
        "dataclasses": dataclasses,
    }
    requests = []
    for d in dataclasses:
        for c in d.constructors:
            requests.append(
                ImplementationRequest(component=d, method=c, constructor=True, **common)
            )
        for m in d.methods:
            requests.append(ImplementationRequest(component=d, method=m, **common))

    by_id = {c.id: c for c in project.components}
    graph = DependencyGraph(project)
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
                    component=component, method=method, dependencies=contracts, **common
                )
            )
    return requests


def _collect_imports(
    owner_id: str,
    methods: list[Method],
    implementations: dict[MethodKey, Implementation],
) -> set[str]:
    imports: set[str] = set()
    for method in methods:
        for name in implementations[(owner_id, method.name)].imports:
            if not _IMPORT.fullmatch(name):
                raise ValueError(f"Invalid import from provider: {name!r}")
            imports.add(name)
    return imports


def _method_block(
    method: Method,
    impl: Implementation,
    names: dict[str, str],
    *,
    constructor: bool = False,
) -> list[str]:
    head = ["    @classmethod"] if constructor else []
    receiver = "cls" if constructor else "self"
    return head + [
        f"    {_signature(method, names, receiver)}",
        *_comment(method.description, "        "),
        *_indent(impl.body, "        "),
    ]


def render_values(
    dataclasses: list[Dataclass], implementations: dict[MethodKey, Implementation]
) -> str:
    """The module defining every dataclass."""
    names = {d.id: d.name for d in dataclasses}
    imports = {"dataclasses"}
    for d in dataclasses:
        imports |= _collect_imports(
            d.id, [*d.constructors, *d.methods], implementations
        )

    lines = [
        "# Generated by Archie from the project's dataclasses. Do not edit.",
        "",
        "from __future__ import annotations",
        "",
        *[f"import {name}" for name in sorted(imports)],
    ]
    for d in dataclasses:
        lines += ["", "", "@dataclasses.dataclass(frozen=True)", f"class {d.name}:"]
        blocks: list[list[str]] = []
        if d.description.strip():
            blocks.append(_comment(d.description, "    "))
        if d.fields:
            blocks.append(
                [f"    {f.name}: {python_type(f.type, names)}" for f in d.fields]
            )
        for c in d.constructors:
            blocks.append(
                _method_block(
                    c, implementations[(d.id, c.name)], names, constructor=True
                )
            )
        for m in d.methods:
            blocks.append(_method_block(m, implementations[(d.id, m.name)], names))
        if not blocks:
            blocks.append(["    pass"])
        for i, block in enumerate(blocks):
            if i:
                lines.append("")
            lines += block
    return "\n".join(lines) + "\n"


def render_component(
    component: Component,
    dependencies: list[tuple[str, Component]],
    implementations: dict[MethodKey, Implementation],
    dataclasses: list[Dataclass] | None = None,
) -> str:
    """Deterministic module source for one component.

    `dependencies` pairs each alias with the referenced component.
    """
    dataclasses = dataclasses or []
    names = {d.id: d.name for d in dataclasses}
    imports = _collect_imports(component.id, component.methods, implementations)
    methods = [
        _method_block(m, implementations[(component.id, m.name)], names)
        for m in component.methods
    ]

    lines = [f"# Generated by Archie from component {component.id!r}. Do not edit.", ""]
    lines += [f"import {name}" for name in sorted(imports)]
    dep_modules = sorted({module_name(dep) for _, dep in dependencies})
    lines += [f"from {PACKAGE} import {m} as _c_{m}" for m in dep_modules]
    if dataclasses:
        value_names = ", ".join(sorted(names.values()))
        lines.append(f"from {VALUES_MODULE} import {value_names}")
    if imports or dep_modules or dataclasses:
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


# Runtime helpers of the entry point: JSON <-> Python values by declared type.
_BOUNDARY = '''
def decode(tp, value):
    """JSON value -> Python value of the declared type (already validated)."""
    if typing.get_origin(tp) is list:
        (item,) = typing.get_args(tp)
        return [decode(item, v) for v in value]
    if dataclasses.is_dataclass(tp):
        hints = typing.get_type_hints(tp)
        return tp(**{f.name: decode(hints[f.name], value[f.name])
                     for f in dataclasses.fields(tp)})
    if tp is float:
        return float(value)
    return value


def conforms(tp, value):
    """Does a returned value match the declared Archie type?"""
    if tp is None:
        return value is None
    if typing.get_origin(tp) is list:
        (item,) = typing.get_args(tp)
        return isinstance(value, list) and all(conforms(item, v) for v in value)
    if dataclasses.is_dataclass(tp):
        hints = typing.get_type_hints(tp)
        return isinstance(value, tp) and all(
            conforms(hints[f.name], getattr(value, f.name))
            for f in dataclasses.fields(tp))
    if tp is bool:
        return isinstance(value, bool)
    if tp is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if tp is float:
        return isinstance(value, float) and math.isfinite(value)
    return isinstance(value, tp)


def encode(value):
    """Python value -> JSON value."""
    if dataclasses.is_dataclass(value):
        fields = dataclasses.fields(value)
        return {f.name: encode(getattr(value, f.name)) for f in fields}
    if isinstance(value, list):
        return [encode(v) for v in value]
    return value
'''


def _entry_point(
    order: list[Component],
    dependencies: dict[str, list[tuple[str, Component]]],
    root: Component,
    method: Method,
    dataclasses: list[Dataclass],
) -> str:
    names = {d.id: d.name for d in dataclasses}
    module_imports = [
        f"from {PACKAGE} import {module_name(c)} as {module_alias(c)}" for c in order
    ]
    if dataclasses:
        module_imports.insert(0, f"import {VALUES_MODULE} as _v")
    construct = []
    for c in order:
        args = ", ".join(
            f"{alias}={module_alias(dep)}_instance" for alias, dep in dependencies[c.id]
        )
        construct.append(
            f"    {module_alias(c)}_instance = {module_alias(c)}.{c.name}({args})"
        )
    construct.append(f"    return {module_alias(root)}_instance")
    parameters = ", ".join(
        f"{p.name!r}: {python_type(p.type, names, '_v.')}" for p in method.parameters
    )
    returns = python_type(method.returns, names, "_v.")
    returns_label = display(method.returns, names)
    return (
        "# Generated by Archie. Do not edit.\n"
        "# Reads entry arguments as JSON from stdin and prints the result envelope.\n"
        "\n"
        "import dataclasses\n"
        "import json\n"
        "import math\n"
        "import sys\n"
        "import traceback\n"
        "import typing\n"
        "\n"
        + "\n".join(module_imports)
        + f"""

MARKER = {RESULT_MARKER!r}
PARAMETERS = {{{parameters}}}
RETURNS = {returns}
{_BOUNDARY}

def construct():
    # Dependency-first; one shared instance per component.
{chr(10).join(construct)}


def main() -> None:
    raw = json.load(sys.stdin)
    try:
        arguments = {{name: decode(PARAMETERS[name], v) for name, v in raw.items()}}
        value = construct().{method.name}(**arguments)
        if not conforms(RETURNS, value):
            raise TypeError(
                "{root.name}.{method.name} must return {returns_label}, "
                f"got {{type(value).__name__}}"
            )
        envelope = {{"ok": True, "value": encode(value)}}
    except Exception as exc:
        traceback.print_exc()
        envelope = {{"ok": False, "error": f"{{type(exc).__name__}}: {{exc}}"}}
    sys.stdout.flush()
    print()
    print(MARKER + json.dumps(envelope))


if __name__ == "__main__":
    main()
"""
    )


def compile_project(
    project: Project,
    provider: ImplementationProvider,
    *,
    max_attempts: int = 3,
    workers: int = 1,
    emit: EventSink | None = None,
) -> CompileResult:
    """Compile a validated project: all dataclasses and the components
    reachable from the root."""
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
    if project.dataclasses:
        files[f"{VALUES_MODULE}.py"] = render_values(
            project.dataclasses, implementations
        )
    for component in order:
        files[f"{PACKAGE}/{module_name(component)}.py"] = render_component(
            component, dependencies[component.id], implementations, project.dataclasses
        )
    files[ENTRY_FILE] = _entry_point(
        order, dependencies, root, entry, project.dataclasses
    )
    return files
