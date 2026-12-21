"""New Features: the drawer, opening URLs, the current module, and resize
handles (R: R/demo-new-features.R)."""

import pprint
import statistics

from htmltools import TagList
from shiny import Inputs, Outputs, Session, reactive, render, ui

import shidashi
from shidashi.ui import as_icon, card, card_tool, html_highlight_code

from .data import cars


def ui_new_features() -> TagList:
    return TagList(
        # --- Module info ---
        ui.column(
            12,
            ui.h4("Current Module Info", class_="shidashi-anchor"),
            ui.p(
                ui.tags.code("shidashi.current_module()"),
                " returns a dict with ",
                ui.tags.code("id"),
                ", ",
                ui.tags.code("label"),
                ", ",
                ui.tags.code("group"),
                ", ",
                ui.tags.code("icon"),
                ", ",
                ui.tags.code("badge"),
                ", and ",
                ui.tags.code("url"),
                " for the module that is currently running.",
                class_="inline-all",
            ),
            ui.output_code("current_module_info"),
        ),
        # --- Drawer ---
        ui.column(
            6,
            card(
                "Drawer",
                ui.div(
                    ui.p(
                        "Open a right-side panel (drawer) from Python. ",
                        "You can also click the ",
                        as_icon("cog"),
                        " icon in the navbar. ",
                        "Works from within modules (cross-iframe).",
                        class_="inline-all",
                    ),
                    html_highlight_code(
                        """
                        shidashi.drawer_open()
                        shidashi.drawer_close()
                        shidashi.drawer_toggle()
                        """,
                        hover="overflow-auto",
                    ),
                ),
                class_body="min-height-200",
                footer=ui.row(
                    ui.column(
                        4,
                        ui.input_action_button(
                            "drawer_open", "Open", class_="btn-primary btn-sm w-100 mb-2"
                        ),
                    ),
                    ui.column(
                        4,
                        ui.input_action_button(
                            "drawer_close", "Close", class_="btn-danger btn-sm w-100 mb-2"
                        ),
                    ),
                    ui.column(
                        4,
                        ui.input_action_button(
                            "drawer_toggle", "Toggle", class_="btn-secondary btn-sm w-100 mb-2"
                        ),
                    ),
                ),
            ),
        ),
        # --- open_url ---
        ui.column(
            6,
            card(
                "Open URL",
                ui.div(
                    ui.p(
                        "Open a URL in the browser from Python. ",
                        "Accepts any valid URL.",
                        class_="inline-all",
                    ),
                    html_highlight_code(
                        'shidashi.open_url("https://github.com/dipterix/shidashi")',
                        hover="overflow-auto",
                    ),
                ),
                class_body="min-height-200",
                footer=ui.row(
                    ui.column(
                        6,
                        ui.input_action_button(
                            "open_url_github", "GitHub Page", class_="btn-info btn-sm w-100 mb-2"
                        ),
                    ),
                    ui.column(
                        6,
                        ui.input_action_button(
                            "open_url_pypi",
                            "PyPI Link",
                            class_="btn-outline-secondary btn-sm w-100 mb-2",
                        ),
                    ),
                ),
            ),
        ),
        # --- Resizable card demo ---
        ui.column(
            6,
            card(
                "Resize Handles",
                ui.div(
                    ui.p(
                        "Add ",
                        ui.tags.code('class_body="resize-vertical"'),
                        " to make the card body vertically resizable. ",
                        "Drag the bottom handle to resize.",
                        class_="inline-all",
                    ),
                    html_highlight_code(
                        """
                        card(
                            "Resizable Card",
                            ui.output_plot("plot", height="100%"),
                            class_body="height-300 resize-vertical",
                        )
                        """,
                        hover="overflow-auto",
                    ),
                    ui.output_plot("resize_demo_plot", height="120px"),
                ),
                class_body="height-300 resize-vertical",
                tools=card_tool(widget="maximize"),
            ),
        ),
        # --- Horizontal resize panel ---
        ui.column(
            6,
            card(
                "Horizontal Resize (split pane)",
                ui.div(
                    ui.div(
                        ui.p("Left pane"),
                        ui.p("Drag the divider to resize."),
                        style="flex:1; padding: 0.5rem; overflow:auto;",
                    ),
                    ui.div(class_="resize-horizontal"),
                    ui.div(
                        ui.p("Right pane"),
                        ui.p("Add class ", ui.tags.code("resize-horizontal"), " to a divider element."),
                        ui.output_plot("resize_demo_plot2", height="120px", width="100%"),
                        style="flex:1; padding: 0.5rem; overflow:auto;",
                    ),
                    style="display:flex;height:100%;",
                ),
                class_body="height-300",
                tools=card_tool(widget="maximize"),
            ),
        ),
    )


def _cars_plot() -> object:
    from matplotlib.figure import Figure

    speed, dist = cars()
    fit = statistics.linear_regression(speed, dist)
    fig = Figure(layout="tight")
    ax = fig.subplots()
    ax.scatter(speed, dist, color="steelblue", s=12)
    ax.axline((0, fit.intercept), slope=fit.slope, color="tomato", linewidth=2)
    ax.set_title("Resize me!", fontsize="small")
    ax.tick_params(labelsize="x-small")
    return fig


def server_new_features(input: Inputs, output: Outputs, session: Session) -> None:
    @render.code
    def current_module_info() -> str:
        return pprint.pformat(shidashi.current_module(), sort_dicts=False)

    @shidashi.effect
    @reactive.event(input.drawer_open)
    def drawer_open() -> None:
        shidashi.drawer_open()

    @shidashi.effect
    @reactive.event(input.drawer_close)
    def drawer_close() -> None:
        shidashi.drawer_close()

    @shidashi.effect
    @reactive.event(input.drawer_toggle)
    def drawer_toggle() -> None:
        shidashi.drawer_toggle()

    @shidashi.effect
    @reactive.event(input.open_url_github)
    def open_url_github() -> None:
        shidashi.open_url("https://github.com/dipterix/shidashi")

    @shidashi.effect
    @reactive.event(input.open_url_pypi)
    def open_url_pypi() -> None:
        shidashi.open_url("https://pypi.org/project/shidashi/")

    @render.plot
    def resize_demo_plot() -> object:
        return _cars_plot()

    @render.plot
    def resize_demo_plot2() -> object:
        return _cars_plot()
