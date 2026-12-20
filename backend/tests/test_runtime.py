from pathlib import Path

import pytest
from conftest import GREET_RUN
from conftest import HELLO_RUN
from conftest import make_project

from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.generation import key_of
from archie.compiler.provider import Implementation
from archie.compiler.python_target import assemble
from archie.compiler.python_target import compile_project
from archie.compiler.python_target import plan_requests
from archie.runtime.docker import DockerRunner
from archie.runtime.docker import parse_output


def test_command_is_isolated(tmp_path: Path):
    command = DockerRunner().command(tmp_path, "archie-run-x")
    text = " ".join(command)

    for flag in [
        "--network none",
        "--user 65534:65534",
        "--read-only",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--pids-limit 64",
        "--memory 128m",
        f"source={tmp_path},target=/app,readonly",
    ]:
        assert flag in text
    assert "--env-file" not in text


def test_parse_success_with_program_output():
    out = 'printed\n\n__ARCHIE_RESULT__{"ok": true, "value": "Hello World"}\n'
    result = parse_output(out, "", 0, 5)
    assert (result.status, result.value, result.stdout) == (
        "success",
        "Hello World",
        "printed\n",
    )


def test_parse_program_error():
    out = '\n__ARCHIE_RESULT__{"ok": false, "error": "ValueError: boom"}\n'
    result = parse_output(out, "Traceback...", 0, 5)
    assert (result.status, result.error, result.stderr) == (
        "error",
        "ValueError: boom",
        "Traceback...",
    )


def test_parse_crash_without_envelope():
    result = parse_output("partial", "", 137, 5)
    assert result.status == "error"
    assert "out of memory" in result.error


class FixedProvider:
    """Provider returning a fixed body; used to test runtime restrictions."""

    name = "fixed"
    label = "Fixed"
    model = None

    def __init__(self, body: str, imports: list[str] | None = None) -> None:
        self.body, self.imports = body, imports or []

    def implement(self, request):
        return Implementation(body=self.body, imports=self.imports)


def write_build(tmp_path: Path, project, provider, checked: bool = True) -> Path:
    """Compile into tmp_path. With checked=False, provider output skips the
    static checks, to test that the sandbox itself enforces restrictions."""
    if checked:
        result = compile_project(project, provider)
        assert result.files, result.diagnostics
        files = result.files
    else:
        files = assemble(
            project, {key_of(r): provider.implement(r) for r in plan_requests(project)}
        )
    for name, content in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(content, encoding="utf-8")
    return tmp_path


def test_docker_hello_world(tmp_path, docker_runner):
    src = write_build(tmp_path, make_project([HELLO_RUN]), DemoImplementationProvider())
    result = docker_runner.run(src, {})
    assert result.status == "success", result
    assert result.value == "Hello World"


def test_docker_greeting(tmp_path, docker_runner):
    src = write_build(tmp_path, make_project([GREET_RUN]), DemoImplementationProvider())
    assert docker_runner.run(src, {"name": "Archie"}).value == "Hello, Archie!"


@pytest.mark.parametrize(
    ("body", "imports"),
    [
        # No network.
        ("socket.create_connection(('1.1.1.1', 53), timeout=2)", ["socket"]),
        # Read-only source and root filesystem.
        ("open('/app/x.txt', 'w')", []),
        ("open('/x.txt', 'w')", []),
    ],
)
def test_docker_blocks(tmp_path, docker_runner, body, imports):
    project = make_project([HELLO_RUN])
    src = write_build(
        tmp_path, project, FixedProvider(body + "\nreturn 'x'", imports), checked=False
    )
    result = docker_runner.run(src, {})
    assert result.status == "error", result
    assert "OSError" in result.error


def test_docker_non_root_without_host_env(tmp_path, docker_runner, monkeypatch):
    monkeypatch.setenv("ARCHIE_SECRET_KEY", "leak")
    body = "return f'{os.getuid()} {sorted(os.environ)}'"
    src = write_build(
        tmp_path, make_project([HELLO_RUN]), FixedProvider(body, ["os"]), checked=False
    )
    result = docker_runner.run(src, {})
    assert result.status == "success", result
    uid, env = result.value.split(" ", 1)
    assert uid == "65534"
    assert "ARCHIE_SECRET_KEY" not in env


def test_docker_return_type_enforced(tmp_path, docker_runner):
    src = write_build(
        tmp_path, make_project([HELLO_RUN]), FixedProvider("return 42"), checked=False
    )
    result = docker_runner.run(src, {})
    assert result.status == "error"
    assert "must return String" in result.error


def test_docker_timeout(tmp_path, docker_runner):
    docker_runner.timeout_seconds = 3
    src = write_build(
        tmp_path,
        make_project([HELLO_RUN]),
        FixedProvider("while True:\n    pass"),
        checked=False,
    )
    assert docker_runner.run(src, {}).status == "timeout"


# --- Layer 11: resource limits ---------------------------------------------


def _unchecked(tmp_path, body, imports=()):
    project = make_project([HELLO_RUN])
    provider = FixedProvider(body + "\nreturn 'x'", list(imports))
    return write_build(tmp_path, project, provider, checked=False)


def test_docker_memory_limit(tmp_path, docker_runner):
    src = _unchecked(tmp_path, "data = bytearray(512 * 1024 * 1024)\ndata[-1] = 1")
    result = docker_runner.run(src, {})
    assert result.status == "error", result
    assert "MemoryError" in (result.error or "") or "out of memory" in result.error


def test_docker_process_limit(tmp_path, docker_runner):
    body = (
        "children = []\n"
        "for _ in range(200):\n"
        "    children.append(subprocess.Popen(['sleep', '5']))"
    )
    result = docker_runner.run(_unchecked(tmp_path, body, ["subprocess"]), {})
    assert result.status == "error", result
    assert "Resource temporarily unavailable" in result.error or "Errno" in result.error


def test_docker_output_is_capped(tmp_path, docker_runner):
    src = _unchecked(tmp_path, "print('x' * (2 * 1024 * 1024))")
    result = docker_runner.run(src, {})
    assert result.status == "success", result
    assert len(result.stdout) < 70 * 1024
    assert result.stdout.endswith("output truncated")
