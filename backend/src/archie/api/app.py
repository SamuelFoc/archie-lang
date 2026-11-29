"""HTTP API for the Archie IDE."""

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi import HTTPException
from pydantic import BaseModel
from pydantic import Field

from archie.compiler.builds import Build
from archie.compiler.builds import BuildNotFoundError
from archie.compiler.builds import BuildStore
from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.provider import ImplementationProvider
from archie.core.diagnostics import Diagnostic
from archie.core.diagnostics import has_errors
from archie.core.graph import DependencyGraph
from archie.core.models import Project
from archie.core.workspace import InvalidProjectIdError
from archie.core.workspace import ProjectNotFoundError
from archie.core.workspace import Workspace
from archie.runtime.docker import DockerRunner
from archie.runtime.docker import RunResult
from archie.services import builds as build_service

DEFAULT_WORKSPACE = Path(__file__).resolve().parents[4] / "workspace"


class ProjectSummaryOut(BaseModel):
    id: str
    name: str


class ProjectOut(BaseModel):
    id: str
    project: Project


class CreateProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200, pattern=r"\S")


class ValidationOut(BaseModel):
    valid: bool
    diagnostics: list[Diagnostic]


class BuildOut(BaseModel):
    success: bool
    diagnostics: list[Diagnostic]
    build: Build | None


class RunIn(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class ProviderOut(BaseModel):
    name: str


class GraphDependencyOut(BaseModel):
    alias: str
    component_id: str
    missing: bool


class GraphDependentOut(BaseModel):
    component_id: str
    alias: str


class GraphComponentOut(BaseModel):
    id: str
    name: str
    reachable: bool
    dependencies: list[GraphDependencyOut]
    dependents: list[GraphDependentOut]


class GraphOut(BaseModel):
    root_component: str
    components: list[GraphComponentOut]
    cycles: list[list[str]]
    construction_order: list[str] | None
    diagnostics: list[Diagnostic]


def create_app(
    workspace_root: Path | None = None,
    builds_root: Path | None = None,
    provider: ImplementationProvider | None = None,
    runner: DockerRunner | None = None,
) -> FastAPI:
    if workspace_root is None:
        workspace_root = Path(os.environ.get("ARCHIE_WORKSPACE", DEFAULT_WORKSPACE))
    if builds_root is None:
        # Dot-prefixed, so it can never collide with a project ID.
        builds_root = Path(os.environ.get("ARCHIE_BUILDS", workspace_root / ".builds"))
    workspace = Workspace(workspace_root)
    store = BuildStore(builds_root)
    provider = provider or DemoImplementationProvider()
    if runner is None:
        runner = DockerRunner(
            image=os.environ.get("ARCHIE_RUNTIME_IMAGE", "python:3.13-slim"),
            timeout_seconds=float(os.environ.get("ARCHIE_RUN_TIMEOUT", "10")),
        )

    app = FastAPI(title="Archie", version="0.0.3")

    def load(project_id: str) -> Project:
        try:
            return workspace.get(project_id)
        except (InvalidProjectIdError, ProjectNotFoundError):
            raise HTTPException(404, f"Project not found: {project_id}") from None

    def load_build(build_id: str) -> Build:
        try:
            return store.get(build_id)
        except BuildNotFoundError:
            raise HTTPException(404, f"Build not found: {build_id}") from None

    @app.get("/provider")
    def get_provider() -> ProviderOut:
        return ProviderOut(name=provider.name)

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

    @app.get("/projects/{project_id}/graph")
    def get_graph(project_id: str) -> GraphOut:
        project = load(project_id)
        graph = DependencyGraph(project)
        reachable = graph.reachable_from_root()
        cycles = graph.cycles()
        known = set(graph.ids)
        components = [
            GraphComponentOut(
                id=c.id,
                name=c.name,
                reachable=c.id in reachable,
                dependencies=[
                    GraphDependencyOut(
                        alias=d.name,
                        component_id=d.component_id,
                        missing=d.component_id not in known,
                    )
                    for d in c.dependencies
                ],
                dependents=[
                    GraphDependentOut(component_id=e.consumer, alias=e.alias)
                    for e in graph.reverse(c.id)
                ],
            )
            for c in project.components
        ]
        return GraphOut(
            root_component=project.root_component,
            components=components,
            cycles=cycles,
            construction_order=None if cycles else graph.construction_order(),
            diagnostics=build_service.validate(project),
        )

    @app.post("/projects/{project_id}/validate")
    def validate_project(project_id: str) -> ValidationOut:
        diagnostics = build_service.validate(load(project_id))
        return ValidationOut(valid=not has_errors(diagnostics), diagnostics=diagnostics)

    @app.post("/projects/{project_id}/build")
    def build_project(project_id: str) -> BuildOut:
        outcome = build_service.build(project_id, load(project_id), provider, store)
        return BuildOut(
            success=outcome.build is not None,
            diagnostics=outcome.diagnostics,
            build=outcome.build,
        )

    @app.get("/builds/{build_id}")
    def get_build(build_id: str) -> Build:
        return load_build(build_id)

    @app.post("/builds/{build_id}/run")
    def run_build(build_id: str, body: RunIn) -> RunResult:
        build = load_build(build_id)
        try:
            return build_service.run(build, store, runner, body.arguments)
        except build_service.InvalidArgumentsError as exc:
            raise HTTPException(422, exc.problems) from None

    return app
