"""Helpers for the tests: the builtin template, requests, page rendering,
sessions that record what they send, and DOM skeletons for comparing pages
with R's."""

from __future__ import annotations

import asyncio
import json
import re
import runpy
from collections.abc import Callable
from html.parser import HTMLParser
from importlib import resources
from pathlib import Path
from typing import Any

from shiny import reactive
from shiny._connection import MockConnection
from shiny.bookmark import RestoreContext
from shiny.session import Session, session_context
from shiny.session._session import AppSession
from starlette.requests import Request

import shidashi

BUILTIN = Path(str(resources.files("shidashi") / "builtin-templates" / "bslib-bare"))
# Pages and the sidebar rendered by R (make-r-fixtures.R)
FIXTURES = Path(__file__).parent / "fixtures" / "r"

# Elements without end tags
_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
# Font Awesome style and icon-name classes: R renames old icon names
# ("home" -> "fa-house"), so icons are compared by eye, not here
_ICON_CLASS = re.compile(r"fa[srb]|fa-[a-z0-9-]+")


def make_request(query: str = "") -> Request:
    """A GET request for the page at ``/?<query>``."""
    return Request(
        {
            "type": "http",
            "method": "GET",
            "scheme": "http",
            "server": ("127.0.0.1", 8000),
            "client": ("127.0.0.1", 50000),
            "root_path": "",
            "path": "/",
            "query_string": query.encode(),
            "headers": [],
        }
    )


def render(app: shidashi.App, query: str = "") -> str:
    """The HTML that ``app`` serves for ``/?<query>``."""
    return app.page(make_request(query)).render()["html"]


def load_app(root: Path) -> shidashi.App:
    """The ``app`` that a template's app.py makes."""
    app = runpy.run_path(str(root / "app.py"))["app"]
    assert isinstance(app, shidashi.App)
    return app


class RecordingConnection(MockConnection):
    """A connection that keeps what the session sends, and whether the
    session closed it."""

    def __init__(self) -> None:
        super().__init__()
        self.messages: list[dict[str, Any]] = []
        self.closed = False

    async def send(self, message: str) -> None:
        self.messages.append(json.loads(message))

    async def close(self, code: int, reason: str | None) -> None:
        self.closed = True


def make_session(app: shidashi.App, query: str = "") -> tuple[AppSession, RecordingConnection]:
    """A session of ``app`` for the page ``/?<query>``, and its connection.
    py-shiny makes it as for a browser, so it has its own id and can close."""
    conn = RecordingConnection()
    session = app.shiny._create_session(conn)
    session.input[".clientdata_url_search"]._set(f"?{query}" if query else "")
    return session, conn


def start_outputs(session: AppSession) -> None:
    """Make ``session`` send its outputs' values and errors, as py-shiny does
    once the browser's "init" message arrives."""
    session.bookmark._set_restore_context(RestoreContext())  # type: ignore[attr-defined]
    session._output_flush_enabled = True


def run_in_session(session: Session, fn: Callable[[], object] | None = None) -> None:
    """Run ``fn`` in ``session``, inside an event loop as py-shiny runs server
    code (sending from sync code needs one), then run the effects that are
    due."""

    async def run() -> None:
        if fn is not None:
            with session_context(session), reactive.isolate():
                fn()
        await reactive.flush()

    asyncio.run(run())


def custom(conn: RecordingConnection, type: str) -> list[dict[str, Any]]:
    """The payloads of the custom messages of ``type`` that ``conn`` got."""
    return [m["custom"][type] for m in conn.messages if type in m.get("custom", {})]


class _Skeleton(HTMLParser):
    def __init__(self, *, skip_content: bool, fragment: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[tuple[object, ...]] = []
        self.depth = 0
        self.in_body = fragment
        # depth of the element whose children are not recorded
        self.skip_below: int | None = None
        self.skip_content = skip_content

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "body":
            self.in_body = True
        skipping = self.skip_below is not None and self.depth > self.skip_below
        if self.in_body and not skipping:
            attr = {key: value or "" for key, value in attrs}
            classes = [c for c in attr.get("class", "").split() if not _ICON_CLASS.fullmatch(c)]
            data = sorted((k, v) for k, v in attr.items() if k.startswith("data-shidashi-"))
            self.items.append(
                (
                    tag,
                    tuple(sorted(classes)),
                    attr.get("id", ""),
                    tuple(data),
                    attr.get("shiny-module", ""),
                    attr.get("href", ""),
                    attr.get("title", ""),
                    attr.get("target", ""),
                )
            )
            if self._skips_children(tag, classes, attr):
                self.skip_below = self.depth
        if tag not in _VOID:
            self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID:
            return
        self.depth -= 1
        if self.skip_below is not None and self.depth == self.skip_below:
            self.skip_below = None

    def _skips_children(self, tag: str, classes: list[str], attr: dict[str, str]) -> bool:
        # the sidebar menu: its own test compares it
        if tag == "ul" and "shidashi-nav" in classes and attr.get("role") == "menu":
            return True
        # the module's content in a module frame (Python and R modules differ)
        if self.skip_content and tag == "div" and {"container-fluid", "py-3"} <= set(classes):
            self.skip_content = False
            return True
        return False


def skeleton(html: str, *, skip_content: bool) -> list[tuple[object, ...]]:
    """The elements of a page's body (or of a fragment), for comparing pages.

    One entry per element, in document order: tag, classes (without icon
    classes), id, ``data-shidashi-*`` attributes, ``shiny-module``, ``href``,
    ``title`` and ``target``. The sidebar menu's items are left out, and with
    ``skip_content`` so is the module content of a module page.
    """
    parser = _Skeleton(skip_content=skip_content, fragment="<body" not in html.lower())
    parser.feed(html)
    parser.close()
    return parser.items


class _Canonical(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[tuple[object, ...]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.items.append(("start", tag, tuple(sorted((k, v or "") for k, v in attrs))))

    def handle_endtag(self, tag: str) -> None:
        self.items.append(("end", tag))

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.items.append(("text", " ".join(data.split())))


def canonical(html: str) -> list[tuple[object, ...]]:
    """The tags of ``html`` with their attributes sorted, and the text between
    them with whitespace collapsed: equal for markup that differs only in
    attribute order and layout."""
    parser = _Canonical()
    parser.feed(html)
    parser.close()
    return parser.items
