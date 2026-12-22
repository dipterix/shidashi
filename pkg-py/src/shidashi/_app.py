"""The App: serves a template's pages and starts the server of the module a
page shows (R: adminlte_ui(), load_module() and the template's server.R).
Errors in module code show as toasts and leave the session open."""

from __future__ import annotations

import functools
import inspect
import logging
import os
import secrets
import sys
import traceback
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast, overload

import shiny
from htmltools import html_escape
from shiny import Inputs, Outputs, Session, module, reactive, render, ui
from shiny.session import get_current_session, session_context
from shiny.types import (
    MISSING,
    MISSING_TYPE,
    NotifyException,
    SafeException,
    SilentException,
)
from starlette.requests import Request
from starlette.types import Receive, Scope, Send

from ._comments import CommentStore
from ._events import SessionEntry, register_session
from ._modules import import_module, module_dirs, parse_query
from ._notification import show_notification
from ._template import DEPS_PLACEHOLDER, Templates
from ._view import View

if TYPE_CHECKING:
    # Only for type hints: py-shiny does not export the types that
    # ui.page_html() and reactive.effect() return
    from shiny.reactive._reactives import Effect_
    from shiny.ui._page import PageHtmlDocument

_logger = logging.getLogger("shidashi")

# The style of the error text on the 500 page (R: adminlte_ui())
_ERROR_STYLE = "word-wrap: break-word; white-space: break-spaces;"

ServerFunction = Callable[[Inputs, Outputs, Session], None]
EffectFunction = Callable[[], None] | Callable[[], Awaitable[None]]


class _ShinyApp(shiny.App):
    """The shiny.App of a shidashi App; servers reach the App through
    ``session.app.shidashi``."""

    shidashi: App


