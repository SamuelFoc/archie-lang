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
from archie.core.literals import expected_error
from archie.core.models import Component
from archie.core.models import Method
from archie.core.models import Project
from archie.core.models import Visibility
from archie.core.types import PRIMITIVES
from archie.core.types import breaks_containment
from archie.core.types import dataclass_ids


def validate_project(
    project: Project, composition: str = "default"
) -> list[Diagnostic]:
    """Validate the whole project; dependencies are resolved through
    `composition` (every composition's own declarations are checked)."""
    diagnostics: list[Diagnostic] = []

    def error(code: str, message: str, **where: str) -> None:
        diagnostics.append(
            Diagnostic(severity="error", code=code, message=message, **where)
        )

    names = {c.id: c.name for c in project.components}

    for component_id, count in Counter(
        [c.id for c in project.components]
        + [d.id for d in project.dataclasses]
        + [i.id for i in project.interfaces]
        + [e.id for e in project.enums]
        + [e.id for e in project.errors]
        + [i.id for i in project.composition.instances]
    ).items():
        if count > 1:
            error(
                "duplicate_component_id",
                f"ID {component_id!r} is used {count} times.",
                component_id=component_id,
            )

    # Component and dataclass names share one namespace with built-in types.
    seen_names: set[str] = {*PRIMITIVES, "List", "Map", "Optional", "InvalidValue"}
    for item in [
        *project.components,
        *project.dataclasses,
        *project.interfaces,
        *project.enums,
        *project.errors,
        *project.composition.instances,
    ]:
        if item.name in seen_names:
            error(
                "duplicate_component_name",
                f"Name {item.name!r} is already used by another component, "
                "dataclass, interface, enum, error, instance or built-in type.",
                component_id=item.id,
            )
        seen_names.add(item.name)

    _validate_dataclasses(project, error)
    _validate_enums_and_errors(project, error)
    _validate_state(project, error)
    _validate_interfaces(project, error)
    _validate_tests(project, error)
    for name in project.composition_names():
        _validate_composition(project, name, error)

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

    if composition not in project.composition_names():
        error("unknown_composition", f"There is no composition {composition!r}.")
        return diagnostics
    graph = DependencyGraph(project, composition)
    for edge in graph.missing:
        code, reason = graph.problems[(edge.consumer, edge.alias)]
        if code == "missing_dependency" and not reason.startswith("unknown interface"):
            message = (
                f"{names[edge.consumer]}.{edge.alias} refers to unknown component "
                f"{edge.dependency!r}."
            )
        else:
            message = f"{names[edge.consumer]}.{edge.alias}: {reason}."
        error(code, message, component_id=edge.consumer)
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
    for d in [*project.dataclasses, *project.errors]:
        for f in d.fields:
            yield d.id, None, f"{d.name}.{f.name}", f.type
    for c in project.components:
        for f in c.state:
            yield c.id, None, f"{c.name} state {f.name}", f.type
        for f in c.settings:
            yield c.id, None, f"{c.name} setting {f.name}", f.type
    for i in project.interfaces:
        for m in i.methods:
            yield i.id, m.name, f"{i.name}.{m.name} return type", m.returns
            for p in m.parameters:
                yield i.id, m.name, f"{i.name}.{m.name}({p.name})", p.type


def _value_type_ids(project: Project) -> set[str]:
    """IDs usable as types: dataclasses and enums (errors are not values)."""
    return {d.id for d in project.dataclasses} | {e.id for e in project.enums}


def _validate_dataclasses(project: Project, error) -> None:
    known = {d.id: d for d in project.dataclasses}
    types = _value_type_ids(project)
    component_ids = {c.id for c in project.components}

    for owner_id, method, label, type_ref in _type_uses(project):
        for ref in dataclass_ids(type_ref):
            if ref in types:
                continue
            hint = (
                " Components are not value types."
                if ref in component_ids
                else " Interfaces are not value types."
                if ref in {i.id for i in project.interfaces}
                else " Errors are not value types: declare them in fails."
                if ref in {e.id for e in project.errors}
                else ""
            )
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
            if c.returns not in (d.id, f"Optional[{d.id}]"):
                error(
                    "factory_return",
                    f"Factory {d.name}.{c.name} must return {d.name} or "
                    f"Optional[{d.name}].",
                    component_id=d.id,
                    method=c.name,
                )

    # A dataclass may not contain itself through direct (non-list) fields:
    # such a value could never be constructed.
    direct = {
        d.id: [
            f.type
            for f in d.fields
            if not breaks_containment(f.type) and f.type in known
        ]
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
                        + ". Use an Optional or List field instead.",
                        component_id=cycle[0],
                    )
            else:
                visit(nxt, [*path, nxt])

    for d in project.dataclasses:
        visit(d.id, [d.id])


