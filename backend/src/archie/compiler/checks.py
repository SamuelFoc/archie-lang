"""Static checks on generated Python method bodies.

These reject obvious violations of Archie's implementation restrictions. They
are not a security boundary: generated code always runs in the isolated
runtime, because static checks cannot prove Python code is safe.
"""

import ast

from archie.compiler.provider import Implementation
from archie.compiler.provider import ImplementationRequest
from archie.core.models import ArchieType
from archie.core.types import display

ALLOWED_IMPORTS = (
    "bisect",
    "collections",
    "dataclasses",
    "datetime",
    "decimal",
    "fractions",
    "functools",
    "heapq",
    "itertools",
    "json",
    "math",
    "operator",
    "random",
    "re",
    "statistics",
    "string",
    "textwrap",
    "unicodedata",
)

FORBIDDEN_NAMES = {
    "__import__",
    "breakpoint",
    "compile",
    "delattr",
    "eval",
    "exec",
    "exit",
    "getattr",
    "globals",
    "help",
    "input",
    "locals",
    "open",
    "quit",
    "setattr",
    "vars",
}


def _is_self(node: ast.AST) -> bool:
    return isinstance(node, ast.Name) and node.id == "self"


def check_implementation(
    impl: Implementation, request: ImplementationRequest
) -> list[str]:
    """Return a list of problems; empty if the implementation is acceptable."""
    problems: list[str] = []
    method = request.method

    for name in impl.imports:
        if name.split(".")[0] not in ALLOWED_IMPORTS:
            problems.append(
                f"Import {name!r} is not allowed. Allowed modules: "
                f"{', '.join(ALLOWED_IMPORTS)}."
            )

    receiver = "cls" if request.factory else "self"
    params = ", ".join([receiver, *(p.name for p in method.parameters)])
    source = f"def __archie_method({params}):\n" + "".join(
        f"    {line}\n" for line in (impl.body.strip("\n") or "pass").splitlines()
    )
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        line = (exc.lineno or 1) - 1
        return problems + [f"Syntax error on body line {line}: {exc.msg}."]

    owner = request.component
    # Component state and this method's declared access to it.
    state_types = {f.name: f.type for f in getattr(owner, "state", [])}
    reads = {u.name for u in method.uses}
    writes = {u.name for u in method.uses if u.writes}
    callees = {m.name: m for m in owner.methods}
    settings = {f.name for f in getattr(owner, "settings", [])}
    own_methods = {m.name for m in owner.methods} | settings
    # Dataclass methods may read their fields and call factories.
    own_methods |= {f.name for f in getattr(owner, "fields", [])}
    own_methods |= {c.name for c in getattr(owner, "factories", [])}
    deps = {d.alias: {m.name for m in d.methods} for d in request.dependencies}
    # Map dependencies are plain dicts: their methods are dict methods.
    map_aliases = {d.alias for d in request.dependencies if d.kind == "map"}
    returns_value = False
    # Declared errors: raising an Archie error the method does not declare
    # is rejected (InvalidValue is declared everywhere).
    error_names = {e.name for e in request.errors}
    declared = set(request.error_names(method.fails)) | {"InvalidValue"}

    problems += _state_problems(tree, method.name, state_types, reads, writes, callees)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            problems.append(
                "Do not write import statements in the body; list modules in "
                "'imports' instead."
            )
        elif isinstance(node, ast.Global | ast.Nonlocal):
            problems.append("global and nonlocal are not allowed.")
        elif isinstance(node, ast.Yield | ast.YieldFrom | ast.Await):
            problems.append("Generators and async code are not allowed.")
        elif isinstance(node, ast.Raise) and node.exc is not None:
            raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            name = raised.id if isinstance(raised, ast.Name) else None
            if name in error_names and name not in declared:
                problems.append(
                    f"{method.name} may not raise {name}: it is not declared in "
                    f"fails (declared: {', '.join(sorted(declared)) or 'none'})."
                )
            elif name in ("ArchieError", "UndeclaredError"):
                problems.append(f"Raise a declared error, not {name}.")
        elif isinstance(node, ast.Return) and node.value is not None:
            if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                returns_value = True
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES:
                problems.append(f"{node.id} is not allowed.")
            elif node.id.startswith("_c_"):
                problems.append(
                    "Generated modules may not be referenced directly; use "
                    "declared dependencies."
                )
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                problems.append(
                    f"Access to dunder attribute {node.attr} is not allowed."
                )
            if _is_self(node.value) and node.attr in state_types:
                pass  # Checked by _state_problems.
            elif _is_self(node.value) and node.attr in settings:
                if isinstance(node.ctx, ast.Store | ast.Del):
                    problems.append(
                        f"Assigning self.{node.attr} is not allowed: settings are "
                        "read-only."
                    )
            elif _is_self(node.value):
                if isinstance(node.ctx, ast.Store | ast.Del):
                    problems.append(
                        f"Assigning self.{node.attr} is not allowed: "
                        + (
                            "dataclasses are immutable; return a new value."
                            if request.owner_is_dataclass
                            else "components have no persistent state."
                        )
                    )
                elif node.attr not in own_methods and node.attr not in deps:
                    problems.append(
                        f"self.{node.attr} is neither a method of "
                        f"{request.component.name} nor a declared dependency."
                    )
            elif (
                isinstance(node.value, ast.Attribute)
                and _is_self(node.value.value)
                and node.value.attr in deps
                and node.value.attr not in map_aliases
                and node.attr not in deps[node.value.attr]
            ):
                problems.append(
                    f"Dependency {node.value.attr} has no public method {node.attr}."
                )

    if method.returns != ArchieType.VOID and not returns_value:
        shown = display(method.returns, request.type_names())
        problems.append(f"The body must return a {shown} value.")
    # Deduplicate, keep order.
    return list(dict.fromkeys(problems))


