from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict


class Diagnostic(BaseModel):
    """A validation or compilation problem, located in the source model."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    severity: Literal["error", "warning"]
    code: str
    message: str
    component_id: str | None = None
    method: str | None = None


def has_errors(diagnostics: list[Diagnostic]) -> bool:
    return any(d.severity == "error" for d in diagnostics)
