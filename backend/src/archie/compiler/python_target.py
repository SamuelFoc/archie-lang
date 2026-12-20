"""Python compilation target.

Generates deterministic Python source:

- `archie_values.py`: one frozen dataclass per Archie dataclass (only if the
  project has any). Factories become class methods.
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
from archie.core.composition import Resolver
from archie.core.diagnostics import Diagnostic
from archie.core.graph import DependencyGraph
from archie.core.literals import check_literal
from archie.core.models import Component
from archie.core.models import Dataclass
from archie.core.models import Method
from archie.core.models import Project
from archie.core.models import Visibility
from archie.core.types import ListOf
from archie.core.types import MapOf
from archie.core.types import OptionalOf
from archie.core.types import display
from archie.core.types import parse

TARGET = "python"
ENTRY_FILE = "archie_main.py"
TEST_ENTRY_FILE = "archie_test_main.py"
PACKAGE = "components"
VALUES_MODULE = "archie_values"
INTERFACES_MODULE = "archie_interfaces"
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
    INTERFACES_MODULE,
    PACKAGE,
}


def module_name(component) -> str:
    return component.id.replace("-", "_")


def module_alias(component) -> str:
    return f"_c_{module_name(component)}"


def python_type(type_ref: str, names: dict[str, str], prefix: str = "") -> str:
    """Python annotation for an Archie type; dataclass IDs become class names."""

    def render(expr) -> str:
        if isinstance(expr, ListOf):
            return f"list[{render(expr.item)}]"
        if isinstance(expr, MapOf):
            return f"dict[str, {render(expr.value)}]"
        if isinstance(expr, OptionalOf):
            return f"{render(expr.item)} | None"
        if expr.primitive:
            return PYTHON_TYPES[expr.name]
        return prefix + names[expr.name]

    return render(parse(type_ref))


def python_literal(value, type_ref: str, dataclasses: list[Dataclass]) -> str:
    """Python source for a checked literal value (see archie.core.literals)."""
    by_id = {d.id: d for d in dataclasses}

    def render(v, expr) -> str:
        if isinstance(expr, ListOf):
            return "[" + ", ".join(render(x, expr.item) for x in v) + "]"
        if isinstance(expr, MapOf):
            items = ", ".join(f"{k!r}: {render(x, expr.value)}" for k, x in v.items())
            return "{" + items + "}"
        if isinstance(expr, OptionalOf):
            return "None" if v is None else render(v, expr.item)
        if not expr.primitive:
            d = by_id[expr.name]
            args = ", ".join(
                f"{f.name}={render(v[f.name], parse(f.type))}" for f in d.fields
            )
            return f"{d.name}({args})"
        return repr(v)

    return render(value, parse(type_ref))


# Generated helpers use this prefix; source names may not.
INTERNAL_PREFIX = "_archie"


def check_names(project: Project) -> list[Diagnostic]:
    """Python-specific checks: keywords, builtins and emitted-symbol clashes."""
    diagnostics: list[Diagnostic] = []

    def error(message: str, **where: str) -> None:
        diagnostics.append(
            Diagnostic(
                severity="error", code="invalid_python_name", message=message, **where
            )
        )

    def internal(name: str) -> bool:
        return name.startswith(INTERNAL_PREFIX)

    def check_methods(owner, methods: list[Method]) -> None:
        for m in methods:
            if keyword.iskeyword(m.name) or internal(m.name):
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
        for f in [*c.state, *c.settings]:
            if keyword.iskeyword(f.name) or internal(f.name):
                error(
                    f"Name {f.name!r} in {c.name} cannot be used in Python.",
                    component_id=c.id,
                )

    for i in project.interfaces:
        if keyword.iskeyword(i.name) or i.name in _BUILTINS | _RESERVED_TYPE_NAMES:
            error(
                f"Interface name {i.name!r} cannot be used in Python.",
                component_id=i.id,
            )
        check_methods(i, i.methods)

    for instance in [
        i
        for name in project.composition_names()
        for i in project.composition_named(name).instances
    ]:
        other = modules.setdefault(module_name(instance), instance.id)
        if other != instance.id:
            error(
                f"IDs {other!r} and {instance.id!r} map to the same Python name.",
                component_id=instance.id,
            )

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
        check_methods(d, [*d.factories, *d.methods])
    return diagnostics


@dataclass
class CompileResult:
    files: dict[str, str] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    attempts: int = 0  # Provider calls made.
    keys: dict[str, str] = field(default_factory=dict)  # "Owner.method" -> key
    generated: int = 0
    cached: int = 0
    failed: int = 0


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


def plan_requests(
    project: Project, composition: str = "default"
) -> list[ImplementationRequest]:
    """One request per method: every dataclass factory and method, then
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
        for c in d.factories:
            requests.append(
                ImplementationRequest(component=d, method=c, factory=True, **common)
            )
        for m in d.methods:
            requests.append(ImplementationRequest(component=d, method=m, **common))

    by_id = {c.id: c for c in project.components}
    graph = DependencyGraph(project, composition)
    resolver = Resolver(project, composition)
    for component_id in graph.construction_order():
        component = by_id[component_id]
        contracts = [_contract(d, resolver) for d in component.dependencies]
        for method in component.methods:
            requests.append(
                ImplementationRequest(
                    component=component, method=method, dependencies=contracts, **common
                )
            )
    return requests


