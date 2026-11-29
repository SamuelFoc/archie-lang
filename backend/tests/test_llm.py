"""LLM provider tests. Normal tests use a scripted completion function and
make no network calls. A real smoke test runs only when explicitly enabled:

    ARCHIE_LLM_SMOKE_TEST=1 OPENAI_API_KEY=... ARCHIE_OPENAI_MODEL=... \
        uv run pytest tests/test_llm.py
"""

import os

import pytest
from conftest import DELEGATING_APP
from conftest import GREETER
from conftest import make_composed

from archie.compiler.provider import ProviderError
from archie.compiler.provider import UnsupportedBehaviorError
from archie.compiler.python_target import compile_project
from archie.compiler.python_target import plan_requests
from archie.llm.openai_provider import GeneratedMethod
from archie.llm.openai_provider import OpenAIImplementationProvider
from archie.llm.prompt import build_input

WORD_COUNTER = {
    "id": "word-counter",
    "name": "WordCounter",
    "description": "Count words in text.",
    "methods": [
        {
            "name": "count",
            "parameters": [{"name": "text", "type": "String"}],
            "returns": "Integer",
            "description": "Count non-empty whitespace-separated words in the "
            "supplied text.",
        }
    ],
}
WORD_APP = {
    "id": "application",
    "name": "Application",
    "description": "Entry point.",
    "dependencies": [{"name": "wordCounter", "component_id": "word-counter"}],
    "methods": [
        {
            "name": "run",
            "parameters": [{"name": "text", "type": "String"}],
            "returns": "Integer",
            "description": "Use wordCounter to count words in the supplied text "
            "and return the result.",
        }
    ],
}


class Script:
    """Scripted completion: returns queued responses, records prompts."""

    def __init__(self, *responses: GeneratedMethod | Exception) -> None:
        self.responses = list(responses)
        self.prompts: list[str] = []
        self.efforts: list[str | None] = []

    def __call__(
        self, instructions: str, input: str, effort: str | None = None
    ) -> GeneratedMethod:
        self.prompts.append(input)
        self.efforts.append(effort)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def ok(body: str, imports: list[str] | None = None) -> GeneratedMethod:
    return GeneratedMethod(body=body, imports=imports or [], problem=None)


def test_prompt_contains_only_relevant_context():
    project = make_composed(WORD_APP, WORD_COUNTER, {**GREETER, "id": "unrelated"})
    app_request = next(
        r for r in plan_requests(project) if r.component.id == "application"
    )

    prompt = build_input(app_request)

    assert "Component: Application" in prompt
    assert "run(text: String) -> Integer" in prompt
    assert "Use wordCounter to count words" in prompt
    assert "self.wordCounter: WordCounter" in prompt
    assert "count(text: String) -> Integer" in prompt
    assert "Allowed imports: bisect" in prompt
    assert "Greeter" not in prompt  # Unreachable, unrelated component.
    assert "def " in prompt and "class " not in prompt.split("Python signature")[1]


def test_compiles_with_scripted_llm():
    script = Script(
        ok("return len(text.split())"),
        ok("return self.wordCounter.count(text=text)"),
    )
    provider = OpenAIImplementationProvider(model="test-model", complete=script)

    result = compile_project(make_composed(WORD_APP, WORD_COUNTER), provider)

    assert result.diagnostics == []
    assert result.attempts == 2
    assert "return len(text.split())" in result.files["components/word_counter.py"]
    assert "self.wordCounter = wordCounter" in result.files["components/application.py"]


def test_repair_sends_problems_back():
    script = Script(
        ok("import re\nreturn len(re.findall(r'\\S+', text))"),
        ok("return len(re.findall(r'\\S+', text))", ["re"]),
    )
    provider = OpenAIImplementationProvider(model="m", complete=script)
    events: list[tuple[str, dict]] = []
    project = make_composed(
        {
            **WORD_COUNTER,
            "id": "application",
            "name": "Application",
            "methods": [{**WORD_COUNTER["methods"][0], "name": "run"}],
        }
    )

    result = compile_project(project, provider, emit=lambda e, d: events.append((e, d)))

    assert result.diagnostics == []
    assert result.attempts == 2
    assert "Do not write import statements" in script.prompts[1]
    assert "Previous body:\nimport re" in script.prompts[1]
    assert [e for e, _ in events] == [
        "generation_started",
        "method_started",
        "method_repair",
        "method_completed",
        "generation_finished",
    ]


