"""Backend configuration from environment variables.

A `.env` file in the repository root is loaded if present (it never
overrides variables already set). Secrets stay in the backend: they are not
returned by the API and not passed to generated programs.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from archie.compiler.demo_provider import DemoImplementationProvider
from archie.compiler.provider import ImplementationProvider

REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    workspace: Path
    builds: Path
    cache: Path
    runtime_image: str
    run_timeout: float
    max_attempts: int
    workers: int


def load_env() -> None:
    """Load the repo-root .env unless ARCHIE_LOAD_DOTENV=0 (used by tests)."""
    if os.environ.get("ARCHIE_LOAD_DOTENV", "1") != "0":
        load_dotenv(REPO_ROOT / ".env", override=False)


def _path(variable: str, default: Path) -> Path:
    """Path from the environment; relative paths are relative to the repo
    root (not the directory the server was started from)."""
    value = os.environ.get(variable)
    if not value:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


def settings(workspace: Path | None = None, builds: Path | None = None) -> Settings:
    workspace = workspace or _path("ARCHIE_WORKSPACE", REPO_ROOT / "workspace")
    return Settings(
        workspace=workspace,
        # Dot-prefixed, so it can never collide with a project ID.
        builds=builds or _path("ARCHIE_BUILDS", workspace / ".builds"),
        cache=_path("ARCHIE_CACHE", workspace / ".cache"),
        runtime_image=os.environ.get("ARCHIE_RUNTIME_IMAGE", "python:3.13-slim"),
        run_timeout=float(os.environ.get("ARCHIE_RUN_TIMEOUT", "10")),
        max_attempts=int(os.environ.get("ARCHIE_MAX_ATTEMPTS", "3")),
        workers=int(os.environ.get("ARCHIE_GENERATION_WORKERS", "4")),
    )


def providers() -> tuple[dict[str, ImplementationProvider], str]:
    """Configured providers and the default provider name."""
    available: dict[str, ImplementationProvider] = {
        "demo": DemoImplementationProvider()
    }
    key = os.environ.get("OPENAI_API_KEY")
    model = os.environ.get("ARCHIE_OPENAI_MODEL")
    if key and model:
        from archie.llm.openai_provider import REASONING_EFFORTS
        from archie.llm.openai_provider import OpenAIImplementationProvider

        effort = os.environ.get("ARCHIE_OPENAI_REASONING_EFFORT") or None
        if effort is not None and effort not in REASONING_EFFORTS:
            raise RuntimeError(
                f"ARCHIE_OPENAI_REASONING_EFFORT={effort!r} is invalid. Use one of: "
                f"{', '.join(REASONING_EFFORTS)}."
            )
        available["openai"] = OpenAIImplementationProvider(
            model=model,
            api_key=key,
            base_url=os.environ.get("OPENAI_BASE_URL") or None,
            reasoning_effort=effort,
        )
    default = os.environ.get("ARCHIE_PROVIDER") or (
        "openai" if "openai" in available else "demo"
    )
    if default not in available:
        raise RuntimeError(
            f"ARCHIE_PROVIDER={default!r} is not configured. Available: "
            f"{', '.join(available)}."
        )
    return available, default