def _contract(dependency, resolver: Resolver) -> DependencyContract:
    """What a consumer knows about one dependency: an interface's contract,
    or a concrete component's public methods. Never an implementation."""
    resolved = resolver.resolve(dependency.target)
    if resolved.interface is not None:
        return DependencyContract(
            alias=dependency.name,
            component_name=resolved.interface.name,
            methods=resolved.interface.methods,
            kind="map" if resolved.nodes is not None else "interface",
        )
    component = resolver.node(resolved.node).component
    return DependencyContract(
        alias=dependency.name,
        component_name=component.name,
        # Consumers only ever see public methods.
        methods=[m for m in component.methods if m.visibility == Visibility.PUBLIC],
    )


@dataclass(frozen=True)
class DependencySpec:
    """How a dependency appears in a component's constructor."""

    alias: str
    annotation: str
    module: str | None = None  # Component module to import, if concrete.
    interface: str | None = None  # Interface name to import, if any.


def dependency_specs(component: Component, resolver: Resolver) -> list[DependencySpec]:
    specs = []
    for d in component.dependencies:
        resolved = resolver.resolve(d.target)
        if resolved.interface is not None:
            name = resolved.interface.name
            annotation = f"dict[str, {name}]" if resolved.nodes is not None else name
            specs.append(DependencySpec(d.name, annotation, interface=name))
        else:
            dep = resolver.node(resolved.node).component
            specs.append(
                DependencySpec(
                    d.name, f"{module_alias(dep)}.{dep.name}", module=module_name(dep)
                )
            )
    return specs


def render_interfaces(project: Project) -> str:
    """typing.Protocol per interface (structural; documents the contracts)."""
    names = {d.id: d.name for d in project.dataclasses}
    lines = [
        "# Generated by Archie from the project's interfaces. Do not edit.",
        "",
        "from __future__ import annotations",
        "",
        "import typing",
    ]
    if project.dataclasses:
        lines.append(f"from {VALUES_MODULE} import {', '.join(sorted(names.values()))}")
    for i in project.interfaces:
        lines += ["", "", f"class {i.name}(typing.Protocol):"]
        blocks: list[list[str]] = []
        if i.description.strip():
            blocks.append(_comment(i.description, "    "))
        for m in i.methods:
            blocks.append(
                [
                    f"    {_signature(m, names)}",
                    *_comment(m.description, "        "),
                    "        ...",
                ]
            )
        if not blocks:
            blocks.append(["    pass"])
        for n, block in enumerate(blocks):
            if n:
                lines.append("")
            lines += block
    return "\n".join(lines) + "\n"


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
    factory: bool = False,
) -> list[str]:
    # Factories are implemented as Python class methods.
    head = ["    @classmethod"] if factory else []
    receiver = "cls" if factory else "self"
    return head + [
        f"    {_signature(method, names, receiver)}",
        *_comment(method.description, "        "),
        *_indent(impl.body, "        "),
    ]


