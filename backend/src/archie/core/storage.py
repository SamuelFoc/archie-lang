import os
from pathlib import Path

from archie.core.models import Component
from archie.core.models import Composition
from archie.core.models import Dataclass
from archie.core.models import EnumType
from archie.core.models import ErrorType
from archie.core.models import Interface
from archie.core.models import Project
from archie.core.models import ProjectManifest

MANIFEST_FILE = "archie.json"
COMPONENTS_DIR = "components"
DATACLASSES_DIR = "dataclasses"
INTERFACES_DIR = "interfaces"
ENUMS_DIR = "enums"
ERRORS_DIR = "errors"
COMPOSITION_FILE = "composition.json"
COMPOSITIONS_DIR = "compositions"


def _write_atomic(path: Path, text: str) -> None:
    """Write via a temporary file so a crash never leaves a half-written file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def source_hash(project: Project) -> str:
    """SHA-256 of the program source, ignoring editor metadata (folders)."""
    import hashlib
    import json

    data = project.model_dump(mode="json")
    data.pop("folders", None)
    for kind in ("components", "dataclasses", "interfaces", "enums", "errors"):
        for item in data.get(kind, []):
            item.pop("folder", None)
    blob = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


class ProjectStorage:
    """Load and save a single project directory (manifest + component files)."""

    def load(self, path: Path) -> Project:
        manifest = ProjectManifest.model_validate_json(
            (path / MANIFEST_FILE).read_text(encoding="utf-8")
        )

        components_path = path / COMPONENTS_DIR

        if not components_path.is_dir():
            raise FileNotFoundError(components_path)

        components = [
            Component.model_validate_json(file.read_text(encoding="utf-8"))
            for file in sorted(components_path.glob("*.json"))
        ]

        dataclasses_path = path / DATACLASSES_DIR
        dataclasses = [
            Dataclass.model_validate_json(file.read_text(encoding="utf-8"))
            for file in sorted(dataclasses_path.glob("*.json"))
        ]  # The directory is optional: projects before Layer 5 have none.

        interfaces = [
            Interface.model_validate_json(file.read_text(encoding="utf-8"))
            for file in sorted((path / INTERFACES_DIR).glob("*.json"))
        ]
        enums = [
            EnumType.model_validate_json(file.read_text(encoding="utf-8"))
            for file in sorted((path / ENUMS_DIR).glob("*.json"))
        ]
        errors = [
            ErrorType.model_validate_json(file.read_text(encoding="utf-8"))
            for file in sorted((path / ERRORS_DIR).glob("*.json"))
        ]
        composition_file = path / COMPOSITION_FILE
        composition = (
            Composition.model_validate_json(
                composition_file.read_text(encoding="utf-8")
            )
            if composition_file.is_file()
            else Composition()
        )

        compositions = {
            file.stem: Composition.model_validate_json(file.read_text(encoding="utf-8"))
            for file in sorted((path / COMPOSITIONS_DIR).glob("*.json"))
        }

        return Project(
            **manifest.model_dump(),
            components=components,
            dataclasses=dataclasses,
            interfaces=interfaces,
            enums=enums,
            errors=errors,
            composition=composition,
            compositions=compositions,
        )

    def save(self, project: Project, path: Path) -> None:
        ids = (
            [c.id for c in project.components]
            + [d.id for d in project.dataclasses]
            + [i.id for i in project.interfaces]
            + [e.id for e in project.enums]
            + [e.id for e in project.errors]
            + [i.id for i in project.composition.instances]
        )

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate IDs")

        manifest = ProjectManifest.model_validate(
            project.model_dump(
                exclude={
                    "components",
                    "dataclasses",
                    "interfaces",
                    "enums",
                    "errors",
                    "composition",
                    "compositions",
                }
            )
        )

        components_path = path / COMPONENTS_DIR
        components_path.mkdir(parents=True, exist_ok=True)

        _write_atomic(path / MANIFEST_FILE, manifest.model_dump_json(indent=2) + "\n")

        self._save_all(components_path, project.components)
        for directory, items in [
            (path / DATACLASSES_DIR, project.dataclasses),
            (path / INTERFACES_DIR, project.interfaces),
            (path / ENUMS_DIR, project.enums),
            (path / ERRORS_DIR, project.errors),
        ]:
            if items or directory.is_dir():
                directory.mkdir(exist_ok=True)
                self._save_all(directory, items)
        composition_file = path / COMPOSITION_FILE
        if project.composition != Composition():
            _write_atomic(
                composition_file, project.composition.model_dump_json(indent=2) + "\n"
            )
        elif composition_file.is_file():
            composition_file.unlink()  # Empty composition: no file.
        compositions_path = path / COMPOSITIONS_DIR
        if project.compositions or compositions_path.is_dir():
            compositions_path.mkdir(exist_ok=True)
            expected = set()
            for name, composition in project.compositions.items():
                file = compositions_path / f"{name}.json"
                _write_atomic(file, composition.model_dump_json(indent=2) + "\n")
                expected.add(file)
            for file in compositions_path.glob("*.json"):
                if file not in expected:
                    file.unlink()

    @staticmethod
    def _save_all(directory: Path, items: list) -> None:
        """One file per item; files of removed items are deleted."""
        expected_files = set()
        for item in items:
            file = directory / f"{item.id}.json"
            _write_atomic(file, item.model_dump_json(indent=2) + "\n")
            expected_files.add(file)
        for file in directory.glob("*.json"):
            if file not in expected_files:
                file.unlink()
