"""Server-side Control: cards, tab-sets and card2s operated from server code
(R: R/demo-card.R; R's R/card-controls.R defines the same function and is
loaded first, so R shows this one). The buttons are handled in module.py."""

from htmltools import TagList
from shiny import ui

from shidashi.ui import card, card2, card_tabset


def verbatim(code: str) -> ui.Tag:
    """Code that copies itself when clicked."""
    return ui.tags.code(
        code,
        class_="clipboard-btn shidashi-clipboard-output",
        data_clipboard_text=code,
        role="button",
        title="Click to copy!",
    )


def ui_card_controls() -> TagList:
    return TagList(
        ui.column(
            4,
            card(
                "Card Expand",
                ui.div(
                    ui.p(
                        "Use ",
                        verbatim("shidashi.card_operate(...)"),
                        " to collapse, expand, maximize, or minimize",
                        ui.tags.code("card"),
                        ", ",
                        ui.tags.code("card2"),
                        ", ",
                        ui.tags.code("card_tabset"),
                        ". Even without card tools.",
                        class_="inline-all",
                    )
                ),
                id="card_control_3",
                class_foot="display-block-force",
                footer=TagList(
                    ui.row(
                        ui.column(6, ui.input_action_button("card_control_3_collapse", "Collapse")),
                        ui.column(6, ui.input_action_button("card_control_3_expand", "Expand")),
                    ),
                    ui.div(class_="space-vertical-5"),
                    ui.row(
                        ui.column(6, ui.input_action_button("card_control_3_maximize", "Maximize")),
                        ui.column(6, ui.input_action_button("card_control_3_minimize", "Minimize")),
                    ),
                ),
            ),
        ),
        ui.column(
            4,
            card_tabset(
                ui.div(
                    ui.p(
                        "To activate a tab, use ",
                        verbatim("shidashi.card_tabset_activate(...)"),
                        ". ",
                        "For example, ",
                        verbatim('shidashi.card_tabset_activate("card_control_1", "Tab A")'),
                        class_="inline-all",
                    )
                ),
                ui.div(
                    ui.p(
                        "By specifying ",
                        ui.span(ui.tags.code('active="Tab B"')),
                        ", this tab is activated by default.",
                        class_="inline-all",
                    )
                ),
                names=["Tab A", "Tab B"],
                id="card_control_1",
                title="Cardset",
                active="Tab B",
                class_body="padding-20 min-height-100",
                footer=ui.row(
                    ui.column(6, ui.input_action_button("switch_tab_a", "Switch to Tab A")),
                    ui.column(6, ui.input_action_button("add_tab_a", "New Tab")),
                ),
            ),
        ),
        ui.column(
            4,
            card2(
                "Card2",
                ui.div(
                    ui.p(
                        "use ",
                        verbatim("shidashi.card2_open(...)"),
                        ", ",
                        verbatim("shidashi.card2_close(...)"),
                        ", ",
                        verbatim("shidashi.card2_toggle(...)"),
                        " to control the B-side from Python.",
                        class_="inline-all",
                    ),
                    class_="padding-20",
                ),
                ui.p("Card - side B"),
                id="card_control_2",
                class_body="min-height-100",
                footer=ui.row(
                    ui.column(4, ui.input_action_button("card_control_2_open", "Open B-side")),
                    ui.column(4, ui.input_action_button("card_control_2_close", "Close B-side")),
                    ui.column(4, ui.input_action_button("card_control_2_toggle", "Toggle B-side")),
                ),
            ),
        ),
    )