def test_repair_attempts_are_limited():
    script = Script(*(ok("return eval('1')") for _ in range(2)))
    provider = OpenAIImplementationProvider(model="m", complete=script)
    project = make_composed(
        {
            **WORD_COUNTER,
            "id": "application",
            "name": "Application",
            "methods": [{**WORD_COUNTER["methods"][0], "name": "run"}],
        }
    )

    result = compile_project(project, provider, max_attempts=2)

    assert result.files == {}
    assert result.attempts == 2
    assert result.diagnostics[0].code == "generation_failed"
    assert "eval is not allowed" in result.diagnostics[0].message


def test_model_reported_problem_is_unsupported_behavior():
    script = Script(GeneratedMethod(body="", imports=[], problem="Contradictory."))
    provider = OpenAIImplementationProvider(model="m", complete=script)
    request = plan_requests(make_composed(DELEGATING_APP, GREETER))[0]

    with pytest.raises(UnsupportedBehaviorError, match="Contradictory"):
        provider.implement(request)


def test_provider_errors_are_not_retried():
    script = Script(ProviderError("Rate limit or quota exceeded."))
    provider = OpenAIImplementationProvider(model="m", complete=script)
    project = make_composed(
        {
            **WORD_COUNTER,
            "id": "application",
            "name": "Application",
            "methods": [{**WORD_COUNTER["methods"][0], "name": "run"}],
        }
    )

    result = compile_project(project, provider)

    assert result.attempts == 1
    assert result.diagnostics[0].code == "provider_error"


def test_providers_configuration(monkeypatch):
    from archie import config

    available, default = config.providers()
    assert (list(available), default) == (["demo"], "demo")

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ARCHIE_OPENAI_MODEL", "some-model")
    available, default = config.providers()
    assert (list(available), default) == (["demo", "openai"], "openai")
    assert available["openai"].model == "some-model"

    monkeypatch.setenv("ARCHIE_PROVIDER", "demo")
    assert config.providers()[1] == "demo"


def test_reasoning_effort(monkeypatch):
    from archie import config

    script = Script(ok("return 'x'"), ok("return 'x'"))
    provider = OpenAIImplementationProvider(model="m", complete=script)
    request = plan_requests(make_composed({**GREETER, "id": "application"}))[0]

    provider.implement(request)
    provider.with_reasoning_effort("low").implement(request)

    assert script.efforts == [None, "low"]
    assert provider.reasoning_effort is None  # The original is unchanged.
    with pytest.raises(ValueError):
        provider.with_reasoning_effort("extreme")

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ARCHIE_OPENAI_MODEL", "m")
    monkeypatch.setenv("ARCHIE_OPENAI_REASONING_EFFORT", "high")
    assert config.providers()[0]["openai"].reasoning_effort == "high"
    monkeypatch.setenv("ARCHIE_OPENAI_REASONING_EFFORT", "extreme")
    with pytest.raises(RuntimeError, match="invalid"):
        config.providers()


def test_relative_storage_paths_resolve_from_repo_root(monkeypatch):
    from archie import config

    monkeypatch.setenv("ARCHIE_WORKSPACE", "./workspace")
    monkeypatch.setenv("ARCHIE_BUILDS", "/tmp/archie-builds")
    s = config.settings()
    assert s.workspace == config.REPO_ROOT / "workspace"
    assert str(s.builds) == "/tmp/archie-builds"


@pytest.mark.skipif(
    not os.environ.get("ARCHIE_LLM_SMOKE_TEST"),
    reason="Real LLM smoke test; set ARCHIE_LLM_SMOKE_TEST=1 and credentials.",
)
def test_real_openai_word_counter(tmp_path, docker_runner):
    from test_runtime import write_build

    provider = OpenAIImplementationProvider(
        model=os.environ["ARCHIE_OPENAI_MODEL"],
        api_key=os.environ["OPENAI_API_KEY"],
        reasoning_effort=os.environ.get("ARCHIE_OPENAI_REASONING_EFFORT") or None,
    )
    src = write_build(tmp_path, make_composed(WORD_APP, WORD_COUNTER), provider)
    assert docker_runner.run(src, {"text": "Hello from Archie"}).value == 3
