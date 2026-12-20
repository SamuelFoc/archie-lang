"""Archie v0.1 source schema (Python 3.10+, Pydantic 2).

Structural validation lives here. Cross-component validation, filesystem
loading, compilation and execution belong in separate services.
"""

from enum import StrEnum
from typing import Annotated
from typing import Literal

from pydantic import AfterValidator
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import StringConstraints
from pydantic import model_validator


def _check_identifier(value: str) -> str:
    if value == "self" or value.startswith("__"):
        raise ValueError(f"Reserved identifier: {value}")
    return value


def _nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("Must not be blank")
    return value


Identifier = Annotated[
    str,
    StringConstraints(strict=True, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$"),
    AfterValidator(_check_identifier),
]
ComponentId = Annotated[
    str,
    StringConstraints(strict=True, pattern=r"^[a-z][a-z0-9]*([-_][a-z0-9]+)*$"),
]
# Editor organization only (no semantics): "billing/carts". Empty = top level.
FolderPath = Annotated[
    str,
    StringConstraints(
        strict=True, pattern=r"^([A-Za-z0-9_ -]+(/[A-Za-z0-9_ -]+)*)?$", max_length=200
    ),
]
NonBlankText = Annotated[str, StringConstraints(strict=True), AfterValidator(_nonblank)]


def _check_type(value: str) -> str:
    from archie.core.types import normalize

    return normalize(value)


# A type reference: a built-in type, a dataclass ID or List[...]. See
# archie.core.types. Built-in names compare equal to ArchieType members.
TypeRef = Annotated[str, StringConstraints(strict=True), AfterValidator(_check_type)]


class ArchieType(StrEnum):
    STRING = "String"
    INTEGER = "Integer"
    FLOAT = "Float"
    BOOLEAN = "Boolean"
    VOID = "Void"
    # Layer 12.
    DECIMAL = "Decimal"
    DATE = "Date"
    DATETIME = "DateTime"
    DURATION = "Duration"


class Visibility(StrEnum):
    PUBLIC = "public"  # Callable by the component and by its consumers.
    PRIVATE = "private"  # Callable only by the component's own methods.


class SourceModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        # Responses always include defaulted fields; mark them required there.
        json_schema_serialization_defaults_required=True,
    )


class Parameter(SourceModel):
    name: Identifier
    type: TypeRef

    @model_validator(mode="after")
    def validate_type(self) -> "Parameter":
        if self.type == ArchieType.VOID:
            raise ValueError("Void is not a valid parameter type")
        return self


# Behavioral descriptions may be blank while a program is being drafted.
# Requiring them to be nonblank is a build-time (semantic) check.
DescriptionText = Annotated[str, StringConstraints(strict=True)]


class StateUse(SourceModel):
    """A method's declared access to a state field: read, or replace (`*x`)."""

    name: Identifier
    writes: bool = False


class MethodTest(SourceModel):
    """An example the method must satisfy: call it with `arguments` and
    expect `expected`. Values are Python-style literals (like state initial
    values), checked against the method's types.

    `receiver` is the instance for dataclass methods (`Money(cents=1, ...)`);
    empty otherwise. `expected` is empty for Void methods (the call must
    succeed).
    """

    name: str = Field(strict=True, min_length=1, max_length=120)
    arguments: dict[str, str] = Field(default_factory=dict, strict=True)
    expected: str = Field(default="", strict=True)
    receiver: str = Field(default="", strict=True)


class Method(SourceModel):
    name: Identifier
    description: DescriptionText = ""
    parameters: list[Parameter] = Field(default_factory=list, strict=True)
    returns: TypeRef
    visibility: Visibility = Visibility.PUBLIC
    # Component state this method reads or replaces; empty means none.
    uses: list[StateUse] = Field(default_factory=list, strict=True)
    # Declarative tests (Layer 9).
    tests: list[MethodTest] = Field(default_factory=list, strict=True)
    # Declared errors (error IDs) the method may fail with (Layer 12).
    fails: list[ComponentId] = Field(default_factory=list, strict=True)

    @model_validator(mode="after")
    def validate_parameter_names(self) -> "Method":
        _require_unique([p.name for p in self.parameters], "parameter name")
        _require_unique(self.fails, "declared error")
        _require_unique([u.name for u in self.uses], "state use")
        _require_unique([t.name for t in self.tests], "test name")
        return self


class Dependency(SourceModel):
    """A local alias for something the component requires.

    `target` is a component ID (its default instance), a named instance ID,
    an interface ID (resolved through the composition's bindings) or
    `Map[String, <interface id>]` (a map binding).
    """

    name: Identifier
    target: str = Field(
        strict=True,
        pattern=r"^(Map\[String, ?[a-z][a-z0-9-_]*\]|[a-z][a-z0-9]*([-_][a-z0-9]+)*)$",
    )

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_component_id(cls, data):
        # Before Layer 7 the target was called "component_id".
        if isinstance(data, dict) and "component_id" in data and "target" not in data:
            data = {**data, "target": data["component_id"]}
            del data["component_id"]
        return data


