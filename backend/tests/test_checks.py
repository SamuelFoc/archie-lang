import pytest
from conftest import DELEGATING_APP
from conftest import GREETER
from conftest import make_composed

from archie.compiler.checks import ALLOWED_IMPORTS
from archie.compiler.checks import check_implementation
from archie.compiler.provider import Implementation
from archie.compiler.python_target import plan_requests

REQUEST = next(
    r
    for r in plan_requests(make_composed(DELEGATING_APP, GREETER))
    if r.component.id == "application"
)


def problems(body: str, imports: list[str] | None = None) -> list[str]:
    return check_implementation(
        Implementation(body=body, imports=imports or []), REQUEST
    )


@pytest.mark.parametrize(
    "body",
    [
        "return self.greeter.greet(name=name)",
        "result = self.greeter.greet(name=name.strip())\nreturn result",
        "def shout(s):\n    return s.upper()\nreturn shout(name)",
        "return str(math.floor(len(name)))",
    ],
)
def test_accepts_valid_bodies(body):
    assert problems(body, ["math"]) == []


@pytest.mark.parametrize(
    ("body", "imports", "expected"),
    [
        ("return name +", [], "Syntax error"),
        ("import os\nreturn name", [], "Do not write import statements"),
        ("return os.getcwd()", ["os"], "Import 'os' is not allowed"),
        ("return open('x').read()", [], "open is not allowed"),
        ("return eval('name')", [], "eval is not allowed"),
        (
            "return getattr(self, 'greeter').greet(name=name)",
            [],
            "getattr is not allowed",
        ),
        ("return name.__class__.__name__", [], "dunder attribute"),
        ("self.count = 1\nreturn name", [], "no persistent state"),
        ("return self.database.get(name)", [], "neither a method"),
        ("return self.greeter.wave(name=name)", [], "has no public method wave"),
        (
            "return _c_greeter.Greeter().greet(name=name)",
            [],
            "use declared dependencies",
        ),
        ("global X\nreturn name", [], "global and nonlocal"),
        ("yield name", [], "Generators"),
        ("name.upper()", [], "must return a String"),
    ],
)
def test_rejects_violations(body, imports, expected):
    found = problems(body, imports)
    assert any(expected in p for p in found), found


def test_allowed_imports_exclude_system_modules():
    for module in ["os", "sys", "subprocess", "socket", "pathlib", "importlib"]:
        assert module not in ALLOWED_IMPORTS
