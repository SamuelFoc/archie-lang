import os
from pathlib import Path

from archie.core.models import Component
from archie.core.models import Project
from archie.core.models import ProjectManifest

MANIFEST_FILE = "archie.json"
COMPONENTS_DIR = "components"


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

        return Project(**manifest.model_dump(), components=components)

    def save(self, project: Project, path: Path) -> None:
        component_ids = [c.id for c in project.components]

        if len(component_ids) != len(set(component_ids)):
            raise ValueError("Duplicate component IDs")

        manifest = ProjectManifest.model_validate(
            project.model_dump(exclude={"components"})
        )

        components_path = path / COMPONENTS_DIR
        components_path.mkdir(parents=True, exist_ok=True)

        _write_atomic(path / MANIFEST_FILE, manifest.model_dump_json(indent=2) + "\n")

        expected_files = set()

        for component in project.components:
            file = components_path / f"{component.id}.json"
            _write_atomic(file, component.model_dump_json(indent=2) + "\n")
            expected_files.add(file)

        for file in components_path.glob("*.json"):
            if file not in expected_files:
                file.unlink()
