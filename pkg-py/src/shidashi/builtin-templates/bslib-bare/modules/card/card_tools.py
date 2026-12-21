"""Card (with tools/badges): badges and tool buttons in card headers (R:
R/card-tools.R). The plots and the alert are made in module.py."""

from htmltools import TagChild, TagList
from shiny import ui

from shidashi.ui import as_badge, as_icon, card, card_tool, html_highlight_code

from .helpers import card_with_code

ALERT_CODE = """
@shidashi.effect
@reactive.event(input.card_tool_modal)
def show_alert():
    ui.modal_show(
        ui.modal("Click to dismiss", title="Alert", easy_close=True)
    )
"""


def badges_card(footer: TagChild = None) -> TagList:
    return card(
        "Badges",
        ui.div(
            ui.p(
                "Add badges to the top-right corner. ",
                'Use "|" to indicate the badge classes; ',
                'for example: "badge-info", "badge-warning"...',
            ),
            ui.hr(),
            ui.p("Use `resizable=True` to make card resizable."),
            class_="padding-20",
        ),
        class_body="height-300",
        resizable=True,
        tools=[as_badge("New|badge-info"), as_badge("3|badge-warning")],
        footer=footer,
    )


def default_tools_card(footer: TagChild = None) -> TagList:
    return card(
        "Default Tools",
        ui.output_plot("card_defaulttool_plot", height="100%"),
        class_body="height-300",
        resizable=True,
        tools=[
            card_tool(widget="link", href="https://github.com/dipterix"),
            card_tool(widget="collapse"),
            card_tool(widget="maximize"),
        ],
        footer=footer,
    )


def custom_tools_card(footer: TagChild = None) -> TagList:
    return card(
        "Custom Tools",
        "Click the bell icon (",
        as_icon("bell"),
        ") at the top-right corner to show a pop-up alert",
        ui.br(),
        "The reaction requires a server-side effect. ",
        'Go to "module.py" and add to module_server():',
        html_highlight_code(ALERT_CODE, hover="overflow-auto"),
        class_body="min-height-300",
        tools=[
            card_tool(id="card_tool_modal", widget="custom", title="Show alert", icon="bell"),
        ],
        footer=footer,
    )


def collapsed_card(footer: TagChild = None) -> TagList:
    return card(
        "Collapsed",
        ui.p(
            "Click the shuffle (",
            as_icon("random"),
            ") button.",
            style="padding: 10px; margin: 0;",
        ),
        ui.output_plot("card_tool_plot", height="254px"),
        start_collapsed=True,
        class_body="height-300 no-padding",
        tools=[
            as_badge("30 messages |badge-primary"),
            card_tool(id="card_tool_rerun", widget="custom", title="Re-run", icon="random"),
            card_tool(widget="collapse", start_collapsed=True),
        ],
        footer=footer,
    )


def ui_card_tools() -> TagList:
    return TagList(
        ui.column(2, card_with_code(badges_card)),
        ui.column(3, card_with_code(default_tools_card)),
        ui.column(4, card_with_code(custom_tools_card)),
        ui.column(3, card_with_code(collapsed_card)),
    )