def _component_method_blocks(
    method: Method, impl: Implementation, names: dict[str, str]
) -> list[list[str]]:
    """A component method. Methods that use state get a generated wrapper that
    serializes calls and restores replaced state if the method fails; the
    provider's body becomes a private implementation method."""
    if not method.uses:
        return [_method_block(method, impl, names)]
    inner = method.model_copy(update={"name": f"{INTERNAL_PREFIX}_{method.name}"})
    forward = ", ".join(f"{p.name}={p.name}" for p in method.parameters)
    call = f"self.{inner.name}({forward})"
    written = [u.name for u in method.uses if u.writes]
    lines = [
        f"    {_signature(method, names)}",
        *_comment(method.description, "        "),
    ]
    lines.append(f"        with self.{INTERNAL_PREFIX}_lock:")
    if written:
        fields = "".join(f"self.{n}, " for n in written)
        lines += [
            f"            {INTERNAL_PREFIX}_saved = ({fields})",
            "            try:",
            f"                return {call}",
            "            except BaseException:",
            "                # Transactional: undo state replaced by the failed call.",
            f"                ({fields}) = {INTERNAL_PREFIX}_saved",
            "                raise",
        ]
    else:
        lines.append(f"            return {call}")
    implementation = [
        f"    {_signature(inner, names)}",
        *_indent(impl.body, "        "),
    ]
    return [lines, implementation]


def render_values(
    dataclasses: list[Dataclass], implementations: dict[MethodKey, Implementation]
) -> str:
    """The module defining every dataclass."""
    names = {d.id: d.name for d in dataclasses}
    imports = {"dataclasses"}
    for d in dataclasses:
        imports |= _collect_imports(d.id, [*d.factories, *d.methods], implementations)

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
        for c in d.factories:
            blocks.append(
                _method_block(c, implementations[(d.id, c.name)], names, factory=True)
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
    dependencies: list[DependencySpec],
    implementations: dict[MethodKey, Implementation],
    dataclasses: list[Dataclass] | None = None,
) -> str:
    """Deterministic module source for one component."""
    dataclasses = dataclasses or []
    names = {d.id: d.name for d in dataclasses}
    imports = _collect_imports(component.id, component.methods, implementations)
    methods = [
        block
        for m in component.methods
        for block in _component_method_blocks(
            m, implementations[(component.id, m.name)], names
        )
    ]

    lines = [f"# Generated by Archie from component {component.id!r}. Do not edit.", ""]
    lines += [f"import {name}" for name in sorted(imports)]
    dep_modules = sorted({d.module for d in dependencies if d.module})
    lines += [f"from {PACKAGE} import {m} as _c_{m}" for m in dep_modules]
    interface_names = sorted({d.interface for d in dependencies if d.interface})
    if interface_names:
        lines.append(f"from {INTERFACES_MODULE} import {', '.join(interface_names)}")
    if dataclasses:
        value_names = ", ".join(sorted(names.values()))
        lines.append(f"from {VALUES_MODULE} import {value_names}")
    if component.state:
        lines.append("import threading")
    if imports or dep_modules or interface_names or dataclasses or component.state:
        lines.append("")
    lines += ["", f"class {component.name}:"]
    body: list[list[str]] = []
    if component.description.strip():
        body.append(_comment(component.description, "    "))
    if dependencies or component.state or component.settings:
        params = "".join(f", {d.alias}: {d.annotation}" for d in dependencies)
        if component.settings:
            # Settings: keyword-only, with their declared defaults.
            params += ", *" + "".join(
                f", {f.name}: {python_type(f.type, names)} = "
                + python_literal(
                    check_literal(f.default, f.type, dataclasses), f.type, dataclasses
                )
                for f in component.settings
            )
        init = [f"    def __init__(self{params}) -> None:"]
        init += [f"        self.{d.alias} = {d.alias}" for d in dependencies]
        for f in component.settings:
            init += _comment(f.description, "        ")
            init.append(f"        self.{f.name} = {f.name}  # setting (read-only)")
        for f in component.state:
            init += _comment(f.description, "        ")
            value = check_literal(f.initial, f.type, dataclasses)
            init.append(
                f"        self.{f.name} = {python_literal(value, f.type, dataclasses)}"
            )
        if component.state:
            init += [
                "        # One call at a time (actor semantics); reentrant.",
                f"        self.{INTERNAL_PREFIX}_lock = threading.RLock()",
            ]
        body.append(init)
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
def optional_item(tp):
    """T for an Optional annotation `T | None`, else None."""
    args = typing.get_args(tp)
    if typing.get_origin(tp) not in (list, dict) and type(None) in args:
        (item,) = [a for a in args if a is not type(None)]
        return item
    return None


