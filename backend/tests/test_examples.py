"""Every example is valid, and its `expected.json` describes real behavior.

Examples are named after the version that introduced their features. Those
the Demo provider can build are built and run in Docker here; LLM examples
are checked by the opt-in real-provider smoke test.
"""

import json
import os
import re
from pathlib import Path

import pytest
from test_runtime import write_build

from archie.compiler.demo_provider import DemoImplementationProvider
from archie.core.storage import ProjectStorage
from archie.services.builds import validate

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
NAMED = re.compile(r"^v\d+\.\d+\.\d+-[a-z0-9]+(-[a-z0-9]+)*$")
ALL = sorted(p for p in EXAMPLES.iterdir() if (p / "archie.json").is_file())


def expected(example: Path) -> dict:
    return json.loads((example / "expected.json").read_text(encoding="utf-8"))


def test_one_example_per_version():
    names = [p.name for p in ALL]
    assert all(NAMED.fullmatch(n) for n in names), names
    versions = [n.split("-", 1)[0] for n in names]
    assert len(versions) == len(set(versions)), "one example per version"
    assert {"v0.0.1", "v0.0.2", "v0.0.3", "v0.0.4", "v0.0.5"} <= set(versions)


@pytest.mark.parametrize("example", ALL, ids=lambda p: p.name)
def test_example_is_valid(example: Path):
    project = ProjectStorage().load(example)
    assert validate(project) == []
    spec = expected(example)
    assert spec["provider"] in {"demo", "llm"}
    assert spec["runs"]


DEMO = [p for p in ALL if expected(p)["provider"] == "demo"]


@pytest.mark.parametrize("example", DEMO, ids=lambda p: p.name)
def test_demo_example_runs(example: Path, tmp_path: Path, docker_runner):
    src = write_build(
        tmp_path, ProjectStorage().load(example), DemoImplementationProvider()
    )
    for run in expected(example)["runs"]:
        result = docker_runner.run(src, run["arguments"])
        assert result.status == "success", result
        assert result.value == run["result"]


LLM = [p for p in ALL if expected(p)["provider"] == "llm"]


@pytest.mark.skipif(
    not os.environ.get("ARCHIE_LLM_SMOKE_TEST"),
    reason="Real LLM examples; set ARCHIE_LLM_SMOKE_TEST=1 and credentials.",
)
@pytest.mark.parametrize("example", LLM, ids=lambda p: p.name)
def test_llm_example_runs_and_passes_its_tests(
    example: Path, tmp_path: Path, docker_runner
):
    from archie.llm.openai_provider import OpenAIImplementationProvider

    provider = OpenAIImplementationProvider(
        model=os.environ["ARCHIE_OPENAI_MODEL"],
        api_key=os.environ["OPENAI_API_KEY"],
        reasoning_effort=os.environ.get("ARCHIE_OPENAI_REASONING_EFFORT") or None,
    )
    from archie.compiler.builds import BuildStore
    from archie.services.builds import build
    from archie.services.testing import run_tests

    project = ProjectStorage().load(example)
    src = write_build(tmp_path, project, provider)
    for run in expected(example)["runs"]:
        assert docker_runner.run(src, run["arguments"]).value == run["result"]
    for run in expected(example).get("failures", []):
        assert docker_runner.run(src, run["arguments"]).failure == run["failure"]

    # Declared tests pass too (with the testing composition, as the IDE does).
    store = BuildStore(tmp_path / "builds")
    composition = "testing" if "testing" in project.compositions else "default"
    built = build("p", project, provider, store, composition=composition).build
    assert built is not None
    report = run_tests(project, built, store, docker_runner)
    problems = [r for r in report.results if r.status in ("failed", "error")]
    assert problems == [], problems
