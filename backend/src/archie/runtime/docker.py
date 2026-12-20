"""Isolated execution of generated Python programs in Docker.

Generated code is untrusted. It runs in a throwaway container with no
network, a non-root user, a read-only filesystem (source mounted read-only),
no host environment variables, dropped capabilities and resource limits.
"""

import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict

from archie.compiler.python_target import ENTRY_FILE
from archie.compiler.python_target import RESULT_MARKER

DEFAULT_IMAGE = "python:3.13-slim"
MAX_OUTPUT = 64 * 1024


class RunResult(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    # "failed": the method failed with a declared error (`failure`).
    status: Literal["success", "failed", "error", "timeout", "unavailable"]
    value: Any = None
    error: str | None = None
    failure: Any = None
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    duration_ms: int = 0


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    return text[:MAX_OUTPUT] + "\n… output truncated"


class DockerRunner:
    def __init__(
        self,
        image: str = DEFAULT_IMAGE,
        timeout_seconds: float = 10,
        memory: str = "128m",
        cpus: str = "1",
    ) -> None:
        self.image = image
        self.timeout_seconds = timeout_seconds
        self.memory = memory
        self.cpus = cpus

    def command(
        self, source_dir: Path, name: str, entry: str = ENTRY_FILE
    ) -> list[str]:
        return [
            "docker", "run", "--rm", "-i",
            "--name", name,
            "--network", "none",
            "--user", "65534:65534",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", self.memory,
            "--memory-swap", self.memory,
            "--cpus", self.cpus,
            "--pids-limit", "64",
            "--tmpfs", "/tmp:size=16m",
            "--mount", f"type=bind,source={source_dir},target=/app,readonly",
            "--workdir", "/app",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            self.image,
            "python", "-E", "-s", f"/app/{entry}",
        ]  # fmt: skip

    def _docker_problem(self) -> str | None:
        if shutil.which("docker") is None:
            return "Docker is not installed."
        try:
            info = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=15,
            )
        except subprocess.TimeoutExpired:
            return "Docker did not respond."
        if info.returncode != 0:
            return "Docker is not running. Start Docker Desktop and try again."
        inspect = subprocess.run(
            ["docker", "image", "inspect", self.image], capture_output=True
        )
        if inspect.returncode != 0:
            pull = subprocess.run(
                ["docker", "pull", self.image],
                capture_output=True,
                text=True,
                timeout=600,
            )
            if pull.returncode != 0:
                return f"Could not pull runtime image {self.image}: {pull.stderr}"
        return None

    def available(self) -> bool:
        return self._docker_problem() is None

    def run(
        self, source_dir: Path, arguments: Any, entry: str = ENTRY_FILE
    ) -> RunResult:
        """Run `entry` (the program, or the test runner) with `arguments` as
        JSON on stdin."""
        problem = self._docker_problem()
        if problem:
            return RunResult(status="unavailable", error=problem)

        name = f"archie-run-{uuid.uuid4().hex[:12]}"
        start = time.monotonic()
        try:
            proc = subprocess.run(
                self.command(source_dir.resolve(), name, entry),
                input=json.dumps(arguments),
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            subprocess.run(["docker", "kill", name], capture_output=True)
            return RunResult(
                status="timeout",
                error=f"Execution exceeded {self.timeout_seconds:g} seconds.",
                stdout=_truncate(_text(exc.stdout)),
                stderr=_truncate(_text(exc.stderr)),
                duration_ms=int((time.monotonic() - start) * 1000),
            )
        duration_ms = int((time.monotonic() - start) * 1000)
        return parse_output(proc.stdout, proc.stderr, proc.returncode, duration_ms)


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode(errors="replace") if isinstance(value, bytes) else value


def parse_output(
    stdout: str, stderr: str, exit_code: int, duration_ms: int
) -> RunResult:
    """Split program output from the result envelope printed by the entry point."""
    head, marker, tail = stdout.rpartition(RESULT_MARKER)
    common = {
        "stderr": _truncate(stderr),
        "exit_code": exit_code,
        "duration_ms": duration_ms,
    }
    if not marker:
        reason = "killed (out of memory?)" if exit_code == 137 else "crashed"
        return RunResult(
            status="error",
            error=f"Program {reason} with exit code {exit_code}.",
            stdout=_truncate(stdout),
            **common,
        )
    program_stdout = _truncate(head.removesuffix("\n"))
    try:
        envelope = json.loads(tail.strip())
    except json.JSONDecodeError:
        return RunResult(
            status="error", error="Malformed result.", stdout=program_stdout, **common
        )
    if envelope.get("ok"):
        return RunResult(
            status="success",
            value=envelope.get("value"),
            stdout=program_stdout,
            **common,
        )
    if isinstance(envelope.get("failure"), dict):
        return RunResult(
            status="failed",
            error=envelope.get("error"),
            failure=envelope["failure"],
            stdout=program_stdout,
            **common,
        )
    return RunResult(
        status="error", error=envelope.get("error"), stdout=program_stdout, **common
    )
