"""The object templates see as ``view``: page settings, and the pieces R's
templates make with shidashi functions."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from htmltools import HTMLDependency, Tag, TagList, tags
from markupsafe import Markup
from shiny import module, ui
from starlette.requests import Request

from ._modules import (
    Divider,
    MenuItem,
    import_module,
    module_label,
    read_settings,
    sidebar_entries,
)
from ._template import (
    DEPS_PLACEHOLDER,
    PAGE_HTML_DEPENDENCY_NAMES,
    resolve_dependencies,
)
from .ui import as_badge, as_icon

if TYPE_CHECKING:
    from ._app import App


@module.ui
def _drawer(output_id: str) -> TagList:
    # R: module_drawer(), R/drawer.R
    return TagList(
        tags.div(
            tags.div(tags.i(class_="fas fa-xmark"), class_="shidashi-drawer-close-tab"),
            tags.div(ui.output_ui(output_id), class_="shidashi-drawer-content"),
            class_="shidashi-drawer",
        ),
        tags.div(class_="shidashi-drawer-overlay"),
    )


class View:
    """What a page's template sees as ``view``.

    Each page render gets a new view. Subclass it to change the page settings
    (``page_title()``, ``body_class()`` and the others; the defaults are the
    bslib-bare template's) and pass the subclass to ``shidashi.App(view=)``.

    Parameters
    ----------
    app
        The App that renders the page.
    request
        The page's request; the 404 page shows ``view.request.url.query``.
    module_id
        The module the page shows (``?module=<id>``), or ``None`` on the index
        page.
    shared_id
        The id shared by the pages of one dashboard window (``?shared_id=``).

    Attributes
    ----------
    error
        The error that the 500 page shows; ``None`` on other pages.
    """

    def __init__(
        self, app: App, request: Request, module_id: str | None, shared_id: str
    ) -> None:
        self.app = app
        self.request = request
        self.module_id = module_id
        self.shared_id = shared_id
        self.error: object = None
        self._bootstrap = False
        self._dependencies: list[HTMLDependency] = []

    # ---- Page settings (R: the template's R/common.R) ----

    def page_title(self, complete: bool = True) -> str:
        """The browser title; with ``complete=False``, the short name in the sidebar."""
        return "Shiny Dashboard Template - bslib" if complete else "ShiDashi"

    def page_logo(self, size: str = "normal") -> str | None:
        """The logo image's URL (``size`` is ``"normal"``, ``"small"`` or ``"large"``)."""
        return "shidashi/img/icon.png"

    def page_loader(self) -> object:
        """What shows while the dashboard loads; ``None`` for nothing."""
        return None

    def body_class(self) -> list[str]:
        """The classes of the dashboard's ``<body>``."""
        return ["dark-mode", "shidashi-drawer-no-overlay"]

    def nav_class(self) -> list[str]:
        """The classes of the top navigation bar."""
        return ["shidashi-header", "navbar", "navbar-expand"]

    def sidebar_class(self) -> list[str]:
        """The classes of the sidebar; ``"dark-mode"`` gives the dark sidebar."""
        return ["dark-mode"]

    # ---- Template pieces ----

    def include(self, file: str, **context: object) -> Markup:
        """Render ``views/<file>``; it sees ``view`` and ``context`` (R: include_view())."""
        template = self.app.env.get_template(f"views/{file}")
        return Markup(template.render({"view": self, **context}))

    def bslib_dependency(self) -> str:
        """Put Bootstrap 5 on the page, as py-shiny's page functions do.

        Returns an empty string (R: bslib_dependency()).
        """
        self._bootstrap = True
        return ""

    def head_content(self) -> Markup:
        """Where the page's scripts and styles go; every page's ``<head>`` needs
        it (R: shiny::headContent())."""
        return Markup(DEPS_PLACEHOLDER)

    def sidebar(self) -> Markup:
        """The sidebar menu that modules.yaml describes (R: adminlte_sidebar())."""
        entries = sidebar_entries(read_settings(self.app.root), self.shared_id)
        rendered: list[str] = []
        for entry in entries:
            if isinstance(entry, Divider):
                divider = tags.li(tags.span(entry.name), class_="nav-header nav-divider")
                rendered.append(str(divider))
            elif isinstance(entry, MenuItem):
                rendered.append(self._menu_item(entry))
            else:
                items = [self._menu_item(item) for item in entry.items]
                rendered.append(
                    self.include(
                        "menu-item-dropdown.html",
                        text=entry.name,
                        icon=as_icon(entry.icon, "nav-icon fas"),
                        badge=as_badge(entry.badge),
                        active=entry.open,
                        sub_items=Markup("\n".join(items)),
                    )
                )
        return Markup("\n".join(rendered))

    def _menu_item(self, item: MenuItem) -> Markup:
        return self.include(
            "menu-item.html",
            text=item.label,
            href=item.href,
            icon=as_icon(item.icon, "nav-icon fas"),
            badge=as_badge(item.badge),
            active=False,
            target="_blank",
            module=item.module_id,
        )

    def module_title(self) -> str:
        """The module's label in modules.yaml; empty on the index page."""
        return module_label(read_settings(self.app.root), self.module_id)

    def guess_body_class(self, cls: list[str] | str) -> str:
        """The classes of ``cls`` that module pages share with the dashboard:
        ``dark-mode`` and ``fancy-scroll-*`` (R: guess_body_class())."""
        tokens = (cls if isinstance(cls, str) else " ".join(cls)).split()
        kept = [t for t in tokens if t == "dark-mode" or t.startswith("fancy-scroll-")]
        return " ".join(dict.fromkeys(kept))

    def module_ui(self) -> object:
        """The module's UI: ``module_ui(<id>)`` from ``modules/<id>/module.py``.

        Raises LookupError when the module has no ``module.py``.
        """
        module_id = self._require_module("module_ui")
        return import_module(self.app.root, module_id).module_ui(module_id)

    def module_drawer(self, output_id: str = "shidashi_drawer") -> TagList:
        """The drawer panel of a module page (R: module_drawer()).

        Its content is the module's output ``output_id``; by default it says the
        module has no AI agent.
        """
        return _drawer(self._require_module("module_drawer"), output_id)

    def back_top_button(
        self,
        icon: str = "chevron-up",
        title: str = "Jump to",
        open_drawer: bool = True,
        drawer_icon: str = "ellipsis",
    ) -> Tag:
        """The floating buttons at the bottom right of a module page: back to
        top, a menu of the page's anchors titled ``title``, and with
        ``open_drawer`` a button that opens the drawer (R: back_top_button())."""
        header = tags.h6(title, class_="dropdown-header") if title else None
        drawer_button = None
        if open_drawer:
            drawer_button = tags.a(
                as_icon(drawer_icon),
                type="button",
                class_="btn btn-default btn-drawer-toggle",
                href="#",
                data_shidashi_action="drawer-toggle",
                title="Open panel",
            )
        return tags.div(
            drawer_button,
            tags.div(
                tags.a(
                    as_icon(icon),
                    type="button",
                    class_="btn btn-default btn-go-top border-right-1",
                    href="#",
                ),
                tags.button(
                    tags.span("Dropdown-Open", class_="sr-only visually-hidden"),
                    type="button",
                    class_="btn btn-default dropdown-toggle dropdown-toggle-split border-left-1",
                    # AdminLTE3
                    data_toggle="dropdown",
                    # bs5
                    data_bs_toggle="dropdown",
                    aria_haspopup="false",
                    aria_expanded="false",
                ),
                tags.div(header, class_="dropdown-menu dropdown-menu-end"),
                class_="btn-group dropup",
                role="group",
            ),
            class_="shidashi-back-to-top",
        )

    def as_icon(self, icon: str | Tag | None = None, class_: str = "fas") -> Tag | str:
        """A Font Awesome icon; see ``shidashi.ui.as_icon()``."""
        return as_icon(icon, class_)

    # ---- Dependencies ----

    def dependencies(self) -> list[HTMLDependency]:
        """The scripts and styles the page needs, besides the ones
        ``ui.page_html()`` adds itself (jQuery and Shiny)."""
        bootstrap = ui.page_bootstrap().get_dependencies() if self._bootstrap else []
        return resolve_dependencies(
            [*bootstrap, *self._dependencies], exclude=PAGE_HTML_DEPENDENCY_NAMES
        )

    def _add_dependencies(self, deps: Iterable[HTMLDependency]) -> None:
        self._dependencies.extend(deps)

    def _require_module(self, method: str) -> str:
        if self.module_id is None:
            raise ValueError(f"view.{method}() works only on module pages (?module=<id>)")
        return self.module_id
