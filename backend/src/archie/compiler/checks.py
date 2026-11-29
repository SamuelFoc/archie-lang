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

    receiver = "cls" if request.constructor else "self"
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
    own_methods = {m.name for m in owner.methods}
    # Dataclass methods may read their fields and call constructors.
    own_methods |= {f.name for f in getattr(owner, "fields", [])}
    own_methods |= {c.name for c in getattr(owner, "constructors", [])}
    deps = {d.alias: {m.name for m in d.methods} for d in request.dependencies}
    returns_value = False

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
            if _is_self(node.value):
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
