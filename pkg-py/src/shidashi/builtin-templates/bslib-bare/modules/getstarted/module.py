"""Get Started: install shidashi, create a dashboard and run it."""

from shiny import Inputs, Outputs, Session, module, ui

import shidashi
from shidashi.ui import html_highlight_code


def _prerequisite() -> ui.Tag:
    return ui.column(
        7,
        ui.h2("Pre-requisite for this tutorial", class_="shidashi-anchor"),
        ui.p("shidashi needs Python 3.11 or newer. Install it with:"),
        html_highlight_code("pip install shidashi", language="bash", hover="overflow-auto"),
        ui.p(
            "The plots and tables of the example pages (Cards, Widgets, Demo) use "
            "matplotlib and pandas. Install them with shidashi's ",
            ui.tags.code("demo"),
            " extra:",
        ),
        html_highlight_code('pip install "shidashi[demo]"', language="bash", hover="overflow-auto"),
        ui.tags.small("* Click the code to copy it."),
    )


def _use_template() -> ui.Tag:
    return ui.column(
        12,
        ui.h2("Start with a default template", class_="shidashi-anchor"),
        ui.p("Copy this dashboard into a new folder, ", ui.code("mydashboard"), ":"),
        html_highlight_code(
            "shidashi create mydashboard", language="bash", hover="overflow-auto"
        ),
        ui.p(
            "The folder holds the app (",
            ui.code("app.py"),
            "), the pages (",
            ui.code("index.html"),
            " and ",
            ui.code("views/"),
            "), the sidebar menu (",
            ui.code("modules.yaml"),
            ") and one folder per module in ",
            ui.code("modules/"),
            ". The File Structure page explains them.",
        ),
    )


def _run() -> ui.Tag:
    return ui.column(
        12,
        ui.h2("Run the dashboard", class_="shidashi-anchor"),
        ui.p("Start the app in the dashboard's folder:"),
        html_highlight_code(
            """
            cd mydashboard
            shiny run --reload app.py
            """,
            language="bash",
            hover="overflow-auto",
        ),
        ui.p(
            "or from anywhere, with ",
            ui.code("python -m shidashi run mydashboard"),
            ". With ",
            ui.code("--reload"),
            ", the app restarts when you save a file, and open pages reload.",
        ),
    )


@module.ui
def module_ui() -> ui.TagList:
    return ui.TagList(
        ui.row(_prerequisite()),
        ui.hr(),
        ui.row(_use_template()),
        ui.hr(),
        ui.row(_run()),
    )


@module.server
def module_server(input: Inputs, output: Outputs, session: Session) -> None:
    shidashi.enable_comments(session=session)
