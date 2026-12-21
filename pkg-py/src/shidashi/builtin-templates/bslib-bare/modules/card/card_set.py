"""Sets of Cards: cards with tabs, and tabs added from server code (R:
R/card-set.R). The kiwi-bird button is handled in module.py."""

from htmltools import TagList
from shiny import ui

from shidashi.ui import (
    as_badge,
    card_tabset,
    card_tool,
    flex_container,
    flex_item,
    html_highlight_code,
)

TABSET_CODE = """
card_tabset(
    ui.p("Tab content 1"),
    ui.p("Tab content 2"),
    names=["Tab 1", "Tab 2"],
    title="House of cards",
)
"""

TOOLS_CODE = """
card_tabset(
    ui.p("Tab content 1"),
    names=["Tab 1"],
    title="Cardset with Tools",
    class_body="height-500",
    tools=[
        as_badge("New|badge-success"),
        card_tool(widget="collapse"),
        card_tool(widget="maximize"),
    ],
)
"""

EXPAND_CODE = """
card_tabset(
    ui.p("..."),
    names=["module.py"],
    id="card_tabset_expand_demo",
    title="Cardset with Tools",
    class_body="height-500",
    tools=[
        card_tool(id="add_card", widget="custom", icon="kiwi-bird"),
    ],
)
"""

EXPAND_SERVER_CODE = """
@shidashi.effect
@reactive.event(input.add_card)
def add_card():
    if input.add_card() % 2:
        shidashi.card_tabset_insert(
            "card_tabset_expand_demo", "More...", ui.p("...")
        )
    else:
        shidashi.card_tabset_remove("card_tabset_expand_demo", "More...")
"""


def _code(text: str, class_: str = "padding-5 margin-5") -> ui.Tag:
    return html_highlight_code(text, class_=class_, hover="overflow-auto")


def ui_card_set() -> TagList:
    return TagList(
        ui.column(
            4,
            card_tabset(
                flex_container(
                    flex_item(
                        ui.p(
                            "Give the tab titles in `names`, one per tab;"
                            " the tabs' content comes first."
                        ),
                        _code(TABSET_CODE),
                        class_="fill-height",
                    ),
                    direction="column",
                ),
                ui.p("Tab content 1"),
                ui.p("Tab content 2"),
                names=["Code", "Tab 1", "Tab 2"],
                id="card_tabset_demo",
                title="House of cards",
                class_body="height-450",
            ),
        ),
        ui.column(
            4,
            card_tabset(
                flex_container(
                    flex_item(_code(TOOLS_CODE), class_="fill-height"),
                    direction="column",
                ),
                ui.p("Tab content 1"),
                names=["Code", "Tab 1"],
                id="card_tabset_tools_demo",
                title="With Tools",
                class_body="height-450",
                tools=[
                    as_badge("New|badge-success"),
                    card_tool(widget="collapse"),
                    card_tool(widget="maximize"),
                ],
            ),
        ),
        ui.column(
            4,
            card_tabset(
                flex_container(
                    flex_item(
                        ui.p("Click on the button to add a new tab!"),
                        _code(EXPAND_CODE),
                        class_="fill-height",
                    ),
                    direction="column",
                ),
                flex_container(
                    flex_item(
                        ui.p("An effect listens to click event on `add_card`."),
                        _code(EXPAND_SERVER_CODE),
                        class_="fill-height",
                    ),
                    direction="column",
                ),
                names=["Code", "module.py"],
                id="card_tabset_expand_demo",
                title="Self Expand",
                class_body="height-450",
                tools=[card_tool(id="add_card", widget="custom", icon="kiwi-bird")],
            ),
        ),
    )
