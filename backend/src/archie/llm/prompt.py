"""Compilation context and instructions for LLM method synthesis.

The LLM writes one method body at a time. It never sees other components'
implementations and never writes classes, constructors or wiring.
"""

from archie.compiler.provider import ImplementationRequest
from archie.core.models import Dataclass
from archie.core.models import Method
from archie.core.types import display

PROMPT_VERSION = "9"

PYTHON_TYPES = {
    "String": "str",
    "Integer": "int",
    "Float": "float",
    "Boolean": "bool",
    "Decimal": "decimal.Decimal",
    "Date": "datetime.date",
    "DateTime": "datetime.datetime (timezone-aware, UTC)",
    "Duration": "datetime.timedelta",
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
- The method receives `self` (or `cls` for a dataclass factory) and its
  declared parameters. Use them by name.
- You may call other methods of the same component as `self.<method>(...)`
  and public methods of direct dependencies as `self.<alias>.<method>(...)`,
  exactly as listed in the context. Call them with keyword arguments.
- You must not access any other component, module, attribute or state. Do
  not assign attributes on `self`: components have no persistent state and
  dataclasses are immutable. Dataclasses listed in the context may be used
  by name anywhere.
  Local variables and nested helper functions are fine.
- Imports: list required modules in `imports` (module names only, e.g.
  "math"). Only modules from the allowed list may be used. Never write
  `import` statements in the body.
- No I/O: no printing, files, network, environment, subprocesses, time
  delays, eval/exec, getattr/setattr or dunder attributes.
- Return a value of exactly the declared return type (Boolean is not
  Integer; return float for Float). For Void, return nothing.
- Optional[T] (Python `T | None`) means the value may be missing: return
  None for "no value" only when the specification allows it, and check
  Optional parameters and fields for None before using them.
- Errors: a method may fail only with the errors it declares in `fails`
  (and InvalidValue, raised automatically when a value violates a declared
  constraint). Raise them as `raise Name(field=...)`; they are available by
  name. Calls to dependencies may fail with their declared errors: let them
  propagate if this method also declares them, otherwise handle them. Never
  raise an Archie error the method does not declare.
- Enums are Python enum.Enum classes available by name: use members such
  as `OrderStatus.paid`; compare members, not strings.
- Decimal values are decimal.Decimal: never mix them with float. DateTime
  values are timezone-aware UTC datetimes: create them with
  tzinfo=datetime.timezone.utc. Import decimal and datetime when used.
- Follow the behavior specification precisely, including edge cases it
  mentions. Do not invent behavior that contradicts it.
- Examples (tests) listed for the method must pass. Implement the general
  behavior they illustrate; never special-case the example values.
- If the specification is contradictory, or impossible to implement with
  the given signature and dependencies, do not guess: set `problem` to a
  short explanation and leave `body` empty. Otherwise set `problem` to null.
"""


def _examples(method: Method, receiver_owner) -> list[str]:
    """The method's declarative tests, as calls with expected results."""
    if not method.tests:
        return []
    lines = []
    for test in method.tests:
        args = ", ".join(f"{k}={v}" for k, v in test.arguments.items())
        call = f"{method.name}({args})"
        if receiver_owner is not None and test.receiver.strip():
            call = f"{test.receiver}.{call}"
        outcome = "succeeds" if method.returns == "Void" else f"== {test.expected}"
        lines.append(f"  - {test.name}: {call} {outcome}")
    return ["Examples that must pass (literals in Python syntax):\n" + "\n".join(lines)]


def _signature(method: Method, names: dict[str, str]) -> str:
    params = ", ".join(f"{p.name}: {display(p.type, names)}" for p in method.parameters)
    return f"{method.name}({params}) -> {display(method.returns, names)}"


def _contract(
    method: Method, names: dict[str, str], indent: str = "  ", prefix: str = ""
) -> str:
    private = " (private)" if method.visibility == "private" else ""
    uses = (
        " uses " + ", ".join(("*" if u.writes else "") + u.name for u in method.uses)
        if method.uses
        else ""
    )
    fails = (
        " fails " + ", ".join(names.get(e, e) for e in method.fails)
        if method.fails
        else ""
    )
    lines = [f"{indent}- {prefix}{_signature(method, names)}{private}{uses}{fails}"]
    description = " ".join(method.description.split())
    if description:
        lines.append(f"{indent}  Behavior: {description}")
    return "\n".join(lines)


def _python_type(type_ref: str, names: dict[str, str]) -> str:
    from archie.compiler.python_target import python_type

    return python_type(type_ref, names)


def _dataclass_context(d: Dataclass, names: dict[str, str], own: bool) -> str:
    fields = ", ".join(f"{f.name}: {display(f.type, names)}" for f in d.fields)
    lines = [f"  {d.name}({fields})"]
    if d.description.strip():
        lines.append(f"    {' '.join(d.description.split())}")
    for f in d.fields:
        if f.description.strip():
            lines.append(f"    field {f.name}: {' '.join(f.description.split())}")
    # Private members are visible only inside the dataclass itself.
    visible = [m for m in d.factories if own or m.visibility == "public"]
    lines += [_contract(m, names, "    ", f"factory {d.name}.") for m in visible]
    visible = [m for m in d.methods if own or m.visibility == "public"]
    lines += [_contract(m, names, "    ", "method ") for m in visible]
    return "\n".join(lines)


def build_input(request: ImplementationRequest) -> str:
    owner = request.component
    method = request.method
    names = request.type_names()
    others = [
        m
        for m in [*owner.methods, *getattr(owner, "factories", [])]
        if m.name != method.name
    ]
    params = [f"{p.name}: {_python_type(p.type, names)}" for p in method.parameters]
    receiver = "cls" if request.factory else "self"
    returns = _python_type(method.returns, names)
    if request.owner_is_dataclass:
        role = (
            f"Factory of dataclass {owner.name}: a @classmethod that creates "
            f"and returns a new {owner.name} (use cls(...) or {owner.name}(...))."
            if request.factory
            else f"Method of the immutable dataclass {owner.name}. Read fields "
            "through self; never change them. Return new values instead, e.g. "
            "with dataclasses.replace(self, ...)."
        )
        identity = f"Dataclass: {owner.name} (id: {owner.id})"
    else:
        role = "Method of a component (one shared instance per program run)."
        identity = f"Component: {owner.name} (id: {owner.id})"
    sections = [
        f"Target language: Python 3.13 (prompt version {PROMPT_VERSION})",
        "Archie types map to Python as: "
        + ", ".join(f"{k} -> {v}" for k, v in PYTHON_TYPES.items())
        + ", List[T] -> list[T], Map[String, V] -> dict[str, V]"
        + ", Optional[T] -> T | None, dataclasses -> frozen Python dataclasses",
        identity,
        f"Description: {' '.join(owner.description.split())}",
        role,
        "Method to implement:\n" + _contract(method, names),
        *_examples(method, owner if request.owner_is_dataclass else None),
        f"Python signature: def {method.name}({', '.join([receiver, *params])})"
        f" -> {returns}",
        "Other methods of this "
        + ("dataclass" if request.owner_is_dataclass else "component")
        + " (callable via self or cls):\n"
        + ("\n".join(_contract(m, names) for m in others) if others else "  (none)"),
    ]
    settings = getattr(owner, "settings", [])
    if settings:
        lines = []
        for f in settings:
            line = f"  self.{f.name}: {display(f.type, names)} (default {f.default})"
            if f.description.strip():
                line += f"  ({' '.join(f.description.split())})"
            lines.append(line)
        sections.append(
            "Settings of this component (read-only; their values are chosen when "
            "the program is assembled, so never assume the default):\n"
            + "\n".join(lines)
        )
    state = getattr(owner, "state", [])
    if state:
        lines = []
        for f in state:
            line = f"  self.{f.name}: {display(f.type, names)} = {f.initial}"
            if f.description.strip():
                line += f"  ({' '.join(f.description.split())})"
            lines.append(line)
        reads = [u.name for u in method.uses]
        writes = [u.name for u in method.uses if u.writes]
        access = (
            f"This method may read: {', '.join(reads)}."
            + (
                f" It may replace: {', '.join(writes)}."
                if writes
                else " It must not change state."
            )
            if reads
            else "This method must not access state."
        )
        sections.append(
            "State of this component (one shared instance; values are immutable: "
            "to change a field, assign a new value to self.<field>; never modify "
            "a value in place, e.g. no .append() or item assignment):\n"
            + "\n".join(lines)
            + "\n"
            + access
        )
    if request.dataclasses:
        sections.append(
            "Dataclasses (frozen; available by name; construct with "
            "Name(field=...); create modified copies with dataclasses.replace):\n"
            + "\n".join(
                _dataclass_context(d, names, d.id == owner.id)
                for d in request.dataclasses
            )
        )
    if request.enums:
        sections.append(
            "Enums (enum.Enum; available by name):\n"
            + "\n".join(
                f"  {e.name}: {', '.join(v.name for v in e.values)}"
                + (f"  ({' '.join(e.description.split())})" if e.description else "")
                for e in request.enums
            )
        )
    if request.errors:
        sections.append(
            "Errors (exceptions; available by name; raise with Name(field=...)):\n"
            + "\n".join(
                f"  {e.name}("
                + ", ".join(f"{f.name}: {display(f.type, names)}" for f in e.fields)
                + f")  ({' '.join(e.description.split())})"
                for e in request.errors
            )
            + "\n  InvalidValue(message: String)  (a constraint was violated)"
        )
    if request.owner_is_dataclass:
        pass  # Dataclasses have no dependencies.
    elif request.dependencies:
        deps = []
        for d in request.dependencies:
            methods = (
                "\n".join(_contract(m, names, "    ") for m in d.methods)
                or "    (none)"
            )
            if d.kind == "map":
                head = (
                    f"  self.{d.alias}: dict[str, {d.component_name}] (a map from "
                    f"key to {d.component_name} implementations; each value has:)"
                )
            elif d.kind == "interface":
                head = (
                    f"  self.{d.alias}: {d.component_name} (an interface; the "
                    "implementation is chosen when the program is assembled)"
                )
            else:
                head = f"  self.{d.alias}: {d.component_name}"
            deps.append(f"{head}\n{methods}")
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
