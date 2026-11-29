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
