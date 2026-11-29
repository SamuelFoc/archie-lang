"""Storage of successful builds, separate from project source.

<builds root>/<build id>/manifest.json   build metadata
<builds root>/<build id>/src/*.py        generated source
"""

import re
import uuid
from datetime import UTC
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel
from pydantic import ConfigDict

from archie.core.models import DataclassField
from archie.core.models import Parameter

_BUILD_ID = re.compile(r"^[0-9a-f]{32}$")


class BuildNotFoundError(LookupError):
    pass


class BuildManifest(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    project_id: str
    project_name: str
    created_at: datetime
    provider: str
    model: str | None = None
    reasoning_effort: str | None = None
    provider_calls: int = 0
    target: str
    root_component: str
    entry_method: str
    entry_parameters: list[Parameter]
    entry_returns: str
    # Field layouts of all dataclasses, to check run arguments and to build
    # input forms without the project source.
    dataclasses: list["DataclassShape"] = []
    files: list[str]


class DataclassShape(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    name: str
    fields: list[DataclassField]


BuildManifest.model_rebuild()


class Build(BaseModel):
    manifest: BuildManifest
    sources: dict[str, str]


class BuildStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def source_dir(self, build_id: str) -> Path:
        return self._path(build_id) / "src"

    def _path(self, build_id: str) -> Path:
        if not _BUILD_ID.fullmatch(build_id):
            raise BuildNotFoundError(build_id)
        return self.root / build_id

    def create(self, files: dict[str, str], **manifest_fields) -> Build:
        manifest = BuildManifest(
            id=uuid.uuid4().hex,
            created_at=datetime.now(UTC),
            files=sorted(files),
            **manifest_fields,
        )
        path = self._path(manifest.id)
        src = path / "src"
        src.mkdir(parents=True)
        for name, content in files.items():
            file = (src / name).resolve()
            if not file.is_relative_to(src.resolve()):
                raise ValueError(f"Unsafe build file name: {name!r}")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        # Written last: a build without a manifest is incomplete and ignored.
        (path / "manifest.json").write_text(
            manifest.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        return Build(manifest=manifest, sources=files)

    def get(self, build_id: str) -> Build:
        path = self._path(build_id)
        try:
            manifest = BuildManifest.model_validate_json(
                (path / "manifest.json").read_text(encoding="utf-8")
            )
        except FileNotFoundError:
            raise BuildNotFoundError(build_id) from None
        sources = {
            name: (path / "src" / name).read_text(encoding="utf-8")
            for name in manifest.files
        }
        return Build(manifest=manifest, sources=sources)
