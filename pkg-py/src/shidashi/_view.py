"""The page's view: what the names in a template's blocks call. Page settings,
and the pieces that R's templates make with shidashi functions, under R's
names (``page_title()`` calls ``view.page_title()``, and
``shidashi::include_view()`` calls ``view.include_view()``)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

from htmltools import HTML, HTMLDependency, Tag, TagList, tags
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
from ._template import PAGE_HTML_DEPENDENCY_NAMES, resolve_dependencies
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
    """The page's view: a name in a template's blocks that is not one of the
    template's variables is looked up here, with dots as underscores
    (``page_title()`` calls ``view.page_title()``, ``shidashi::include_view()``
    calls ``view.include_view()``). Names starting with ``_`` are not reachable.

    Each page render gets a new view. Subclass it to change the page settings
    (``page_title()``, ``body_class()`` and the others; the defaults are the
    bslib-bare template's) or to add functions for your templates, and pass
    the subclass to ``shidashi.App(view=)``.

    Parameters
    ----------
    app
        The App that renders the page.
    request
        The page's request. Templates see it as the variable ``.request``, as
        in R: ``.request$QUERY_STRING`` is the query with its ``?``.
    module_id
        The module the page shows (``?module=<id>``), or ``None`` on the index
        page. Templates see it as ``.module_id``.
    shared_id
        The id shared by the pages of one dashboard window (``?shared_id=``).
        Templates see it as ``.shared_id``.
    """

    def __init__(
        self, app: App, request: Request, module_id: str | None, shared_id: str
    ) -> None:
        self.app = app
        self.request = request
        self.module_id = module_id
        self.shared_id = shared_id
        self._bootstrap = False
        self._dependencies: list[HTMLDependency] = []
        # The variables of the templates being rendered, innermost last
        self._frames: list[dict[str, object]] = []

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

    def include_view(
        self, file: str, _env: Mapping[str, object] | None = None, **variables: object
    ) -> TagList:
        """``views/<file>``, rendered with the variables of the template that
        calls it, as R's ``shidashi::include_view()`` does.

        ``_env`` (R's ``.env``, as in ``.env = list(error = ...)``) replaces
        those variables. Named arguments are added to them; R ignores them.
        """
        if not (self.app.templates.root / "views" / file).is_file():
            raise FileNotFoundError(f"Cannot find views/{file}")
        if _env is not None:
            scope = dict(_env)
        else:
            scope = dict(self._frames[-1]) if self._frames else {}
        scope.update(variables)
        html, deps = self.app.templates.render(f"views/{file}", scope, self)
        return TagList(HTML(html), *deps)

    def bslib_dependency(self) -> str:
        """Put Bootstrap 5 on the page, as py-shiny's page functions do.

        Returns an empty string (R: bslib_dependency()).
        """
        self._bootstrap = True
        return ""

    def adminlte_sidebar(self, shared_id: str | None = None) -> TagList:
        """The sidebar menu that modules.yaml describes; its links carry
        ``shared_id`` (by default the page's) (R: adminlte_sidebar())."""
        shared_id = self.shared_id if shared_id is None else shared_id
        entries = sidebar_entries(read_settings(self.app.root), shared_id)
        rendered: list[Tag | TagList] = []
        for entry in entries:
            if isinstance(entry, Divider):
                rendered.append(tags.li(tags.span(entry.name), class_="nav-header nav-divider"))
            elif isinstance(entry, MenuItem):
                rendered.append(self._menu_item(entry))
            else:
                rendered.append(
                    self.include_view(
                        "menu-item-dropdown.html",
                        text=entry.name,
                        icon=as_icon(entry.icon, "nav-icon fas"),
                        badge=as_badge(entry.badge),
                        active=entry.open,
                        sub_items=TagList(*[self._menu_item(item) for item in entry.items]),
                    )
                )
        return TagList(*rendered)

    def _menu_item(self, item: MenuItem) -> TagList:
        return self.include_view(
            "menu-item.html",
            text=item.label,
            href=item.href,
            icon=as_icon(item.icon, "nav-icon fas"),
            badge=as_badge(item.badge),
            active=False,
            target="_blank",
            module=item.module_id,
        )

    def ns(self, id: str | None = None) -> str:
        """R's ``ns()``: ``"<module_id>-<id>"`` on a module page, and the module
        id without ``id``. On the index page, ``id`` itself."""
        return "-".join(part for part in (self.module_id, id) if part is not None)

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
