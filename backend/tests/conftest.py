import pytest

from archie.core.models import Project
from archie.runtime.docker import DockerRunner


def make_project(methods: list[dict], description: str = "Entry point.") -> Project:
    return Project.model_validate(
        {
            "schema_version": 1,
            "name": "Test",
            "root_component": "application",
            "entry_method": "run",
            "components": [
                {
                    "id": "application",
                    "name": "Application",
                    "description": description,
                    "methods": methods,
                }
            ],
        }
    )


HELLO_RUN = {
    "name": "run",
    "returns": "String",
    "description": 'Return the string "Hello World".',
}
GREET_RUN = {
    "name": "run",
    "parameters": [{"name": "name", "type": "String"}],
    "returns": "String",
    "description": "Return a friendly greeting using the supplied name.",
}


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """Tests never read .env or real credentials, so they never make paid
    LLM calls. Opt in explicitly with ARCHIE_LLM_SMOKE_TEST (see test_llm)."""
    import os

    import archie.config

    monkeypatch.setattr(archie.config, "load_env", lambda: None)
    if os.environ.get("ARCHIE_LLM_SMOKE_TEST"):
        return
    for name in list(os.environ):
        if name.startswith(("OPENAI_", "ARCHIE_")) and name != "ARCHIE_LLM_SMOKE_TEST":
            monkeypatch.delenv(name)


_docker_available: bool | None = None


@pytest.fixture
def docker_runner() -> DockerRunner:
    global _docker_available
    runner = DockerRunner(timeout_seconds=20)
    if _docker_available is None:
        _docker_available = runner.available()
    if not _docker_available:
        pytest.skip("Docker is not available")
    return runner


GREETER = {
    "id": "greeter",
    "name": "Greeter",
    "description": "Produce friendly greetings.",
    "methods": [
        {
            "name": "greet",
            "parameters": [{"name": "name", "type": "String"}],
            "returns": "String",
            "description": "Return a friendly greeting using the supplied name.",
        }
    ],
}
DELEGATING_APP = {
    "id": "application",
    "name": "Application",
    "description": "Entry point.",
    "dependencies": [{"name": "greeter", "component_id": "greeter"}],
    "methods": [
        {
            "name": "run",
            "parameters": [{"name": "name", "type": "String"}],
            "returns": "String",
            "description": "Call greeter.greet with the supplied name and return "
            "its result unchanged.",
        }
    ],
}


def make_composed(*components: dict) -> Project:
    return Project.model_validate(
        {
            "schema_version": 1,
            "name": "Composed",
            "root_component": "application",
            "entry_method": "run",
            "components": list(components),
        }
    )
