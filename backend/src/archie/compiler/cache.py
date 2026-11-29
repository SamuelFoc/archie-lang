"""Content-addressed cache of validated method implementations.

A method's cache key is the SHA-256 of everything that can influence its
generated body: the full compilation context the provider receives (method
signature and specification, component description, settings, state,
local method contracts, direct dependency contracts, dataclass
definitions; see archie.llm.prompt), the provider's instructions, the
target, allowed imports, provider, model and reasoning effort, and the
compiler and prompt versions. Editor metadata such as folders never reaches
the context, so it cannot invalidate entries.

Only implementations that passed the static checks are stored; entries are
re-checked before reuse (checks may have become stricter).
"""

import hashlib
import json
import os
from datetime import UTC
from datetime import datetime
from pathlib import Path

from archie.compiler.provider import Implementation
from archie.compiler.provider import ImplementationProvider
from archie.compiler.provider import ImplementationRequest

# Bump when generated structure or checks change in a way that should
# invalidate every cached implementation.
COMPILER_VERSION = "0.0.8"


def cache_key(request: ImplementationRequest, provider: ImplementationProvider) -> str:
    from archie.llm.prompt import INSTRUCTIONS
    from archie.llm.prompt import PROMPT_VERSION
    from archie.llm.prompt import build_input

    material = {
        "compiler": COMPILER_VERSION,
        "prompt_version": PROMPT_VERSION,
        "instructions": hashlib.sha256(INSTRUCTIONS.encode()).hexdigest(),
        "target": request.target,
        "allowed_imports": list(request.allowed_imports),
        "factory": request.factory,
        "provider": provider.name,
        "model": provider.model,
        "reasoning_effort": getattr(provider, "reasoning_effort", None),
        # The complete context the provider sees (first attempt, no repair).
        "context": build_input(request),
    }
    blob = json.dumps(material, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


class ImplementationCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> Implementation | None:
        try:
            data = json.loads(self._path(key).read_text(encoding="utf-8"))
            if data.get("key") != key:
                return None  # Corrupt or misplaced entry: ignore.
            return Implementation(body=data["body"], imports=list(data["imports"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def put(
        self, key: str, impl: Implementation, provider: ImplementationProvider
    ) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "key": key,
            "body": impl.body,
            "imports": impl.imports,
            "provider": provider.name,
            "model": provider.model,
            "created_at": datetime.now(UTC).isoformat(),
        }
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(entry, indent=2), encoding="utf-8")
        os.replace(tmp, path)