# In-place mutators of list and map values. State values are immutable.
_MUTATORS = {
    "append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse",
    "update", "setdefault", "popitem",
}  # fmt: skip


def _state_field(node: ast.AST, state_types: dict[str, str]) -> str | None:
    """`self.<state>` -> the state name."""
    if (
        isinstance(node, ast.Attribute)
        and _is_self(node.value)
        and node.attr in state_types
    ):
        return node.attr
    return None


def _state_problems(
    tree: ast.AST,
    method_name: str,
    state_types: dict[str, str],
    reads: set[str],
    writes: set[str],
    callees: dict,
) -> list[str]:
    from archie.core.types import is_collection

    problems: list[str] = []
    for node in ast.walk(tree):
        name = _state_field(node, state_types)
        if name is not None:
            if name not in reads:
                problems.append(
                    f"self.{name} is state that {method_name} does not declare: "
                    f"add 'uses {name}' (or '*{name}' to replace it)."
                )
            elif isinstance(node.ctx, ast.Store | ast.Del) and name not in writes:
                problems.append(
                    f"{method_name} replaces self.{name} but declares read-only "
                    f"access: use '*{name}'."
                )
        # In place: self.x.append(...), self.x[k] = v, del self.x[k].
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _MUTATORS
            and (field := _state_field(node.func.value, state_types)) is not None
            and is_collection(state_types[field])
        ):
            problems.append(
                f"self.{field}.{node.func.attr}() changes state in place; assign a "
                f"new value to self.{field} instead."
            )
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.ctx, ast.Store | ast.Del)
            and (field := _state_field(node.value, state_types)) is not None
        ):
            problems.append(
                f"Item assignment on self.{field} changes state in place; assign a "
                f"new value to self.{field} instead."
            )
        # Calling own methods: their state access must be covered.
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and _is_self(node.func.value)
            and node.func.attr in callees
        ):
            callee = callees[node.func.attr]
            for use in callee.uses:
                if use.name not in reads or (use.writes and use.name not in writes):
                    mark = "*" if use.writes else ""
                    problems.append(
                        f"{method_name} calls {callee.name}, which uses "
                        f"{mark}{use.name}: declare 'uses {mark}{use.name}'."
                    )
    return problems
