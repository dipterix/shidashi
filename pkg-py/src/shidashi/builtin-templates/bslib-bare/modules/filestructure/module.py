"""File Structure: the files of a shidashi dashboard and what each one does."""

from shiny import Inputs, Outputs, Session, module, ui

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
<body class="{{ view.guess_body_class(view.body_class()) }}">
<nav class="{{ view.nav_class() | join(' ') }}">
  <a class="nav-link fw-semibold">{{ view.module_title() }}</a>
</nav>
<div class="container-fluid py-3">
  {{ view.module_ui() }}
</div>
{{ view.module_drawer() }}
{{ view.back_top_button("rocket") }}
{{ view.include("footer.html") }}
</body>
"""

SERVER_CODE = """
from shiny import module, reactive, render


@module.server
def module_server(input, output, session):
    # Runs once for each open page of the module: state made here is per page
    clicks = reactive.value(0)

    @reactive.effect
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
    pass
