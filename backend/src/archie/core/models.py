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


class Method(SourceModel):
    name: Identifier
    description: DescriptionText = ""
    parameters: list[Parameter] = Field(default_factory=list, strict=True)
    returns: TypeRef
    visibility: Visibility = Visibility.PUBLIC

    @model_validator(mode="after")
    def validate_parameter_names(self) -> "Method":
        _require_unique([p.name for p in self.parameters], "parameter name")
        return self


class Dependency(SourceModel):
    name: Identifier
    component_id: ComponentId


class Component(SourceModel):
    id: ComponentId
    name: Identifier
    description: DescriptionText = ""
    dependencies: list[Dependency] = Field(default_factory=list, strict=True)
    methods: list[Method] = Field(default_factory=list, strict=True)

    @model_validator(mode="after")
    def validate_local_names(self) -> "Component":
        aliases = [d.name for d in self.dependencies]
        methods = [m.name for m in self.methods]
        _require_unique(aliases, "dependency alias")
        _require_unique(methods, "method name")
        collisions = set(aliases) & set(methods)
        if collisions:
            raise ValueError(f"Dependency/method name collision: {sorted(collisions)}")
        return self


class DataclassField(SourceModel):
    name: Identifier
    type: TypeRef
    description: DescriptionText = ""

    @model_validator(mode="after")
    def validate_type(self) -> "DataclassField":
        if self.type == ArchieType.VOID:
            raise ValueError("Void is not a valid field type")
        return self


class Dataclass(SourceModel):
    """An immutable value type with fields, constructors and methods.

    Constructors create a value from other data (they have no instance);
    methods operate on an instance and return new values instead of changing
    it. Dataclasses cannot depend on components.
    """

    id: ComponentId
    name: Identifier
    description: DescriptionText = ""
    fields: list[DataclassField] = Field(default_factory=list, strict=True)
    constructors: list[Method] = Field(default_factory=list, strict=True)
    methods: list[Method] = Field(default_factory=list, strict=True)

    @model_validator(mode="after")
    def validate_local_names(self) -> "Dataclass":
        _require_unique(
            [f.name for f in self.fields]
            + [c.name for c in self.constructors]
            + [m.name for m in self.methods],
            "field, constructor or method name",
        )
        return self


class ProjectManifest(SourceModel):
    schema_version: Literal[1]
    name: NonBlankText
    root_component: ComponentId
    entry_method: Identifier

    @model_validator(mode="before")
    @classmethod
    def validate_version(cls, data):
        if isinstance(data, dict) and "schema_version" in data:
            if type(data["schema_version"]) is not int:
                raise ValueError("schema_version must be an integer")
        return data


class Project(ProjectManifest):
    """Combined in-memory representation of manifest and component files."""

    components: list[Component] = Field(strict=True)
    dataclasses: list[Dataclass] = Field(default_factory=list, strict=True)


def _require_unique(names: list[str], label: str) -> None:
    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise ValueError(f"Duplicate {label}: {name}")
        seen.add(name)