class App:
    """A shidashi dashboard: a template folder served as a Shiny app.

    Parameters
    ----------
    root
        The template folder: ``index.html``, ``views/``, ``modules.yaml``,
        ``modules/<id>/`` and ``www/``.
    view
        The class of the pages' views, where the names in templates are looked
        up: ``shidashi.View`` or a subclass of it.
    server
        The app's server function. It should call ``shidashi.run_module(session)``
        to start the server of the module the page shows; without one, the app
        does only that.
    enable_comments
        App-level default reported by ``shidashi.comments_enabled()``. Modules
        opt in by calling ``shidashi.enable_comments()`` (which defaults to
        ``enabled=comments_enabled(session=session)``), and individual modules
        can disable comments in ``modules.yaml`` with ``enable_comments: no``.
        Default is ``True``.
    username
        Optional author name recorded on saved UI comments (defaults to the
        operating system user via ``getpass.getuser()``).
    max_comments
        Maximum number of comments rendered in the UI at once (default ``40``;
        set ``0`` for unlimited). Mirrors R's
        ``template_settings$set(max_comments = ...)``.
    comment_path
        Directory where UI comments are stored (default ``"./comments"``).
        Relative paths are resolved against ``root``; absolute paths are used
        as-is. Mirrors R's ``template_settings$get("comment_path", "./comments")``.

    Attributes
    ----------
    templates
        The template files of ``root``, which render the pages.

    The open pages (``shidashi.register_session()``) and their events live on
    the App, not in the package, so two Apps in one process do not share them.

    Notes
    -----
    The App is an ASGI app: run it with ``shiny run app.py`` or any ASGI
    server. It puts ``root`` first on ``sys.path``, so module code imports as
    ``modules.<id>.module``.
    """

    def __init__(
        self,
        root: str | os.PathLike[str],
        *,
        view: type[View] = View,
        server: ServerFunction | None = None,
        enable_comments: bool = True,
        username: str | None = None,
        max_comments: int = 40,
        comment_path: str | os.PathLike[str] = "./comments",
    ) -> None:
        self.root = Path(root).resolve()
        if not (self.root / "index.html").is_file():
            raise ValueError(f"{self.root} is not a shidashi template: it has no index.html")
        module_dirs(self.root)  # module folders must be named like identifiers
        if str(self.root) not in sys.path:
            sys.path.insert(0, str(self.root))
        self.templates = Templates(self.root)
        # The open pages, by root session id (see _events.py)
        self._sessions: dict[str, SessionEntry] = {}
        # Disk-backed UI comment stores, by normalized comments directory (see _comments.py)
        self._comment_stores: dict[Path, CommentStore] = {}
        # Unique token per App launch (distinguishes Open vs Archived UI comments)
        self._app_session_token: str = secrets.token_hex(8)
        self.enable_comments = bool(enable_comments)
        self.username = username
        self.max_comments = max_comments
        self.comment_path: str | os.PathLike[str] = comment_path
        self.view_class = view
        www = self.root / "www"
        self.shiny = _ShinyApp(
            ui=self.page,
            server=server or _default_server,
            static_assets=www if www.is_dir() else None,
        )
        self.shiny.shidashi = self

    def page(self, request: Request) -> PageHtmlDocument:
        """The page for a request: the dashboard (``/``), a module page
        (``/?module=<id>&shared_id=<sid>``), or the 404 or 500 page."""
        query = request.url.query
        module_id, shared_id = parse_query(query)
        # The variables R gives pages (R: load_module())
        variables: dict[str, object] = {
            ".request": {
                "QUERY_STRING": f"?{query}" if query else "",
                "PATH_INFO": request.url.path,
                "REQUEST_METHOD": request.method,
            },
            ".shared_id": shared_id,
            ".module_id": module_id,
        }
        try:
            name = self._template_name(module_id)
            if name is None:
                return _minimal_page("404 Page not found", "Page not found (404)")
            view = self.view_class(self, request, module_id, shared_id)
            return self._render(name, variables, view)
        except Exception as error:
            _logger.exception("Cannot render the page %s", request.url)
            text = "".join(traceback.format_exception(error))
            message = f"Error message:\n{error}\nTraceback:\n{text}"
            view = self.view_class(self, request, module_id, shared_id)
            error_variables = {**variables, "error": ui.pre(message, style=_ERROR_STYLE)}
            try:
                return self._render("views/500.html", error_variables, view)
            except Exception:
                _logger.exception("Cannot render views/500.html")
                return _minimal_page("500 Error", message)

    def _template_name(self, module_id: str | None) -> str | None:
        if module_id is None:
            return "index.html"
        # Exact names: on a case-insensitive disk, "Page500" finds page500's files
        if module_id not in module_dirs(self.root):
            return "views/404.html" if (self.root / "views" / "404.html").is_file() else None
        own = f"modules/{module_id}/module-ui.html"
        return own if (self.root / own).is_file() else "views/module-ui.html"

    def _render(self, name: str, variables: dict[str, object], view: View) -> PageHtmlDocument:
        html, deps = self.templates.render(name, variables, view)
        if DEPS_PLACEHOLDER not in html:
            raise ValueError(
                f"{name} must call headContent() in its <head> (views/header.html"
                " does): that is where the page's scripts and styles go"
            )
        view._add_dependencies(deps)
        return ui.page_html(html, extra_deps=view.dependencies())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.shiny(scope, receive, send)


def _minimal_page(title: str, text: str) -> PageHtmlDocument:
    """A page that needs no template file."""
    html = (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{html_escape(title)}</title>\n{DEPS_PLACEHOLDER}\n</head>\n<body>\n"
        f'<pre style="{_ERROR_STYLE}">{html_escape(text)}</pre>\n</body>\n</html>\n'
    )
    return ui.page_html(html)


def module_to_run(root: Path, url_search: str) -> str | None:
    """The module a page with the query ``url_search`` shows, if it exists."""
    module_id, _ = parse_query(url_search)
    if module_id is None or module_id not in module_dirs(root):
        return None
    return module_id


@module.server
def _default_drawer(input: Inputs, output: Outputs, session: Session) -> None:
    # R: load_module(), R/modules.R
    @render.ui
    def shidashi_drawer() -> ui.Tag:
        return ui.p("AI agent has been disabled for this module.")


