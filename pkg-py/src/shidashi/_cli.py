"""The shidashi command line: ``shidashi create`` and ``shidashi run``."""

from __future__ import annotations

import argparse
import shlex
import shutil
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

import shiny

from ._template import builtin_template


def _template_names() -> list[str]:
    folder = Path(str(resources.files("shidashi") / "builtin-templates"))
    return sorted(path.name for path in folder.iterdir() if (path / "index.html").is_file())


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shidashi", description="Shiny for Python dashboards made of modules."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a dashboard")
    run.add_argument(
        "dir", nargs="?", default=".", help="the dashboard's folder (default: the current folder)"
    )
    run.add_argument("--host", default="127.0.0.1", help="default: 127.0.0.1")
    run.add_argument("--port", type=int, default=8000, help="default: 8000")
    run.add_argument("--reload", action="store_true", help="restart when a file changes")
    run.add_argument(
        "--launch-browser", action="store_true", help="open the dashboard in a browser"
    )

    create = commands.add_parser("create", help="create a dashboard from a template")
    create.add_argument("dest", help="the new dashboard's folder")
    create.add_argument("--template", default="bslib-bare", choices=_template_names())
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line with ``argv`` (default: ``sys.argv[1:]``).

    Returns the exit status.
    """
    args = _parser().parse_args(argv)
    if args.command == "create":
        return _create(Path(args.dest), args.template)
    return _run(
        Path(args.dir),
        host=args.host,
        port=args.port,
        reload=args.reload,
        launch_browser=args.launch_browser,
    )


def _create(dest: Path, template: str) -> int:
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        print(f"{dest} exists and is not an empty folder; choose another folder", file=sys.stderr)
        return 1
    shutil.copytree(
        builtin_template(template),
        dest,
        ignore=shutil.ignore_patterns("__pycache__", "comments"),
        dirs_exist_ok=True,
    )
    print(f"Created {dest}; run it with: shidashi run {shlex.quote(str(dest))}")
    return 0


def _run(folder: Path, *, host: str, port: int, reload: bool, launch_browser: bool) -> int:
    if not (folder / "app.py").is_file():
        print(
            f"No app.py in {folder}; create a dashboard with:"
            f" shidashi create {shlex.quote(str(folder))}",
            file=sys.stderr,
        )
        return 2
    shiny.run_app(
        "app:app",
        host=host,
        port=port,
        reload=reload,
        launch_browser=launch_browser,
        app_dir=str(folder),
    )
    return 0
