"""Workspace: a directory containing one subdirectory per project.

The project ID is the name of its directory. All filesystem access is
restricted to the configured workspace root.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from archie.core.models import Component
from archie.core.models import Project
from archie.core.storage import MANIFEST_FILE
from archie.core.storage import ProjectStorage

# Lowercase letters and digits, separated by single hyphens or dots (so
# example folders like `v0.0.5-money` work). `.`/`..` can never match.
PROJECT_ID_PATTERN = re.compile(r"^[a-z0-9]+([.-][a-z0-9]+)*$")
MAX_PROJECT_ID_LENGTH = 64


class ProjectNotFoundError(LookupError):
    pass


class InvalidProjectIdError(ValueError):
    pass


@dataclass(frozen=True)
class ProjectSummary:
    id: str
    name: str


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:MAX_PROJECT_ID_LENGTH].strip("-") or "project"


def new_project(name: str) -> Project:
    """A new project contains a root Application component with no methods."""
    return Project(
        schema_version=1,
        name=name,
        root_component="application",
        entry_method="run",
        components=[Component(id="application", name="Application")],
    )


class Workspace:
    def __init__(self, root: Path, storage: ProjectStorage | None = None) -> None:
        self.root = root.resolve()
        self.storage = storage or ProjectStorage()

    def _path(self, project_id: str) -> Path:
        if len(project_id) > MAX_PROJECT_ID_LENGTH or not PROJECT_ID_PATTERN.fullmatch(
            project_id
        ):
            raise InvalidProjectIdError(project_id)
        path = (self.root / project_id).resolve()
        if path.parent != self.root:
            raise InvalidProjectIdError(project_id)
        return path

    def _existing_path(self, project_id: str) -> Path:
        path = self._path(project_id)
        if not (path / MANIFEST_FILE).is_file():
            raise ProjectNotFoundError(project_id)
        return path

    def list(self) -> list[ProjectSummary]:
        if not self.root.is_dir():
            return []
        summaries = []
        for path in sorted(self.root.iterdir()):
            if not PROJECT_ID_PATTERN.fullmatch(path.name):
                continue
            if not (path / MANIFEST_FILE).is_file():
                continue
            try:
                project = self.storage.load(path)
            except (OSError, ValueError):
                continue  # Skip unreadable or invalid projects.
            summaries.append(ProjectSummary(id=path.name, name=project.name))
        return summaries

    def create(self, name: str) -> tuple[str, Project]:
        project = new_project(name)
        self.root.mkdir(parents=True, exist_ok=True)
        base = slugify(name)
        project_id, n = base, 2
        while True:
            path = self._path(project_id)
            try:
                path.mkdir()
                break
            except FileExistsError:
                project_id = f"{base}-{n}"
                n += 1
        self.storage.save(project, path)
        return project_id, project

    def get(self, project_id: str) -> Project:
        return self.storage.load(self._existing_path(project_id))

    def save(self, project_id: str, project: Project) -> Project:
        self.storage.save(project, self._existing_path(project_id))
        return project