def _validate_enums_and_errors(project: Project, error) -> None:
    """Enums, errors, declared failures and field constraints."""
    from archie.core.literals import bound_type_of
    from archie.core.literals import decimal_bound
    from archie.core.types import NUMERIC

    for e in project.enums:
        if not e.values:
            error("empty_enum", f"Enum {e.name} has no values.", component_id=e.id)
    for e in project.errors:
        if not e.description.strip():
            error(
                "missing_responsibility",
                f"Error {e.name} has no description.",
                component_id=e.id,
            )

    error_ids = {e.id for e in project.errors}
    for owner in [
        *project.components,
        *project.dataclasses,
        *project.interfaces,
    ]:
        for m in [*owner.methods, *getattr(owner, "factories", [])]:
            for failure in m.fails:
                if failure not in error_ids:
                    error(
                        "unknown_error",
                        f"{owner.name}.{m.name} fails with unknown error {failure!r}.",
                        component_id=owner.id,
                        method=m.name,
                    )

    for owner in [*project.dataclasses, *project.errors]:
        for f in owner.fields:
            if not (f.min or f.max):
                continue
            label = f"{owner.name}.{f.name}"
            if bound_type_of(f.type) not in NUMERIC:
                error(
                    "invalid_constraint",
                    f"{label}: only Integer, Float and Decimal fields have bounds.",
                    component_id=owner.id,
                )
                continue
            try:
                low = decimal_bound(f.min, bound_type_of(f.type)) if f.min else None
                high = decimal_bound(f.max, bound_type_of(f.type)) if f.max else None
            except LiteralError as exc:
                error("invalid_constraint", f"{label}: {exc}.", component_id=owner.id)
                continue
            if low is not None and high is not None and low > high:
                error(
                    "invalid_constraint",
                    f"{label}: the minimum is greater than the maximum.",
                    component_id=owner.id,
                )


def _validate_state(project: Project, error) -> None:
    known_types = _value_type_ids(project)
    for c in project.components:
        declared = {f.name for f in c.state}
        for f in c.state:
            if any(ref not in known_types for ref in dataclass_ids(f.type)):
                continue  # Reported as unknown_type.
            try:
                check_literal(f.initial, f.type, project.value_types())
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


def _signature(method: Method) -> tuple:
    return (
        tuple((p.name, p.type) for p in method.parameters),
        method.returns,
    )


def _validate_interfaces(project: Project, error) -> None:
    interfaces = {i.id: i for i in project.interfaces}
    for i in project.interfaces:
        if not i.description.strip():
            error(
                "missing_responsibility",
                f"Interface {i.name} has no description.",
                component_id=i.id,
            )
        for m in i.methods:
            if not m.description.strip():
                error(
                    "missing_behavior",
                    f"{i.name}.{m.name} has no behavior description.",
                    component_id=i.id,
                    method=m.name,
                )
            if m.visibility != Visibility.PUBLIC or m.uses:
                error(
                    "invalid_interface_method",
                    f"{i.name}.{m.name}: interface methods are public and use "
                    "no state.",
                    component_id=i.id,
                    method=m.name,
                )

    for c in project.components:
        for interface_id in c.implements:
            interface = interfaces.get(interface_id)
            if interface is None:
                error(
                    "unknown_interface",
                    f"{c.name} implements unknown interface {interface_id!r}.",
                    component_id=c.id,
                )
                continue
            methods = {m.name: m for m in c.methods}
            for required in interface.methods:
                own = methods.get(required.name)
                shape = (
                    f"{required.name}("
                    + ", ".join(f"{p.name}: {p.type}" for p in required.parameters)
                    + f") -> {required.returns}"
                )
                if own is None:
                    problem = f"missing method {shape}"
                elif own.visibility != Visibility.PUBLIC:
                    problem = f"{required.name} must be public"
                elif _signature(own) != _signature(required):
                    problem = f"{required.name} must have the signature {shape}"
                elif extra := [e for e in own.fails if e not in required.fails]:
                    problem = (
                        f"{required.name} may fail only with the interface's errors "
                        f"(not {', '.join(extra)})"
                    )
                else:
                    continue
                error(
                    "interface_mismatch",
                    f"{c.name} does not implement {interface.name}: {problem}.",
                    component_id=c.id,
                )

        for f in c.settings:
            if any(
                ref not in _value_type_ids(project) for ref in dataclass_ids(f.type)
            ):
                continue  # Reported as unknown_type.
            try:
                check_literal(f.default, f.type, project.value_types())
            except LiteralError as exc:
                error(
                    "invalid_setting",
                    f"{c.name} setting {f.name}: {exc}.",
                    component_id=c.id,
                )