def run_module(session: Session) -> None:
    """Start the server of the module that the session's page shows.

    Call it in the app's server function. On a module page
    (``?module=<id>``), it registers the page (``shidashi.register_session()``),
    fills the drawer with its default text, then calls ``module_server(<id>)``
    from ``modules/<id>/module.py`` if that file exists; an error there shows
    as a toast. On the dashboard page it does nothing.
    """
    app = session.app
    if not isinstance(app, _ShinyApp):
        raise TypeError("run_module() needs a session of a shidashi.App")
    with reactive.isolate():
        search = session.clientdata.url_search()
    root = app.shidashi.root
    module_id = module_to_run(root, search)
    if module_id is None:
        return
    with session_context(session):
        # R: load_module() registers the module's session before its server
        scoped = session.make_scope(module_id)
        register_session(scoped)
        _default_drawer(module_id)
        if (root / "modules" / module_id / "module.py").is_file():
            try:
                import_module(root, module_id).module_server(module_id)
            except Exception as error:  # noqa: BLE001 (logged and shown by _report_error)
                _report_error(error, session, module_id)


def _default_server(input: Inputs, output: Outputs, session: Session) -> None:
    run_module(session)


def _report_error(error: BaseException, session: Session | None, where: str) -> None:
    """Log an error from module code and show it as a toast on the session's
    page, which stays open (R: RAVE's error_notification()).

    ``req()``'s silent errors are ignored, and py-shiny's ``NotifyException``
    is raised again for py-shiny to show. ``where`` (the module id) is the
    toast's subtitle.
    """
    if isinstance(error, SilentException):
        return
    if isinstance(error, NotifyException):
        raise error
    _logger.error("Error in %s", where or "the app's server code", exc_info=error)
    if session is None:
        return
    message = f"{type(error).__name__}: {error}"
    if session.app.sanitize_errors and not isinstance(error, SafeException):
        message = session.app.sanitize_error_msg
    try:
        show_notification(
            html_escape(message),
            title="Error",
            subtitle=where,
            type="danger",
            autohide=True,
            delay=30000,
            session=session,
        )
    except Exception:
        _logger.exception("Cannot show the error of %s on the page", where or "the app")


def _report_from_effect(error: Exception) -> None:
    session = get_current_session()
    _report_error(error, session, str(session.ns) if session is not None else "")


def _guarded(fn: EffectFunction) -> EffectFunction:
    # As py-shiny decides: a coroutine function, or an object whose __call__ is one
    if inspect.iscoroutinefunction(fn) or inspect.iscoroutinefunction(type(fn).__call__):
        async_fn = cast(Callable[[], Awaitable[None]], fn)

        @functools.wraps(fn)
        async def guarded_async() -> None:
            try:
                await async_fn()
            except Exception as error:  # noqa: BLE001 (logged and shown by _report_error)
                _report_from_effect(error)

        return guarded_async

    @functools.wraps(fn)
    def guarded() -> None:
        try:
            fn()
        except Exception as error:  # noqa: BLE001 (logged and shown by _report_error)
            _report_from_effect(error)

    return guarded


@overload
def effect(fn: EffectFunction) -> Effect_: ...


@overload
def effect(
    *,
    suspended: bool = False,
    priority: int = 0,
    session: MISSING_TYPE | Session | None = MISSING,
) -> Callable[[EffectFunction], Effect_]: ...


def effect(
    fn: EffectFunction | None = None,
    *,
    suspended: bool = False,
    priority: int = 0,
    session: MISSING_TYPE | Session | None = MISSING,
) -> Effect_ | Callable[[EffectFunction], Effect_]:
    """``@reactive.effect`` for module code: an error shows as a toast on the
    page and leaves the session open, where py-shiny would close it.

    Use it as ``@shidashi.effect`` above ``@reactive.event(...)``, or with
    the arguments of ``reactive.effect()``, as ``@shidashi.effect(priority=1)``.
    Async functions work too. ``req()`` stops an effect silently, as usual.
    The error and its traceback go to the ``shidashi`` logger; the toast
    names the module and shows the error's type and message (with
    ``sanitize_errors``, py-shiny's sanitized message, unless the error is a
    ``SafeException``).
    """

    def make(fn: EffectFunction) -> Effect_:
        create = reactive.effect(suspended=suspended, priority=priority, session=session)
        return create(_guarded(fn))

    return make if fn is None else make(fn)
