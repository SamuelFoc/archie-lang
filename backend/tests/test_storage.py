from pathlib import Path

import pytest

from archie.core.models import Method
from archie.core.models import Project
from archie.core.storage import ProjectStorage

EXAMPLE_PATH = Path(__file__).resolve().parents[2] / "examples" / "v0.0.3-greeter"


def test_load_project():
    storage = ProjectStorage()

    project = storage.load(EXAMPLE_PATH)

    assert project.name == "Greeter"
    assert project.root_component == "application"
    assert project.entry_method == "run"
    assert len(project.components) == 2


def test_load_components():
    storage = ProjectStorage()

    project = storage.load(EXAMPLE_PATH)

    components = {component.id: component for component in project.components}

    application = components["application"]
    greeter = components["greeter"]

    assert application.dependencies[0].component_id == greeter.id
    assert application.methods[0].name == "run"
    assert greeter.methods[0].name == "greet"


def test_project_roundtrip(tmp_path: Path):
    storage = ProjectStorage()

    original = storage.load(EXAMPLE_PATH)

    storage.save(original, tmp_path)

    restored = storage.load(tmp_path)

    assert restored == original


def test_remove_component(tmp_path: Path):
    storage = ProjectStorage()
    project = storage.load(EXAMPLE_PATH)

    storage.save(project, tmp_path)

    project.components = [
        component for component in project.components if component.id != "greeter"
    ]

    storage.save(project, tmp_path)

    assert not (tmp_path / "components" / "greeter.json").exists()


def test_missing_project(tmp_path: Path):
    storage = ProjectStorage()

    with pytest.raises(FileNotFoundError):
        storage.load(tmp_path)


def test_incomplete_program_roundtrip(tmp_path: Path):
    """Drafts (blank descriptions, missing entry method) can be saved."""
    project = Project.model_validate(
        {
            "schema_version": 1,
            "name": "Draft",
            "root_component": "application",
            "entry_method": "run",
            "components": [
                {
                    "id": "application",
                    "name": "Application",
                    "methods": [{"name": "helper", "returns": "Void"}],
                }
            ],
        }
    )
    storage = ProjectStorage()

    storage.save(project, tmp_path)

    restored = storage.load(tmp_path)
    assert restored == project
    assert restored.components[0].description == ""
    assert restored.components[0].methods[0] == Method(name="helper", returns="Void")


def test_saved_files_are_predictable(tmp_path: Path):
    storage = ProjectStorage()
    project = storage.load(EXAMPLE_PATH)

    storage.save(project, tmp_path)
    first = (tmp_path / "components" / "application.json").read_bytes()
    storage.save(storage.load(tmp_path), tmp_path)

    assert (tmp_path / "components" / "application.json").read_bytes() == first
    assert not list(tmp_path.rglob("*.tmp"))


def test_folders_round_trip_and_do_not_affect_files(tmp_path: Path):
    storage = ProjectStorage()
    project = storage.load(EXAMPLE_PATH)
    project.folders = ["greetings", "greetings/formal", "empty"]
    project.components[1].folder = "greetings"

    storage.save(project, tmp_path)

    assert storage.load(tmp_path) == project
    # Files stay where they are: folders are editor organization only.
    assert sorted(p.name for p in (tmp_path / "components").iterdir()) == [
        "application.json",
        "greeter.json",
    ]


@pytest.mark.parametrize("folder", ["/x", "x/", "a//b", "../up", "a\\b"])
def test_invalid_folders(folder):
    from archie.core.models import Component

    with pytest.raises(ValueError):
        Component(id="c", name="C", folder=folder)
