"""Accordion: a list of collapsible cards (R: R/demo-accordion.R)."""

from htmltools import Tag, TagList
from shiny import Inputs, Outputs, Session, reactive, ui

import shidashi
from shidashi.ui import accordion, accordion_item, as_badge


def ui_accordion() -> Tag:
    return ui.row(
        ui.column(
            6,
            accordion(
                accordion_item(
                    "Step 1",
                    "An accordion is a list of collapsible cards. ",
                    "If you expand one of them, the other cards will collapse",
                    footer=ui.input_action_link("accordion_next", "Next step"),
                    collapsed=False,
                ),
                accordion_item(
                    TagList("Step 2", as_badge("New|badge-danger")),
                    ui.input_text("input_2", "Input 2"),
                    footer=ui.input_action_button("accordion_close", "OK, collapse this item"),
                    item_id="accordion_step_2",
                    collapsed=True,
                ),
                id="this_accordion",
            ),
        ),
        ui.column(6),
    )


def server_accordion(input: Inputs, output: Outputs, session: Session) -> None:
    @shidashi.effect
    @reactive.event(input.accordion_next)
    def accordion_next() -> None:
        shidashi.accordion_operate("this_accordion", item_id="accordion_step_2", method="expand")

    @shidashi.effect
    @reactive.event(input.accordion_close)
    def accordion_close() -> None:
        shidashi.accordion_operate(
            "this_accordion", item_id="accordion_step_2", method="collapse"
        )
