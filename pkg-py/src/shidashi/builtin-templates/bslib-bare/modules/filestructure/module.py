"""File Structure: the files of a shidashi dashboard and what each one does."""

from shiny import Inputs, Outputs, Session, module, ui

import shidashi
from shidashi.ui import html_highlight_code

APP_TREE = """
mydashboard/
|-- app.py                the App: page settings (AppView) and the server
|-- index.html            the dashboard: navbar, sidebar and tabs
|-- modules.yaml          the sidebar menu
|-- views/                pieces of pages
|   |-- header.html       the scripts and styles of every page
|   |-- footer.html
|   |-- module-ui.html    the frame of module pages
|   |-- menu-item.html    sidebar links (and menu-item-dropdown.html)
|   |-- card.html         markup of components (and card2.html, info-box.html, ...)
|   `-- 404.html          error pages (and 500.html)
|-- modules/
|   |-- __init__.py
|   `-- <module_id>/
|       |-- __init__.py
|       |-- module.py         module_ui() and module_server()
|       `-- module-ui.html    optional: the module's own frame
`-- www/                  static files, served at /
"""

MODULE_CODE = """
from shiny import module, render, ui


@module.ui
def module_ui():
    # Input and output ids get the module's prefix: "n" becomes "<module_id>-n"
    return ui.TagList(
        ui.h2("Sales", class_="shidashi-anchor"),
        ui.input_slider("n", "Rows", min=1, max=100, value=10),
        ui.output_text("summary"),
    )


@module.server
def module_server(input, output, session):
    @render.text
    def summary():
        return f"Showing {input.n()} rows"
"""

FRAME_CODE = """
<body class="{{ shidashi::guess_body_class(body_class()) }}">
<nav class="{{ paste(nav_class(), collapse = ' ') }}">
  <a class="nav-link fw-semibold">{{ module_title() }}</a>
</nav>
<div class="container-fluid py-3">
  {{ module_ui() }}
</div>
{{ shidashi::module_drawer() }}
{{ shidashi::back_top_button("rocket") }}
{{ shidashi::include_view("footer.html") }}
</body>
"""

SYNTAX_CODE = """
<!-- A name is a template variable, or else a method of the page's view:
     page_title() calls view.page_title() (AppView in app.py) -->
<title>{{ page_title() }}</title>

<!-- shidashi::f() calls view.f() too. The view sees this template's
     variables: .request, .shared_id and .module_id -->
{{ shidashi::include_view("header.html") }}

<!-- R's functions, if/else, <-, local() and %in% -->
<body class="{{ paste(body_class(), collapse = ' ') }}">
<nav class="{{ ifelse('dark-mode' %in% sidebar_class(), 'dark', 'light') }}">
{{ local({ logo <- page_logo('normal'); if (is.null(logo)) '' else logo }) }}
"""

SERVER_CODE = """
import shidashi
from shiny import module, reactive, render


@module.server
def module_server(input, output, session):
    # Runs once for each open page of the module: state made here is per page
    clicks = reactive.value(0)

    # @reactive.effect that shows an error as a notification, where
    # py-shiny would close the page's session
    @shidashi.effect
    @reactive.event(input.add)
    def _():
        clicks.set(clicks() + 1)

    @render.text
    def count():
        return f"Clicked {clicks()} times"
"""

MODULES_YAML = """
divider:
  Extras:
    order: 50          # shown before the first module whose order is >= 50

groups:
  Reports:
    icon: "chart-bar"
    order: 20
    open: true

modules:
  getstarted:
    order: 1
    icon: "rocket"
    label: "Get Started"
  sales:
    group: "Reports"   # sorted inside the group by its own order
    order: 1
    icon: "table"
    label: "Sales"
    badge: "New|bg-success"
  draft:
    hidden: true       # has a page, but no sidebar link
"""


def _section(title: str, text: str, code: str, language: str) -> ui.Tag:
    return ui.div(
        ui.h2(title, class_="shidashi-anchor"),
        ui.p(text),
        html_highlight_code(code, language=language, hover="overflow-auto"),
    )


@module.ui
def module_ui() -> ui.TagList:
    return ui.TagList(
        _section(
            "Application structure",
            "A dashboard is one folder. shidashi create makes it from this template.",
            APP_TREE,
            "text",
        ),
        ui.hr(),
        _section(
            "Module structure",
            "Each module is a folder in modules/ whose module.py has a py-shiny"
            " module: module_ui() makes the page content, module_server() runs"
            " for each open page.",
            MODULE_CODE,
            "python",
        ),
        ui.hr(),
        _section(
            "Module frame",
            "Module pages are views/module-ui.html with the module's UI inside."
            " A module that needs another frame has its own"
            " modules/<module_id>/module-ui.html; the Error 500 module has one.",
            FRAME_CODE,
            "html",
        ),
        ui.hr(),
        _section(
            "Template syntax",
            "Blocks in {{ }} are R, so the R package runs the same files. A name"
            " is a template variable, else a method of the page's view"
            " (page_title() calls view.page_title()), else one of these R"
            " functions: paste, paste0, ifelse, is.null, nzchar, length, HTML,"
            " get0, local, c, list, combine_class, headContent. Text is escaped;"
            " HTML() and tags are not. Other R, such as function, loops or [,"
            " stops the page with an error that names the file and the line:"
            " write a method in AppView instead and call it from the template.",
            SYNTAX_CODE,
            "html",
        ),
        ui.hr(),
        _section(
            "Server pattern",
            "Keep a page's state in module_server: each open page gets its own.",
            SERVER_CODE,
            "python",
        ),
        ui.hr(),
        _section(
            "modules.yaml",
            "The sidebar lists the modules in modules.yaml, sorted by order,"
            " with groups and dividers.",
            MODULES_YAML,
            "yaml",
        ),
    )


@module.server
def module_server(input: Inputs, output: Outputs, session: Session) -> None:
    shidashi.enable_comments(session=session)