class StateField(SourceModel):
    """Component state: a typed, immutable value with a literal initial value.

    `initial` is a Python-style literal (e.g. `0.0`, `[]`, `{}`,
    `Cart(items=[], total=0.0)`); it is checked against `type` when building.
    """

    name: Identifier
    type: TypeRef
    initial: str = Field(default="", strict=True)
    description: DescriptionText = ""

    @model_validator(mode="after")
    def validate_type(self) -> "StateField":
        if self.type == ArchieType.VOID:
            raise ValueError("Void is not a valid state type")
        return self


class SettingField(SourceModel):
    """A read-only setting with a literal default; a composition instance may
    override it (`instance x = Component(name=value)`)."""

    name: Identifier
    type: TypeRef
    default: str = Field(default="", strict=True)
    description: DescriptionText = ""

    @model_validator(mode="after")
    def validate_type(self) -> "SettingField":
        if self.type == ArchieType.VOID:
            raise ValueError("Void is not a valid setting type")
        return self


class Component(SourceModel):
    id: ComponentId
    name: Identifier
    description: DescriptionText = ""
    folder: FolderPath = ""
    # Interfaces this component implements (by ID): `component X: Iface`.
    implements: list[ComponentId] = Field(default_factory=list, strict=True)
    dependencies: list[Dependency] = Field(default_factory=list, strict=True)
    settings: list[SettingField] = Field(default_factory=list, strict=True)
    state: list[StateField] = Field(default_factory=list, strict=True)
    methods: list[Method] = Field(default_factory=list, strict=True)

    @model_validator(mode="after")
    def validate_local_names(self) -> "Component":
        aliases = [d.name for d in self.dependencies]
        methods = [m.name for m in self.methods]
        state = [f.name for f in self.state]
        settings = [f.name for f in self.settings]
        _require_unique(aliases, "dependency alias")
        _require_unique(methods, "method name")
        _require_unique(state, "state name")
        _require_unique(settings, "setting name")
        _require_unique(self.implements, "implemented interface")
        groups = [set(aliases), set(methods), set(state), set(settings)]
        collisions = {
            name
            for i, a in enumerate(groups)
            for b in groups[i + 1 :]
            for name in a & b
        }
        if collisions:
            raise ValueError(
                f"Dependency/setting/state/method name collision: {sorted(collisions)}"
            )
        return self


class DataclassField(SourceModel):
    name: Identifier
    type: TypeRef
    description: DescriptionText = ""
    # Inclusive numeric bounds (literals, e.g. "1" or "0.00"); empty = none.
    # Only for Integer, Float and Decimal fields; checked on construction.
    min: str = Field(default="", strict=True)
    max: str = Field(default="", strict=True)

    @model_validator(mode="after")
    def validate_type(self) -> "DataclassField":
        if self.type == ArchieType.VOID:
            raise ValueError("Void is not a valid field type")
        return self


class Dataclass(SourceModel):
    """An immutable value type with fields, factories and methods.

    Factories create a value of the dataclass from other data (they have no
    instance and must return the dataclass); the plain field constructor is
    generated by the compiler.
    methods operate on an instance and return new values instead of changing
    it. Dataclasses cannot depend on components.
    """

    id: ComponentId
    name: Identifier
    description: DescriptionText = ""
    folder: FolderPath = ""
    fields: list[DataclassField] = Field(default_factory=list, strict=True)
    factories: list[Method] = Field(default_factory=list, strict=True)
    methods: list[Method] = Field(default_factory=list, strict=True)

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_constructors(cls, data):
        # Early v0.0.5 files called factories "constructors".
        if (
            isinstance(data, dict)
            and "constructors" in data
            and "factories" not in data
        ):
            data = {**data, "factories": data["constructors"]}
            del data["constructors"]
        return data

    @model_validator(mode="after")
    def validate_local_names(self) -> "Dataclass":
        _require_unique(
            [f.name for f in self.fields]
            + [f.name for f in self.factories]
            + [m.name for m in self.methods],
            "field, factory or method name",
        )
        return self


EnumValueName = Annotated[
    str,
    StringConstraints(strict=True, pattern=r"^[a-z][A-Za-z0-9_]*$"),
    AfterValidator(_check_identifier),
]


class EnumValue(SourceModel):
    name: EnumValueName
    description: DescriptionText = ""


class EnumType(SourceModel):
    """A closed set of named values: `enum OrderStatus  new | paid | shipped`."""

    id: ComponentId
    name: Identifier
    description: DescriptionText = ""
    folder: FolderPath = ""
    values: list[EnumValue] = Field(default_factory=list, strict=True)

    @model_validator(mode="after")
    def validate_values(self) -> "EnumType":
        _require_unique([v.name for v in self.values], "enum value")
        return self


