"""Fixtures: the builtin template, apps made from it, and templates to change."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import shidashi
from _helpers import BUILTIN, load_app


def _forget_template_modules() -> None:
    for name in [n for n in sys.modules if n == "modules" or n.startswith("modules.")]:
        del sys.modules[name]


@pytest.fixture(autouse=True)
def _isolate_imports() -> Iterator[None]:
    """Each test starts without a template on sys.path or its modules imported.

    An App puts its template on sys.path and imports `modules.<id>.module`;
    templates in different tests must not see each other's modules.
    """
    path = list(sys.path)
    _forget_template_modules()
    yield
    sys.path[:] = path
    _forget_template_modules()


@pytest.fixture
def builtin_root() -> Path:
    return BUILTIN


@pytest.fixture
def template_app() -> shidashi.App:
    return load_app(BUILTIN)


@pytest.fixture
def make_template(tmp_path: Path) -> Callable[[dict[str, str]], Path]:
    """Copy the builtin template, then write the given files into the copy."""

    def make(files: dict[str, str]) -> Path:
        root = tmp_path / "template"
        shutil.copytree(BUILTIN, root, ignore=shutil.ignore_patterns("__pycache__"))
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return root

    return make
