"""The App: serves a template's pages and starts the server of the module a
page shows (R: adminlte_ui(), load_module() and the template's server.R)."""

from __future__ import annotations

import logging
import os
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import shiny
from markupsafe import escape
from shiny import Inputs, Outputs, Session, module, reactive, render, ui
from shiny.session import session_context
from starlette.requests import Request
from starlette.types import Receive, Scope, Send

from ._modules import import_module, module_dirs, parse_query
from ._template import DEPS_PLACEHOLDER, make_environment
from ._view import View

if TYPE_CHECKING:
    # Only for type hints: py-shiny does not export the type of ui.page_html()
    from shiny.ui._page import PageHtmlDocument

_logger = logging.getLogger("shidashi")

# The style of the error text on the 500 page (R: adminlte_ui())
_ERROR_STYLE = "word-wrap: break-word; white-space: break-spaces;"

ServerFunction = Callable[[Inputs, Outputs, Session], None]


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
        The class whose instance pages see as ``view``: ``shidashi.View`` or a
        subclass of it.
    server
        The app's server function. It should call ``shidashi.run_module(session)``
        to start the server of the module the page shows; without one, the app
        does only that.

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
    ) -> None:
        self.root = Path(root).resolve()
        if not (self.root / "index.html").is_file():
            raise ValueError(f"{self.root} is not a shidashi template: it has no index.html")
        module_dirs(self.root)  # module folders must be named like identifiers
        if str(self.root) not in sys.path:
            sys.path.insert(0, str(self.root))
        self.env = make_environment(self.root)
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
        module_id, shared_id = parse_query(request.url.query)
        view = self.view_class(self, request, module_id, shared_id)
        try:
            name = self._template_name(module_id)
            if name is None:
                return _minimal_page("404 Page not found", "Page not found (404)")
            return self._render(name, view)
        except Exception as error:
            _logger.exception("Cannot render the page %s", request.url)
            text = "".join(traceback.format_exception(error))
            view = self.view_class(self, request, module_id, shared_id)
            view.error = ui.pre(f"Error message:\n{error}\nTraceback:\n{text}", style=_ERROR_STYLE)
            try:
                return self._render("views/500.html", view)
            except Exception:
                _logger.exception("Cannot render views/500.html")
                return _minimal_page("500 Error", f"Error message:\n{error}\nTraceback:\n{text}")

    def _template_name(self, module_id: str | None) -> str | None:
        if module_id is None:
            return "index.html"
        # Exact names: on a case-insensitive disk, "Page500" finds page500's files
        if module_id not in module_dirs(self.root):
            return "views/404.html" if (self.root / "views" / "404.html").is_file() else None
        own = f"modules/{module_id}/module-ui.html"
        return own if (self.root / own).is_file() else "views/module-ui.html"

    def _render(self, name: str, view: View) -> PageHtmlDocument:
        html = self.env.get_template(name).render({"view": view})
        if DEPS_PLACEHOLDER not in html:
            raise ValueError(
                f"{name} must call view.head_content() in its <head> (views/header.html"
                " does): that is where the page's scripts and styles go"
            )
        return ui.page_html(html, extra_deps=view.dependencies())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.shiny(scope, receive, send)


def _minimal_page(title: str, text: str) -> PageHtmlDocument:
    """A page that needs no template file."""
    html = (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{escape(title)}</title>\n{DEPS_PLACEHOLDER}\n</head>\n<body>\n"
        f'<pre style="{_ERROR_STYLE}">{escape(text)}</pre>\n</body>\n</html>\n'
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
    (``?module=<id>``), it fills the drawer with its default text, then calls
    ``module_server(<id>)`` from ``modules/<id>/module.py`` if that file exists.
    On the dashboard page it does nothing.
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
        _default_drawer(module_id)
        if (root / "modules" / module_id / "module.py").is_file():
            import_module(root, module_id).module_server(module_id)


def _default_server(input: Inputs, output: Outputs, session: Session) -> None:
    run_module(session)
