import os
from pathlib import Path

from archie.core.models import Component
from archie.core.models import Dataclass
from archie.core.models import Project
from archie.core.models import ProjectManifest

MANIFEST_FILE = "archie.json"
COMPONENTS_DIR = "components"
DATACLASSES_DIR = "dataclasses"


def _write_atomic(path: Path, text: str) -> None:
    """Write via a temporary file so a crash never leaves a half-written file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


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

        return Project(
            **manifest.model_dump(), components=components, dataclasses=dataclasses
        )

    def save(self, project: Project, path: Path) -> None:
        ids = [c.id for c in project.components] + [d.id for d in project.dataclasses]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate component or dataclass IDs")

        manifest = ProjectManifest.model_validate(
            project.model_dump(exclude={"components", "dataclasses"})
        )

        components_path = path / COMPONENTS_DIR
        components_path.mkdir(parents=True, exist_ok=True)

        _write_atomic(path / MANIFEST_FILE, manifest.model_dump_json(indent=2) + "\n")

        self._save_all(components_path, project.components)
        dataclasses_path = path / DATACLASSES_DIR
        if project.dataclasses or dataclasses_path.is_dir():
            dataclasses_path.mkdir(exist_ok=True)
            self._save_all(dataclasses_path, project.dataclasses)

    @staticmethod
    def _save_all(directory: Path, items: list[Component] | list[Dataclass]) -> None:
        """One file per item; files of removed items are deleted."""
        expected_files = set()
        for item in items:
            file = directory / f"{item.id}.json"
            _write_atomic(file, item.model_dump_json(indent=2) + "\n")
            expected_files.add(file)
        for file in directory.glob("*.json"):
            if file not in expected_files:
                file.unlink()
