from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archie.api.app import create_app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(tmp_path))


def hello_world_run(project: dict) -> dict:
    project["components"][0]["methods"] = [
        {
            "name": "run",
            "parameters": [],
            "returns": "String",
            "description": 'Return the string "Hello World".',
            "visibility": "public",
            "uses": [],
            "tests": [],
            "fails": [],
        }
    ]
    return project


def test_empty_workspace(client):
    assert client.get("/projects").json() == []


def test_create_project_initializes_application(client, tmp_path):
    response = client.post("/projects", json={"name": "Hello World"})

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "hello-world"
    project = body["project"]
    assert project["root_component"] == "application"
    assert project["components"] == [
        {
            "id": "application",
            "name": "Application",
            "description": "",
            "folder": "",
            "implements": [],
            "dependencies": [],
            "settings": [],
            "state": [],
            "methods": [],
        }
    ]
    assert (tmp_path / "hello-world" / "archie.json").is_file()
    assert (tmp_path / "hello-world" / "components" / "application.json").is_file()
    assert client.get("/projects").json() == [
        {"id": "hello-world", "name": "Hello World"}
    ]


def test_duplicate_names_get_unique_ids(client):
    first = client.post("/projects", json={"name": "Demo"}).json()["id"]
    second = client.post("/projects", json={"name": "Demo"}).json()["id"]

    assert (first, second) == ("demo", "demo-2")


def test_create_requires_name(client):
    assert client.post("/projects", json={"name": "   "}).status_code == 422


def test_save_and_reopen(client):
    created = client.post("/projects", json={"name": "Hello World"}).json()
    project = hello_world_run(created["project"])

    saved = client.put(f"/projects/{created['id']}", json=project)
    assert saved.status_code == 200

    # A fresh app instance simulates a server restart / browser refresh.
    reopened = client.get(f"/projects/{created['id']}").json()
    assert reopened["project"] == project


def test_reopen_after_restart(tmp_path):
    first = TestClient(create_app(tmp_path))
    created = first.post("/projects", json={"name": "Hello World"}).json()
    project = hello_world_run(created["project"])
    first.put(f"/projects/{created['id']}", json=project)

    second = TestClient(create_app(tmp_path))
    assert second.get("/projects/hello-world").json()["project"] == project


def test_save_rejects_invalid_project(client):
    created = client.post("/projects", json={"name": "P"}).json()
    project = created["project"]
    project["components"][0]["methods"] = [
        {"name": "bad name", "returns": "String"},
        {"name": "x", "parameters": [{"name": "a", "type": "Void"}], "returns": "Void"},
    ]

    response = client.put(f"/projects/{created['id']}", json=project)

    assert response.status_code == 422
    # Nothing invalid was written.
    assert (
        client.get(f"/projects/{created['id']}").json()["project"]["components"][0][
            "methods"
        ]
        == []
    )


def test_save_rejects_duplicate_component_ids(client):
    created = client.post("/projects", json={"name": "P"}).json()
    project = created["project"]
    project["components"].append(dict(project["components"][0]))

    assert client.put(f"/projects/{created['id']}", json=project).status_code == 422


def test_unknown_project(client):
    assert client.get("/projects/missing").status_code == 404
    created = client.post("/projects", json={"name": "P"}).json()
    assert client.put("/projects/missing", json=created["project"]).status_code == 404


@pytest.mark.parametrize(
    "project_id", ["..", "..%2F..%2Fetc", "UPPER", "a_b", ".hidden"]
)
def test_unsafe_project_ids_are_rejected(client, project_id):
    assert client.get(f"/projects/{project_id}").status_code == 404


def test_language(client):
    assert client.get("/language").json() == {
        "primitive_types": [
            "String",
            "Integer",
            "Float",
            "Boolean",
            "Void",
            "Decimal",
            "Date",
            "DateTime",
            "Duration",
        ],
        "return_only_types": ["Void"],
        "list_type": "List",
    }


def test_dataclasses_through_the_api(client):
    created = client.post("/projects", json={"name": "Values"}).json()
    project = created["project"]
    assert project["dataclasses"] == []
    project["dataclasses"] = [
        {
            "id": "money",
            "name": "Money",
            "fields": [{"name": "cents", "type": "Integer"}],
        }
    ]

    saved = client.put(f"/projects/{created['id']}", json=project)

    assert saved.status_code == 200
    reopened = client.get(f"/projects/{created['id']}").json()["project"]
    assert reopened["dataclasses"][0]["fields"] == [
        {"name": "cents", "type": "Integer", "description": "", "min": "", "max": ""}
    ]
    project["dataclasses"][0]["fields"][0]["type"] = "Map[String]"
    assert client.put(f"/projects/{created['id']}", json=project).status_code == 422