class ErrorType(SourceModel):
    """A declared error: part of the public contract of the methods that
    declare it in `fails`. Fields describe the failure (like a dataclass)."""

    id: ComponentId
    name: Identifier
    description: DescriptionText = ""
    folder: FolderPath = ""
    fields: list[DataclassField] = Field(default_factory=list, strict=True)

    @model_validator(mode="after")
    def validate_fields(self) -> "ErrorType":
        _require_unique([f.name for f in self.fields], "field name")
        return self


class Interface(SourceModel):
    """A named set of public method contracts that components implement."""

    id: ComponentId
    name: Identifier
    description: DescriptionText = ""
    folder: FolderPath = ""
    methods: list[Method] = Field(default_factory=list, strict=True)

    @model_validator(mode="after")
    def validate_methods(self) -> "Interface":
        _require_unique([m.name for m in self.methods], "method name")
        return self


class Instance(SourceModel):
    """A separately configured instance of a component:
    `instance userCache = Cache(maxSize=100)`."""

    id: ComponentId
    name: Identifier
    component: ComponentId
    # Setting name -> Python-style literal overriding the default.
    settings: dict[str, str] = Field(default_factory=dict, strict=True)


class Binding(SourceModel):
    """Which concrete instance(s) fill a required interface.

    `type` is an interface ID (`target`: a component or instance ID) or
    `Map[String, <interface id>]` (`targets`: key -> component or instance ID).
    """

    type: str = Field(strict=True)
    target: str | None = None
    targets: dict[str, str] | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> "Binding":
        if (self.target is None) == (self.targets is None):
            raise ValueError("A binding has either a target or targets")
        return self


class Composition(SourceModel):
    """How the program is assembled: bindings and named instances.

    Stored in `composition.json`; optional (empty means: every required
    component is its default instance).
    """

    instances: list[Instance] = Field(default_factory=list, strict=True)
    bindings: list[Binding] = Field(default_factory=list, strict=True)


class ProjectManifest(SourceModel):
    schema_version: Literal[1]
    name: NonBlankText
    root_component: ComponentId
    entry_method: Identifier
    # Editor folders, including empty ones; items name theirs in `folder`.
    folders: list[FolderPath] = Field(default_factory=list, strict=True)

    @model_validator(mode="before")
    @classmethod
    def validate_version(cls, data):
        if isinstance(data, dict) and "schema_version" in data:
            if type(data["schema_version"]) is not int:
                raise ValueError("schema_version must be an integer")
        return data


CompositionName = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[a-z][a-z0-9]*([-_][a-z0-9]+)*$")
]

DEFAULT_COMPOSITION = "default"


class Project(ProjectManifest):
    """Combined in-memory representation of manifest and component files."""

    components: list[Component] = Field(strict=True)
    dataclasses: list[Dataclass] = Field(default_factory=list, strict=True)
    interfaces: list[Interface] = Field(default_factory=list, strict=True)
    enums: list[EnumType] = Field(default_factory=list, strict=True)
    errors: list[ErrorType] = Field(default_factory=list, strict=True)
    # The default composition (`composition.json`) and further named ones
    # (`compositions/<name>.json`), e.g. "testing" with fakes.
    composition: Composition = Field(default_factory=Composition)
    compositions: dict[CompositionName, Composition] = Field(
        default_factory=dict, strict=True
    )

    @model_validator(mode="after")
    def validate_composition_names(self) -> "Project":
        if DEFAULT_COMPOSITION in self.compositions:
            raise ValueError('"default" is the name of composition.json')
        return self

    def composition_named(self, name: str) -> Composition:
        """The default composition or a named one; KeyError if unknown."""
        if name == DEFAULT_COMPOSITION:
            return self.composition
        return self.compositions[name]

    def composition_names(self) -> list[str]:
        return [DEFAULT_COMPOSITION, *sorted(self.compositions)]

    def value_types(self) -> list["Dataclass | EnumType | ErrorType"]:
        """Every user-defined value type (for literals and Python names)."""
        return [*self.dataclasses, *self.enums, *self.errors]

    def type_names(self) -> dict[str, str]:
        """ID -> name of dataclasses, enums and errors (display, Python)."""
        return {t.id: t.name for t in self.value_types()}


def _require_unique(names: list[str], label: str) -> None:
    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise ValueError(f"Duplicate {label}: {name}")
        seen.add(name)


# Built in: a violated field constraint (`quantity: Integer ≥ 1`). Every
# method may fail with it without declaring it.
INVALID_VALUE = ErrorType(
    id="invalid-value",
    name="InvalidValue",
    description="A value violates a declared constraint.",
    fields=[DataclassField(name="message", type="String")],
)