def decode(tp, value):
    """JSON value -> Python value of the declared type (already validated)."""
    if (item := optional_item(tp)) is not None:
        return None if value is None else decode(item, value)
    if typing.get_origin(tp) is list:
        (item,) = typing.get_args(tp)
        return [decode(item, v) for v in value]
    if typing.get_origin(tp) is dict:
        _, item = typing.get_args(tp)
        return {k: decode(item, v) for k, v in value.items()}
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
    if (item := optional_item(tp)) is not None:
        return value is None or conforms(item, value)
    if typing.get_origin(tp) is list:
        (item,) = typing.get_args(tp)
        return isinstance(value, list) and all(conforms(item, v) for v in value)
    if typing.get_origin(tp) is dict:
        _, item = typing.get_args(tp)
        return isinstance(value, dict) and all(
            isinstance(k, str) and conforms(item, v) for k, v in value.items())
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
    if isinstance(value, dict):
        return {k: encode(v) for k, v in value.items()}
    return value
'''


def _construction(project: Project, resolver: Resolver) -> tuple[list[str], list[str]]:
    """Module imports and construct() lines: one object per instance reachable
    from the root, dependency-first, wired through the composition."""
    nodes = resolver.construction_order(project.root_component)
    var = {n.id: f"_n_{n.id.replace('-', '_')}" for n in nodes}
    components = list(dict.fromkeys(n.component.id for n in nodes))
    by_id = {c.id: c for c in project.components}
    imports = [
        f"from {PACKAGE} import {module_name(by_id[c])} as {module_alias(by_id[c])}"
        for c in components
    ]
    lines = []
    for node in nodes:
        call = _constructor_call(node, resolver, project, lambda n: var[n])
        label = f"  # instance {node.name}" if node.id != node.component.id else ""
        lines.append(f"    {var[node.id]} = {call}{label}")
    lines.append(f"    return {var[project.root_component]}")
    return imports, lines


def _constructor_call(node, resolver: Resolver, project: Project, ref) -> str:
    """`Class(dependency=..., setting=...)` for one node; `ref(node_id)` is
    the expression for another node's object."""
    args = []
    for alias, resolved in resolver.dependencies(node):
        if resolved.nodes is not None:
            items = ", ".join(f"{k!r}: {ref(v)}" for k, v in resolved.nodes.items())
            args.append(f"{alias}={{{items}}}")
        else:
            args.append(f"{alias}={ref(resolved.node)}")
    types = {f.name: f.type for f in node.component.settings}
    for name, literal in node.settings.items():
        value = check_literal(literal, types[name], project.dataclasses)
        rendered = python_literal(value, types[name], project.dataclasses)
        args.append(f"{name}={rendered}")
    return f"{module_alias(node.component)}.{node.component.name}({', '.join(args)})"


def _test_entry_point(
    project: Project, resolver: Resolver, order: list[Component]
) -> str:
    """The test runner: constructs fresh objects for every test call (each
    compiled component's default instance with its dependencies), decodes
    arguments by declared type, calls the method and encodes the result."""
    nodes: dict[str, object] = {}
    for component in order:
        for node in resolver.construction_order(component.id):
            nodes.setdefault(node.id, node)
    imports = [
        f"from {PACKAGE} import {module_name(c)} as {module_alias(c)}" for c in order
    ]
    if project.dataclasses:
        imports.insert(0, f"import {VALUES_MODULE} as _v")
    table = "\n".join(
        f"    {node_id!r}: lambda get: "
        + _constructor_call(node, resolver, project, lambda n: f"get({n!r})")
        + ","
        for node_id, node in nodes.items()
    )
    values = "_v" if project.dataclasses else "None"
    return (
        "# Generated by Archie. Do not edit.\n"
        "# Runs declarative tests: reads test calls as JSON from stdin and prints\n"
        "# one result per call.\n"
        "\n"
        "import dataclasses\n"
        "import json\n"
        "import math\n"
        "import sys\n"
        "import traceback\n"
        "import typing\n"
        "\n"
        + "\n".join(imports)
        + f"""

MARKER = {RESULT_MARKER!r}
VALUES = {values}
{_BOUNDARY}

# Node ID -> constructor; `get` returns (and shares) dependency objects.
NODES = {{
{table}
}}


def instantiate(node_id):
    made = {{}}

    def get(other):
        if other not in made:
            made[other] = NODES[other](get)
        return made[other]

    return get(node_id)


def callable_for(call):
    if call["kind"] == "component":
        return getattr(instantiate(call["node"]), call["method"])
    cls = getattr(VALUES, call["dataclass"])
    if call["kind"] == "factory":
        return getattr(cls, call["method"])
    return getattr(decode(cls, call["receiver"]), call["method"])


def run(call):
    try:
        fn = callable_for(call)
        hints = typing.get_type_hints(fn)
        returns = hints.pop("return", None)
        if returns is type(None):
            returns = None
        arguments = {{k: decode(hints[k], v) for k, v in call["arguments"].items()}}
        value = fn(**arguments)
        if not conforms(returns, value):
            raise TypeError(f"returned {{type(value).__name__}}, not the declared type")
        return {{"id": call["id"], "ok": True, "value": encode(value)}}
    except Exception as exc:
        traceback.print_exc()
        error = f"{{type(exc).__name__}}: {{exc}}"
        return {{"id": call["id"], "ok": False, "error": error}}


def main() -> None:
    results = [run(call) for call in json.load(sys.stdin)]
    sys.stdout.flush()
    print()
    print(MARKER + json.dumps({{"ok": True, "value": results}}))


if __name__ == "__main__":
    main()
"""
    )


def method_signatures(project: Project, composition: str = "default") -> dict[str, str]:
    """`<owner id>.<method>` -> signature, for every compiled method. Tests are
    matched against a build with these (a changed signature means the test is
    out of date for that build)."""
    graph = DependencyGraph(project, composition)
    by_id = {c.id: c for c in project.components}
    owners: list[tuple[object, str, list[Method]]] = [
        (by_id[i], "method", by_id[i].methods) for i in graph.construction_order()
    ]
    for d in project.dataclasses:
        owners.append((d, "factory", d.factories))
        owners.append((d, "method", d.methods))
    signatures = {}
    for owner, kind, methods in owners:
        for m in methods:
            params = ",".join(f"{p.name}:{p.type}" for p in m.parameters)
            signatures[f"{owner.id}.{m.name}"] = (
                f"{owner.name}:{kind}:{m.name}({params})->{m.returns}"
            )
    return signatures


def _entry_point(
    project: Project,
    resolver: Resolver,
    root: Component,
    method: Method,
    dataclasses: list[Dataclass],
) -> str:
    names = {d.id: d.name for d in dataclasses}
    module_imports, construct = _construction(project, resolver)
    if dataclasses:
        module_imports.insert(0, f"import {VALUES_MODULE} as _v")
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
    # The composition: dependency-first, one object per instance.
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
    cache=None,
    regenerate: bool = False,
    composition: str = "default",
) -> CompileResult:
    """Compile a validated project: all dataclasses and the components
    reachable from the root."""
    kwargs = {"emit": emit} if emit else {}
    generated = generate(
        plan_requests(project, composition),
        provider,
        max_attempts=max_attempts,
        workers=workers,
        cache=cache,
        regenerate=regenerate,
        **kwargs,
    )
    names = {
        **{c.id: c.name for c in project.components},
        **{d.id: d.name for d in project.dataclasses},
    }
    stats = {
        "attempts": generated.attempts,
        "keys": {f"{names[o]}.{m}": k for (o, m), k in generated.keys.items()},
        "generated": generated.generated,
        "cached": generated.cached,
        "failed": generated.failed,
    }
    if generated.diagnostics:
        return CompileResult(diagnostics=generated.diagnostics, **stats)

    files = assemble(project, generated.implementations, composition)
    return CompileResult(files=files, **stats)


def assemble(
    project: Project,
    implementations: dict[MethodKey, Implementation],
    composition: str = "default",
) -> dict[str, str]:
    """Render the program from already-accepted method implementations."""
    by_id = {c.id: c for c in project.components}
    graph = DependencyGraph(project, composition)
    resolver = Resolver(project, composition)
    order = [by_id[i] for i in graph.construction_order()]
    root = by_id[project.root_component]
    entry = next(m for m in root.methods if m.name == project.entry_method)

    files: dict[str, str] = {f"{PACKAGE}/__init__.py": ""}
    if project.dataclasses:
        files[f"{VALUES_MODULE}.py"] = render_values(
            project.dataclasses, implementations
        )
    if project.interfaces:
        files[f"{INTERFACES_MODULE}.py"] = render_interfaces(project)
    for component in order:
        files[f"{PACKAGE}/{module_name(component)}.py"] = render_component(
            component,
            dependency_specs(component, resolver),
            implementations,
            project.dataclasses,
        )
    files[ENTRY_FILE] = _entry_point(
        project, resolver, root, entry, project.dataclasses
    )
    files[TEST_ENTRY_FILE] = _test_entry_point(project, resolver, order)
    return files
