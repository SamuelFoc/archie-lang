from conftest import HELLO_RUN
from conftest import make_project

from archie.core.models import Component
from archie.services.builds import validate


def codes(project) -> list[str]:
    return [d.code for d in validate(project)]


def test_valid_hello_world():
    assert validate(make_project([HELLO_RUN])) == []


def test_missing_entry_method():
    assert codes(make_project([])) == ["missing_entry_method"]


def test_missing_root():
    project = make_project([HELLO_RUN])
    project.root_component = "nope"
    assert codes(project) == ["missing_root"]


def test_blank_descriptions():
    project = make_project([{**HELLO_RUN, "description": "  "}], description="")
    assert codes(project) == ["missing_responsibility", "missing_behavior"]


def test_python_keywords_rejected():
    project = make_project(
        [
            HELLO_RUN,
            {
                "name": "lambda",
                "parameters": [{"name": "class", "type": "String"}],
                "returns": "Void",
                "description": "x",
            },
        ]
    )
    assert codes(project) == ["invalid_python_name", "invalid_python_name"]


def test_missing_dependency():
    project = make_project([HELLO_RUN])
    project.components[0].dependencies = [{"name": "g", "component_id": "greeter"}]
    assert codes(project) == ["missing_dependency"]
    assert "unknown component 'greeter'" in validate(project)[0].message


def test_duplicate_component_names():
    project = make_project([HELLO_RUN])
    project.components.append(
        Component(id="other", name="Application", description="Duplicate.")
    )
    assert codes(project) == ["duplicate_component_name"]
