"""HTTP API for the Archie IDE."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi import HTTPException
from pydantic import BaseModel
from pydantic import Field

from archie.core.models import Project
from archie.core.workspace import InvalidProjectIdError
from archie.core.workspace import ProjectNotFoundError
from archie.core.workspace import Workspace

DEFAULT_WORKSPACE = Path(__file__).resolve().parents[4] / "workspace"


class ProjectSummaryOut(BaseModel):
    id: str
    name: str


class ProjectOut(BaseModel):
    id: str
    project: Project


class CreateProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200, pattern=r"\S")


def create_app(workspace_root: Path | None = None) -> FastAPI:
    if workspace_root is None:
        workspace_root = Path(os.environ.get("ARCHIE_WORKSPACE", DEFAULT_WORKSPACE))
    workspace = Workspace(workspace_root)

    app = FastAPI(title="Archie", version="0.0.1")

    def load(project_id: str) -> Project:
        try:
            return workspace.get(project_id)
        except (InvalidProjectIdError, ProjectNotFoundError):
            raise HTTPException(404, f"Project not found: {project_id}") from None

    @app.get("/projects")
    def list_projects() -> list[ProjectSummaryOut]:
        return [ProjectSummaryOut(id=s.id, name=s.name) for s in workspace.list()]

    @app.post("/projects", status_code=201)
    def create_project(body: CreateProjectIn) -> ProjectOut:
        project_id, project = workspace.create(body.name.strip())
        return ProjectOut(id=project_id, project=project)

    @app.get("/projects/{project_id}")
    def get_project(project_id: str) -> ProjectOut:
        return ProjectOut(id=project_id, project=load(project_id))

    @app.put("/projects/{project_id}")
    def save_project(project_id: str, project: Project) -> ProjectOut:
        load(project_id)  # 404 if the project does not exist.
        try:
            workspace.save(project_id, project)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return ProjectOut(id=project_id, project=project)

    return app