def _validate_composition(project: Project, name: str, report) -> None:
    from archie.core.composition import map_interface
    from archie.core.composition import normalize_binding_type

    chosen = project.composition_named(name)
    prefix = "" if name == "default" else f"In the {name} composition: "

    def error(code: str, message: str, **where: str) -> None:
        report(code, prefix + message, **where)

    components = {c.id: c for c in project.components}
    interfaces = {i.id: i for i in project.interfaces}
    instances = {i.id: i for i in chosen.instances}

    if name != "default":
        # The default composition's instances are checked with all other IDs.
        taken = (
            {c.id for c in project.components}
            | {d.id for d in project.dataclasses}
            | {i.id for i in project.interfaces}
        )
        for instance_id, count in Counter(i.id for i in chosen.instances).items():
            if count > 1 or instance_id in taken:
                error(
                    "duplicate_component_id",
                    f"ID {instance_id!r} is used more than once.",
                    component_id=instance_id,
                )

    for instance in chosen.instances:
        component = components.get(instance.component)
        if component is None:
            error(
                "unknown_component",
                f"Instance {instance.name} uses unknown component "
                f"{instance.component!r}.",
                component_id=instance.id,
            )
            continue
        settings = {f.name: f for f in component.settings}
        for name, value in instance.settings.items():
            setting = settings.get(name)
            if setting is None:
                error(
                    "unknown_setting",
                    f"Instance {instance.name}: {component.name} has no setting "
                    f"{name!r}.",
                    component_id=instance.id,
                )
                continue
            try:
                check_literal(value, setting.type, project.value_types())
            except LiteralError as exc:
                error(
                    "invalid_setting",
                    f"Instance {instance.name} setting {name}: {exc}.",
                    component_id=instance.id,
                )

    def implementer(target: str) -> Component | None:
        if target in components:
            return components[target]
        instance = instances.get(target)
        return components.get(instance.component) if instance else None

    seen: set[str] = set()
    for binding in chosen.bindings:
        kind = normalize_binding_type(binding.type)
        interface_id = map_interface(kind) or kind
        interface = interfaces.get(interface_id)
        if interface is None:
            error(
                "invalid_binding",
                f"Binding for {binding.type!r}: only interfaces and "
                "Map[String, <interface>] can be bound.",
            )
            continue
        if kind in seen:
            error("duplicate_binding", f"{binding.type} is bound more than once.")
        seen.add(kind)
        is_map = map_interface(kind) is not None
        if is_map != (binding.targets is not None):
            error(
                "invalid_binding",
                f"Binding for {binding.type}: "
                + (
                    "a map binding needs targets." if is_map else "use a single target."
                ),
            )
            continue
        for target in (
            [binding.target] if binding.target else list(binding.targets.values())
        ):
            component = implementer(target)
            if component is None:
                error(
                    "invalid_binding",
                    f"Binding for {interface.name}: unknown component or instance "
                    f"{target!r}.",
                )
            elif interface.id not in component.implements:
                error(
                    "binding_mismatch",
                    f"Binding for {interface.name}: {component.name} does not "
                    f"implement {interface.name}.",
                    component_id=component.id,
                )


def _validate_tests(project: Project, error) -> None:
    """Tests must match their method: arguments, literals, receiver."""
    for owner, kind in [
        *((c, "component") for c in project.components),
        *((d, "dataclass") for d in project.dataclasses),
        *((i, "interface") for i in project.interfaces),
    ]:
        methods = [(m, False) for m in owner.methods]
        methods += [(f, True) for f in getattr(owner, "factories", [])]
        for method, is_factory in methods:
            for test in method.tests:
                label = f"{owner.name}.{method.name} test {test.name!r}"

                def fail(message: str, label=label, method=method, owner=owner) -> None:
                    error(
                        "invalid_test",
                        f"{label}: {message}.",
                        component_id=owner.id,
                        method=method.name,
                    )

                if kind == "interface":
                    fail("tests on interfaces are not supported yet")
                    continue
                params = {p.name: p.type for p in method.parameters}
                missing = [n for n in params if n not in test.arguments]
                extra = [n for n in test.arguments if n not in params]
                if missing:
                    fail(f"missing argument {', '.join(missing)}")
                if extra:
                    fail(f"unknown argument {', '.join(extra)}")
                values = [
                    (f"argument {n}", test.arguments[n], t)
                    for n, t in params.items()
                    if n in test.arguments
                ]
                failure = (
                    expected_error(test.expected, method, project.value_types())
                    if test.expected.strip()
                    else None
                )
                undeclared = _undeclared_error_name(test.expected, method, project)
                if failure is not None:
                    pass  # A declared error value (checked by expected_error).
                elif undeclared:
                    fail(
                        f"expected value: {method.name} does not declare "
                        f"{undeclared} in fails"
                    )
                elif method.returns == "Void":
                    if test.expected.strip():
                        fail("a Void method has no expected value")
                else:
                    values.append(("expected value", test.expected, method.returns))
                needs_receiver = kind == "dataclass" and not is_factory
                if needs_receiver:
                    values.append(("receiver", test.receiver, owner.id))
                elif test.receiver.strip():
                    fail("only dataclass methods have a receiver")
                for what, literal, type_ref in values:
                    try:
                        check_literal(literal, type_ref, project.value_types())
                    except LiteralError as exc:
                        fail(f"{what}: {exc}")


def _undeclared_error_name(text: str, method: Method, project: Project) -> str | None:
    """`Name` if `text` is a call to an error the method does not declare."""
    import ast

    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError:
        return None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        names = {e.name: e.id for e in project.errors}
        if node.func.id in names and names[node.func.id] not in method.fails:
            return node.func.id
    return None
