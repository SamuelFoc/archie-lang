"""Compilation context and instructions for LLM method synthesis.

The LLM writes one method body at a time. It never sees other components'
implementations and never writes classes, constructors or wiring.
"""

from archie.compiler.provider import ImplementationRequest
from archie.core.models import Method

PROMPT_VERSION = "2"

PYTHON_TYPES = {
    "String": "str",
    "Integer": "int",
    "Float": "float",
    "Boolean": "bool",
    "Void": "None",
}

INSTRUCTIONS = """\
You are the implementation synthesizer of the Archie compiler.

Archie programs are made of components. Their architecture (classes, method
signatures, constructors, dependency wiring) is generated deterministically
by the compiler. Your only job is to write the BODY of ONE Python method so
that it fulfils its natural-language behavior specification.

Rules:
- Return only the statements of the method body, without the `def` line and
  without indentation of the outer level. Do not define classes.
- The method receives `self` and its declared parameters. Use them by name.
- You may call other methods of the same component as `self.<method>(...)`
  and public methods of direct dependencies as `self.<alias>.<method>(...)`,
  exactly as listed in the context. Call them with keyword arguments.
- You must not access any other component, module, attribute or state. Do
  not assign attributes on `self`: components have no persistent state.
  Local variables and nested helper functions are fine.
- Imports: list required modules in `imports` (module names only, e.g.
  "math"). Only modules from the allowed list may be used. Never write
  `import` statements in the body.
- No I/O: no printing, files, network, environment, subprocesses, time
  delays, eval/exec, getattr/setattr or dunder attributes.
- Return a value of exactly the declared return type (Boolean is not
  Integer; return float for Float). For Void, return nothing.
- Follow the behavior specification precisely, including edge cases it
  mentions. Do not invent behavior that contradicts it.
- If the specification is contradictory, or impossible to implement with
  the given signature and dependencies, do not guess: set `problem` to a
  short explanation and leave `body` empty. Otherwise set `problem` to null.
"""


def _signature(method: Method) -> str:
    params = ", ".join(f"{p.name}: {p.type.value}" for p in method.parameters)
    return f"{method.name}({params}) -> {method.returns.value}"


def _contract(method: Method, indent: str = "  ") -> str:
    private = " (private)" if method.visibility == "private" else ""
    lines = [f"{indent}- {_signature(method)}{private}"]
    description = " ".join(method.description.split())
    if description:
        lines.append(f"{indent}  Behavior: {description}")
    return "\n".join(lines)


def build_input(request: ImplementationRequest) -> str:
    component = request.component
    method = request.method
    others = [m for m in component.methods if m.name != method.name]
    sections = [
        f"Target language: Python 3.13 (prompt version {PROMPT_VERSION})",
        "Archie types map to Python as: "
        + ", ".join(f"{k} -> {v}" for k, v in PYTHON_TYPES.items()),
        f"Component: {component.name} (id: {component.id})",
        f"Responsibility: {' '.join(component.description.split())}",
        "Method to implement:\n" + _contract(method),
        "Python signature: def "
        + method.name
        + "("
        + ", ".join(
            ["self"] + [f"{p.name}: {PYTHON_TYPES[p.type]}" for p in method.parameters]
        )
        + f") -> {PYTHON_TYPES[method.returns]}",
        "Other methods of this component (callable via self):\n"
        + ("\n".join(_contract(m) for m in others) if others else "  (none)"),
    ]
    if request.dependencies:
        deps = []
        for d in request.dependencies:
            methods = "\n".join(_contract(m, "    ") for m in d.methods) or "    (none)"
            deps.append(f"  self.{d.alias}: {d.component_name}\n{methods}")
        sections.append("Direct dependencies:\n" + "\n".join(deps))
    else:
        sections.append("Direct dependencies: (none)")
    sections.append("Allowed imports: " + ", ".join(request.allowed_imports))
    if request.previous is not None:
        sections.append(
            "Your previous attempt was rejected by the compiler.\n"
            f"Previous imports: {request.previous.imports}\n"
            f"Previous body:\n{request.previous.body}\n"
            "Problems:\n"
            + "\n".join(f"- {p}" for p in request.problems)
            + "\nFix every problem."
        )
    return "\n\n".join(sections)
