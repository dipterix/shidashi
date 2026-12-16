"""Hatch build hook: copies the files of R's bslib-bare template that the Python
package runs as they are (the page files and www/) into the package, at every
build: ``pip install``, ``pip install -e`` and ``python -m build``.

The repository keeps one copy of these files, R's, in
pkg-r/inst/builtin-templates/bslib-bare. Their copies in pkg-py are
gitignored, so this hook also names them to the build. pyproject.toml lists
the files, under [tool.hatch.build.hooks.custom].

An editable install reads the copies in pkg-py: after editing those files in
R's template, or rebuilding the browser bundle, run ``pip install -e .`` again.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

R_TEMPLATE = "pkg-r/inst/builtin-templates/bslib-bare"
PY_TEMPLATE = "pkg-py/src/shidashi/builtin-templates/bslib-bare"
# pkg-py's own files directly inside a shared folder, never deleted or
# overwritten: the module frame, which shows a module's py-shiny UI
OWN = {"views": {"module-ui.html"}}
# Finder metadata on macOS, never copied
IGNORED = {".DS_Store"}


class SharedTemplateHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        root = Path(self.root)
        source, dest = root / R_TEMPLATE, root / PY_TEMPLATE
        # A build from the source archive (sdist) has the copies, and no pkg-r
        copy = source.is_dir()
        for entry in self.config["shared"]:
            own = OWN.get(entry, set())
            if copy:
                _mirror(source / entry, dest / entry, own)
            if not (dest / entry).exists():
                raise FileNotFoundError(
                    f"{PY_TEMPLATE}/{entry}: missing, and no {R_TEMPLATE} to copy it from"
                )
            for path in _files(dest / entry):
                own_file = path.parent == dest / entry and path.name in own
                # Source maps stay out of the package: exclude in
                # pyproject.toml does not apply to artifacts
                if own_file or path.suffix == ".map":
                    continue
                build_data["artifacts"].append("/" + path.relative_to(root).as_posix())


def _mirror(source: Path, dest: Path, own: set[str]) -> None:
    """Make ``dest`` an exact copy of ``source`` (a file or a folder), except
    the files named in ``own`` directly inside it."""
    if source.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        return
    if dest.is_dir():
        for path in dest.iterdir():
            if path.name in own:
                continue
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()

    def ignore(folder: str, names: list[str]) -> set[str]:
        top = Path(folder) == source
        return {name for name in names if name in IGNORED or (top and name in own)}

    shutil.copytree(source, dest, ignore=ignore, dirs_exist_ok=True)


def _files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(p for p in path.rglob("*") if p.is_file() and p.name not in IGNORED)
