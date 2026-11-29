from pathlib import Path

import pytest

from archie.core.workspace import InvalidProjectIdError
from archie.core.workspace import Workspace
from archie.core.workspace import slugify


@pytest.mark.parametrize(
    ("name", "slug"),
    [("Hello World", "hello-world"), ("  Ärchie!! 2 ", "rchie-2"), ("!!!", "project")],
)
def test_slugify(name, slug):
    assert slugify(name) == slug


@pytest.mark.parametrize("project_id", ["..", "../x", "a/b", "/etc", "", "A", "x" * 65])
def test_path_traversal_rejected(tmp_path: Path, project_id):
    with pytest.raises(InvalidProjectIdError):
        Workspace(tmp_path).get(project_id)


def test_list_skips_non_projects(tmp_path: Path):
    workspace = Workspace(tmp_path / "ws")
    workspace.create("Real")
    (tmp_path / "ws" / "not-a-project").mkdir()
    (tmp_path / "ws" / "broken").mkdir()
    (tmp_path / "ws" / "broken" / "archie.json").write_text("{", encoding="utf-8")

    assert [s.id for s in workspace.list()] == ["real"]


def test_missing_workspace_lists_nothing(tmp_path: Path):
    assert Workspace(tmp_path / "missing").list() == []
