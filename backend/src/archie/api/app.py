"""HTTP API for the Archie IDE."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from typing import Literal

from fastapi import FastAPI
from fastapi import Header
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from archie import config
from archie.compiler.builds import Build
from archie.compiler.builds import BuildCorruptedError
from archie.compiler.builds import BuildManifest
from archie.compiler.builds import BuildNotFoundError
from archie.compiler.builds import BuildStore
from archie.compiler.cache import ImplementationCache
from archie.compiler.provider import ImplementationProvider
from archie.core.diagnostics import Diagnostic
from archie.core.diagnostics import has_errors
from archie.core.graph import DependencyGraph
from archie.core.models import ArchieType
from archie.core.models import Project
from archie.core.storage import source_hash
from archie.core.workspace import InvalidProjectIdError
from archie.core.workspace import ProjectNotFoundError
from archie.core.workspace import Workspace
from archie.runtime.docker import DockerRunner
from archie.runtime.docker import RunResult
from archie.services import builds as build_service
from archie.services import testing
from archie.services.jobs import BuildInProgressError
from archie.services.jobs import Job
from archie.services.jobs import JobManager
from archie.services.testing import TestReport

# Kept for backward compatibility with earlier imports.
DEFAULT_WORKSPACE = config.REPO_ROOT / "workspace"


class ApiModel(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class ProjectSummaryOut(ApiModel):
    id: str
    name: str


class ProjectOut(ApiModel):
    id: str
    project: Project
    # Hash of the saved source; a build is out of date when it differs.
    source_hash: str = ""


class CreateProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200, pattern=r"\S")


class ValidationOut(ApiModel):
    valid: bool
    diagnostics: list[Diagnostic]


class BuildIn(BaseModel):
    provider: str | None = None
    # Ignore cached implementations and regenerate every method.
    regenerate: bool = False
    # Only for providers that support it; None = the configured default.
    reasoning_effort: str | None = None
    # Which composition assembles the program ("default", "testing", ...).
    composition: str = "default"


class BuildOut(ApiModel):
    success: bool
    diagnostics: list[Diagnostic]
    build: Build | None


class JobEventOut(ApiModel):
    id: int
    type: str
    data: dict[str, Any]


class JobOut(ApiModel):
    id: str
    project_id: str
    provider: str
    status: Literal["running", "succeeded", "failed"]
    events: list[JobEventOut]
    result: BuildOut | None


class TestIn(BaseModel):
    """Which tests to run: all, one component's, or one method's."""

    component_id: str | None = None
    method: str | None = None


class RunIn(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class LanguageOut(ApiModel):
    """Language facts the IDE needs without duplicating language rules."""

    primitive_types: list[ArchieType]
    # Allowed as return type only.
    return_only_types: list[ArchieType]
    list_type: str


class ProviderOut(ApiModel):
    name: str
    label: str
    model: str | None
    # Supported values (empty if not configurable) and the configured
    # default (None = the model's own default).
    reasoning_efforts: list[str] = Field(default_factory=list)
    reasoning_effort: str | None = None


class ProvidersOut(ApiModel):
    default: str
    providers: list[ProviderOut]


class GraphDependencyOut(ApiModel):
    alias: str
    component_id: str
    missing: bool


class GraphDependentOut(ApiModel):
    component_id: str
    alias: str


class GraphComponentOut(ApiModel):
    id: str
    name: str
    reachable: bool
    dependencies: list[GraphDependencyOut]
    dependents: list[GraphDependentOut]


class GraphOut(ApiModel):
    root_component: str
    components: list[GraphComponentOut]
    cycles: list[list[str]]
    construction_order: list[str] | None
    diagnostics: list[Diagnostic]


def create_app(
    workspace_root: Path | None = None,
    builds_root: Path | None = None,
    providers: dict[str, ImplementationProvider] | None = None,
    default_provider: str | None = None,
    runner: DockerRunner | None = None,
) -> FastAPI:
    config.load_env()
    settings = config.settings(workspace_root, builds_root)
    if providers is None:
        providers, default_provider = config.providers()
    default_provider = default_provider or next(iter(providers))
    workspace = Workspace(settings.workspace)
    store = BuildStore(settings.builds)
    cache = ImplementationCache(settings.cache / "implementations")
    jobs = JobManager()
    if runner is None:
        runner = DockerRunner(
            image=settings.runtime_image, timeout_seconds=settings.run_timeout
        )

    app = FastAPI(title="Archie", version="0.1.0")

    @app.exception_handler(BuildInProgressError)
    def build_in_progress(request, exc: BuildInProgressError) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc), "job_id": exc.job_id},
        )

    @app.exception_handler(BuildCorruptedError)
    def build_corrupted(request, exc: BuildCorruptedError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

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

    def select_provider(body: BuildIn | None) -> ImplementationProvider:
        name = (body.provider if body else None) or default_provider
        if name not in providers:
            raise HTTPException(
                422,
                f"Provider {name!r} is not configured. Available: "
                f"{', '.join(providers)}.",
            )
        provider = providers[name]
        effort = body.reasoning_effort if body else None
        if effort is not None:
            supported = getattr(provider, "reasoning_efforts", ())
            if effort not in supported:
                raise HTTPException(
                    422,
                    f"Provider {provider.label} does not support reasoning effort "
                    f"{effort!r}.",
                )
            provider = provider.with_reasoning_effort(effort)
        return provider

    def run_build(
        project_id: str,
        project: Project,
        provider,
        emit,
        regenerate: bool = False,
        composition: str = "default",
    ) -> BuildOut:
        outcome = build_service.build(
            project_id,
            project,
            provider,
            store,
            max_attempts=settings.max_attempts,
            workers=settings.workers,
            emit=emit,
            cache=cache,
            regenerate=regenerate,
            composition=composition,
        )
        return BuildOut(
            success=outcome.build is not None,
            diagnostics=outcome.diagnostics,
            build=outcome.build,
        )

    def load_job(job_id: str) -> Job:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, f"Build job not found: {job_id}")
        return job

    def job_out(job: Job) -> JobOut:
        return JobOut(
            id=job.id,
            project_id=job.project_id,
            provider=job.provider,
            status=job.status,
            events=[JobEventOut(**e) for e in job.events],
            result=job.result,
        )

    @app.get("/language")
    def get_language() -> LanguageOut:
        return LanguageOut(
            primitive_types=list(ArchieType),
            return_only_types=[ArchieType.VOID],
            list_type="List",
        )

    @app.get("/providers")
    def get_providers() -> ProvidersOut:
        return ProvidersOut(
            default=default_provider,
            providers=[
                ProviderOut(
                    name=p.name,
                    label=p.label,
                    model=p.model,
                    reasoning_efforts=list(getattr(p, "reasoning_efforts", ())),
                    reasoning_effort=getattr(p, "reasoning_effort", None),
                )
                for p in providers.values()
            ],
        )

    @app.get("/projects")
    def list_projects() -> list[ProjectSummaryOut]:
        return [ProjectSummaryOut(id=s.id, name=s.name) for s in workspace.list()]

    @app.post("/projects", status_code=201)
    def create_project(body: CreateProjectIn) -> ProjectOut:
        project_id, project = workspace.create(body.name.strip())
        return ProjectOut(
            id=project_id, project=project, source_hash=source_hash(project)
        )

    @app.get("/projects/{project_id}")
    def get_project(project_id: str) -> ProjectOut:
        project = load(project_id)
        return ProjectOut(
            id=project_id, project=project, source_hash=source_hash(project)
        )

    @app.put("/projects/{project_id}")
    def save_project(project_id: str, project: Project) -> ProjectOut:
        load(project_id)  # 404 if the project does not exist.
        try:
            workspace.save(project_id, project)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return ProjectOut(
            id=project_id, project=project, source_hash=source_hash(project)
        )

    @app.get("/projects/{project_id}/graph")
    def get_graph(project_id: str) -> GraphOut:
        project = load(project_id)
        graph = DependencyGraph(project)
        reachable = graph.reachable_from_root()
        cycles = graph.cycles()
        components = [
            GraphComponentOut(
                id=c.id,
                name=c.name,
                reachable=c.id in reachable,
                # Resolved through instances and bindings: the components that
                # actually fill each dependency.
                dependencies=[
                    GraphDependencyOut(
                        alias=e.alias, component_id=e.dependency, missing=False
                    )
                    for e in graph.direct(c.id)
                ]
                + [
                    GraphDependencyOut(
                        alias=e.alias, component_id=e.dependency, missing=True
                    )
                    for e in graph.missing
                    if e.consumer == c.id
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
    def build_project(project_id: str, body: BuildIn | None = None) -> BuildOut:
        """Synchronous build; the IDE uses build jobs instead."""
        provider = select_provider(body)
        regenerate = bool(body and body.regenerate)
        composition = body.composition if body else "default"
        project = load(project_id)
        with jobs.exclusive(project_id):
            return run_build(
                project_id,
                project,
                provider,
                lambda e, d: None,
                regenerate,
                composition,
            )

    @app.post("/projects/{project_id}/builds", status_code=202)
    def start_build(project_id: str, body: BuildIn | None = None) -> JobOut:
        """Start an asynchronous build of the saved project (snapshot taken now)."""
        provider = select_provider(body)
        project = load(project_id)

        regenerate = bool(body and body.regenerate)
        composition = body.composition if body else "default"

        def work(job: Job):
            result = run_build(
                project_id, project, provider, job.emit, regenerate, composition
            )
            job.emit(
                "build_finished",
                {
                    "success": result.success,
                    "build_id": result.build.manifest.id if result.build else None,
                },
            )
            return ("succeeded" if result.success else "failed"), result

        return job_out(jobs.start(project_id, provider.label, work))

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str) -> JobOut:
        return job_out(load_job(job_id))

    @app.get("/jobs/{job_id}/events")
    def job_events(
        job_id: str, last_event_id: str | None = Header(default=None)
    ) -> StreamingResponse:
        """Server-sent events: one per job event, then `end` with the result."""
        job = load_job(job_id)
        start = int(last_event_id) + 1 if (last_event_id or "").isdigit() else 0

        def stream() -> Iterator[str]:
            index = start
            while True:
                events = job.events_after(index, timeout=15)
                for event in events:
                    data = json.dumps(event["data"])
                    yield f"id: {event['id']}\nevent: {event['type']}\ndata: {data}\n\n"
                index += len(events)
                if job.done and index >= len(job.events):
                    yield "event: end\ndata: " + job_out(job).model_dump_json() + "\n\n"
                    return
                if not events:
                    yield ": keep-alive\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/projects/{project_id}/builds")
    def list_builds(project_id: str) -> list[BuildManifest]:
        """Previous successful builds, newest first; all remain runnable."""
        load(project_id)
        return store.list(project_id)

    @app.post("/builds/{build_id}/test")
    def test_build(build_id: str, body: TestIn | None = None) -> TestReport:
        """Run the saved project's tests against this build."""
        build = load_build(build_id)
        project = load(build.manifest.project_id)
        return testing.run_tests(
            project,
            build,
            store,
            runner,
            component_id=body.component_id if body else None,
            method=body.method if body else None,
        )

    @app.get("/builds/{build_id}")
    def get_build(build_id: str) -> Build:
        return load_build(build_id)

    @app.get("/builds/{build_id}/source")
    def get_build_source(build_id: str) -> Project:
        """The project source this build was compiled from (immutable)."""
        load_build(build_id)
        source = store.source(build_id)
        if source is None:
            raise HTTPException(404, "This build has no stored source.")
        return Project.model_validate_json(source)

    @app.post("/builds/{build_id}/run")
    def run_build_endpoint(build_id: str, body: RunIn) -> RunResult:
        build = load_build(build_id)
        try:
            return build_service.run(build, store, runner, body.arguments)
        except build_service.InvalidArgumentsError as exc:
            raise HTTPException(422, exc.problems) from None

    return app
