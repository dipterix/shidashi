"""Template files: reading them, rendering their ``{{ }}`` blocks (the R that
templates use, see ``_rsyntax``), and the HTML dependencies a page needs."""

from __future__ import annotations

import os
from collections.abc import Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING

from htmltools import HTML, HTMLDependency, TagList
from shiny import ui
from shiny.session import get_current_session

from ._rsyntax import (
    DEPS_PLACEHOLDER,
    Env,
    Node,
    TemplateSyntaxError,
    evaluate,
    parse,
    split_template,
    to_html,
)

if TYPE_CHECKING:
    from ._view import View

# The dependencies ui.page_html() always puts on a page itself (requirejs,
# jQuery, Shiny). It does not remove duplicates, so a page must not add these.
PAGE_HTML_DEPENDENCY_NAMES: frozenset[str] = frozenset(
    dep.name for dep in ui.page_html(DEPS_PLACEHOLDER).render()["dependencies"]
)


def resolve_dependencies(
    deps: Iterable[HTMLDependency], *, exclude: Collection[str] = ()
) -> list[HTMLDependency]:
    """One dependency per name, in first-seen order, keeping the highest version.

    Names in ``exclude`` are dropped.
    """
    resolved: dict[str, HTMLDependency] = {}
    for dep in deps:
        if dep.name in exclude:
            continue
        current = resolved.get(dep.name)
        if current is None or dep.version > current.version:
            resolved[dep.name] = dep
    return list(resolved.values())


@dataclass(frozen=True)
class _Block:
    node: Node
    line: int
    source: str


class Templates:
    """The template files under ``root`` (``index.html``, ``views/``,
    ``modules/<id>/module-ui.html``).

    A file is parsed when it is first rendered, and parsed again when it
    changes.
    """

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root)
        self._parsed: dict[str, tuple[tuple[int, int], tuple[str | _Block, ...]]] = {}

    def parse(self, name: str) -> tuple[str | _Block, ...]:
        """The text and the parsed blocks of the file ``name``, relative to
        ``root`` (``"views/header.html"``).

        Raises ``FileNotFoundError`` for a missing file, and
        ``TemplateSyntaxError`` naming the file and the line for a block that
        is not the R that templates can use.
        """
        stat = (self.root / name).stat()
        key = (stat.st_mtime_ns, stat.st_size)
        cached = self._parsed.get(name)
        if cached is not None and cached[0] == key:
            return cached[1]
        text = (self.root / name).read_text(encoding="utf-8")
        try:
            pieces = tuple(
                source if kind == "text" else _Block(parse(source, line), line, source)
                for kind, source, line in split_template(text)
            )
        except TemplateSyntaxError as error:
            raise TemplateSyntaxError(f"{name}, {error}") from None
        self._parsed[name] = (key, pieces)
        return pieces

    def render(
        self, name: str, variables: Mapping[str, object], view: View | None = None
    ) -> tuple[str, list[HTMLDependency]]:
        """The HTML of the file ``name`` and the dependencies of the tags in it.

        Blocks see ``variables`` and the names of ``view`` (see ``_rsyntax``).
        An error in a block gets the note ``In <name>, line <n>: {{ <source> }}``.
        """
        pieces = self.parse(name)
        scope = dict(variables)
        env = Env(scope, view)
        html: list[str] = []
        deps: list[HTMLDependency] = []
        # view.include_view() passes these variables on, as R does
        if view is not None:
            view._frames.append(scope)
        try:
            with using_templates(self):
                for piece in pieces:
                    if isinstance(piece, str):
                        html.append(piece)
                        continue
                    try:
                        text, block_deps = to_html(evaluate(piece.node, env))
                    except Exception as error:
                        error.add_note(
                            f"In {name}, line {piece.line}: {{{{ {piece.source.strip()} }}}}"
                        )
                        raise
                    html.append(text)
                    deps.extend(block_deps)
        finally:
            if view is not None:
                view._frames.pop()
        return "".join(html), deps


# The templates of the page being rendered
_CURRENT_TEMPLATES: ContextVar[Templates | None] = ContextVar("shidashi_templates", default=None)


@contextmanager
def using_templates(templates: Templates) -> Iterator[None]:
    """Make ``templates`` the current ones (``current_templates()``) inside
    the ``with`` block."""
    token = _CURRENT_TEMPLATES.set(templates)
    try:
        yield
    finally:
        _CURRENT_TEMPLATES.reset(token)


def current_templates() -> Templates:
    """The templates that components draw their views from: those of the page
    being rendered, else those of the current session's App, else the
    builtin template's."""
    templates = _CURRENT_TEMPLATES.get()
    if templates is not None:
        return templates
    session = get_current_session()
    app = getattr(session.app, "shidashi", None) if session is not None else None
    if app is not None:
        return app.templates
    return Templates(builtin_template())


def render_view(file: str, variables: Mapping[str, object]) -> TagList:
    """``views/<file>`` of the current templates, rendered with ``variables``
    (R: ``htmlTemplate()`` on a view's file), with its dependencies."""
    html, deps = current_templates().render(f"views/{file}", variables)
    return TagList(HTML(html), *deps)


def builtin_template(name: str = "bslib-bare") -> Path:
    """The folder of a template that ships with shidashi."""
    path = Path(str(resources.files("shidashi") / "builtin-templates" / name))
    if not (path / "index.html").is_file():
        raise ValueError(f"shidashi has no builtin template named {name!r}")
    return path
