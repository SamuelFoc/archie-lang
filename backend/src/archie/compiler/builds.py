"""Storage of successful builds, separate from project source.

<builds root>/<build id>/manifest.json   build metadata
<builds root>/<build id>/src/*.py        generated source
<builds root>/<build id>/source.json     the project source it was built from

Builds are immutable. Before a build is run, its files are checked against
the hashes in the manifest (`verify`), so a damaged build is never executed.
"""

import hashlib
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


class BuildCorruptedError(RuntimeError):
    """Stored files no longer match the manifest's hashes."""

    def __init__(self, build_id: str, files: list[str]) -> None:
        super().__init__(
            f"Build {build_id[:8]} is damaged ({', '.join(files)} changed or "
            "missing): build again."
        )
        self.files = files


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class BuildStatistics(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    generated: int = 0  # Methods implemented by the provider.
    cached: int = 0  # Methods reused from the cache.
    provider_calls: int = 0
    failed: int = 0
    duration_ms: int = 0


class BuildManifest(BaseModel):
    """Immutable record of a successful build."""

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
    # Layer 8: reproducibility and incremental compilation.
    source_hash: str = ""  # Of the source snapshot (see source_hash()).
    file_hashes: dict[str, str] = {}  # Generated file -> SHA-256.
    method_keys: dict[str, str] = {}  # "Owner.method" -> implementation cache key.
    statistics: BuildStatistics = BuildStatistics()
    compiler_version: str = ""
    prompt_version: str = ""
    composition: str = "default"  # Which composition assembled this build.
    # "<owner id>.<method>" -> signature of every compiled method (tests).
    method_signatures: dict[str, str] = {}


class DataclassShape(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    id: str
    name: str
    fields: list[DataclassField]
    # Enums: the value names (no fields). Dataclasses: empty.
    values: list[str] = []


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

    def create(
        self, files: dict[str, str], source: str | None = None, **manifest_fields
    ) -> Build:
        """Store a build; `source` is the project source JSON it was built from."""
        manifest = BuildManifest(
            id=uuid.uuid4().hex,
            created_at=datetime.now(UTC),
            files=sorted(files),
            file_hashes={
                name: _sha256(content) for name, content in sorted(files.items())
            },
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
        if source is not None:
            (path / "source.json").write_text(source, encoding="utf-8")
        # Written last: a build without a manifest is incomplete and ignored.
        (path / "manifest.json").write_text(
            manifest.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        return Build(manifest=manifest, sources=files)

    def list(self, project_id: str) -> list[BuildManifest]:
        """Successful builds of a project, newest first."""
        manifests = []
        if self.root.is_dir():
            for path in self.root.iterdir():
                try:
                    manifest = BuildManifest.model_validate_json(
                        (path / "manifest.json").read_text(encoding="utf-8")
                    )
                except (OSError, ValueError):
                    continue  # Incomplete or unreadable build.
                if manifest.project_id == project_id:
                    manifests.append(manifest)
        return sorted(manifests, key=lambda m: m.created_at, reverse=True)

    def get(self, build_id: str) -> Build:
        path = self._path(build_id)
        try:
            manifest = BuildManifest.model_validate_json(
                (path / "manifest.json").read_text(encoding="utf-8")
            )
        except FileNotFoundError:
            raise BuildNotFoundError(build_id) from None
        sources = {}
        for name in manifest.files:
            try:
                sources[name] = (path / "src" / name).read_text(encoding="utf-8")
            except OSError:
                sources[name] = ""  # Reported by verify().
        return Build(manifest=manifest, sources=sources)

    def source(self, build_id: str) -> str | None:
        """The project source JSON of a build (None for builds before v0.1.0)."""
        try:
            return (self._path(build_id) / "source.json").read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def verify(self, build: Build) -> None:
        """Raise BuildCorruptedError unless every file on disk matches its hash
        and no other files were added."""
        src = self.source_dir(build.manifest.id)
        expected = build.manifest.file_hashes
        bad = []
        for name in build.manifest.files:
            try:
                content = (src / name).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                bad.append(name)
                continue
            if expected and expected.get(name) != _sha256(content):
                bad.append(name)
        if src.is_dir():
            present = {
                p.relative_to(src).as_posix()
                for p in src.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts
            }
            bad += sorted(present - set(build.manifest.files))
        if bad:
            raise BuildCorruptedError(build.manifest.id, bad)
