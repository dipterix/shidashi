"""The bslib-bare template's HTML: R's page files, copied from pkg-r at build
time by pkg-py/hatch_build.py, and blocks that the R subset parses."""

import tomllib
from pathlib import Path

import pytest

from _helpers import BUILTIN, FIXTURES
from shidashi._template import Templates

ROOT = Path(__file__).resolve().parents[2]
R_TEMPLATE = ROOT / "pkg-r" / "inst" / "builtin-templates" / "bslib-bare"


def _files(root: Path, entry: str) -> list[str]:
    path = root / entry
    if not path.is_dir():
        return [entry]
    return sorted(
        p.relative_to(root).as_posix() for p in path.rglob("*") if p.is_file() and p.name != ".DS_Store"
    )


@pytest.mark.skipif(not R_TEMPLATE.is_dir(), reason="needs pkg-r from the repository")
def test_shared_files_match_r():
    # What the build copies from R's template (pyproject.toml), except the
    # source maps, which the wheel leaves out; pkg-py's views/module-ui.html
    # is its own
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    entries = config["tool"]["hatch"]["build"]["hooks"]["custom"]["shared"]
    shared = [
        name
        for entry in entries
        for name in _files(R_TEMPLATE, entry)
        if not name.endswith(".map")
    ]
    assert "views/header.html" in shared
    assert "www/shidashi/js/index.js" in shared
    assert "views/module-ui.html" not in shared
    for name in shared:
        # an editable install keeps the copies of its last build
        same = (BUILTIN / name).read_bytes() == (R_TEMPLATE / name).read_bytes()
        assert same, f"{name} differs from R's; run `pip install -e .` again"
    # pkg-py's views are R's views plus its module frame
    assert _files(BUILTIN, "views") == sorted([*_files(R_TEMPLATE, "views"), "views/module-ui.html"])


def test_every_block_parses():
    names = [
        p.relative_to(BUILTIN).as_posix()
        for p in sorted(BUILTIN.rglob("*.html"))
        if "www" not in p.relative_to(BUILTIN).parts
    ]
    assert "views/module-ui.html" in names
    assert "views/card.html" in names
    templates = Templates(BUILTIN)
    for name in names:
        templates.parse(name)


def test_r_fixtures_exist():
    for name in (
        "sidebar",
        "index",
        "getstarted",
        "page500",
        "404",
        "card",
        "widgets",
        "demo",
        "session_events",
    ):
        assert (FIXTURES / f"{name}.html").is_file(), name
    assert (FIXTURES / "modules.yaml").is_file()
    assert (FIXTURES / "sidebar.html").read_text().count("shidashi-nav-link") == 14
