from archie.core.graph import DependencyGraph
from archie.core.models import Project


def project(deps: dict[str, list[str]], root: str = "app") -> Project:
    """deps maps component id -> dependency ids (alias = dependency id)."""
    return Project.model_validate(
        {
            "schema_version": 1,
            "name": "G",
            "root_component": root,
            "entry_method": "run",
            "components": [
                {
                    "id": cid,
                    "name": cid.capitalize(),
                    "dependencies": [
                        {"name": d.replace("-", "_"), "component_id": d} for d in ds
                    ],
                }
                for cid, ds in deps.items()
            ],
        }
    )


def test_direct_reverse_transitive():
    g = DependencyGraph(project({"app": ["a", "b"], "a": ["c"], "b": ["c"], "c": []}))

    assert [e.dependency for e in g.direct("app")] == ["a", "b"]
    assert sorted(e.consumer for e in g.reverse("c")) == ["a", "b"]
    assert g.transitive("app") == {"a", "b", "c"}
    assert g.transitive("c") == set()


def test_construction_order_is_dependency_first_and_deterministic():
    g = DependencyGraph(project({"app": ["a", "b"], "a": ["c"], "b": ["c"], "c": []}))

    order = g.construction_order()

    assert order == ["c", "a", "b", "app"]
    assert order.count("c") == 1  # Shared dependency constructed once.


def test_unreachable_components_are_excluded():
    g = DependencyGraph(project({"app": ["a"], "a": [], "draft": ["a"]}))

    assert g.reachable_from_root() == {"app", "a"}
    assert g.construction_order() == ["a", "app"]
    assert [e.consumer for e in g.reverse("a")] == ["app", "draft"]


def test_missing_references():
    g = DependencyGraph(project({"app": ["ghost"]}))

    assert [(e.consumer, e.dependency) for e in g.missing] == [("app", "ghost")]
    assert g.direct("app") == []
    assert g.construction_order() == ["app"]


def test_cycles():
    g = DependencyGraph(project({"app": ["a"], "a": ["b"], "b": ["a"], "c": ["c"]}))

    assert g.cycles() == [["a", "b", "a"], ["c", "c"]]


def test_aliases_to_the_same_component():
    p = project({"app": [], "a": []})
    p.components[0].dependencies = [
        {"name": "first", "component_id": "a"},
        {"name": "second", "component_id": "a"},
    ]
    g = DependencyGraph(p)

    assert [e.alias for e in g.direct("app")] == ["first", "second"]
    assert g.construction_order() == ["a", "app"]
    assert g.cycles() == []
