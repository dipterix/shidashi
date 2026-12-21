"""Card Badges: badges in card headers that server code changes (R:
R/card-badge.R). The buttons are handled in module.py."""

from htmltools import TagList
from shiny import ui

from shidashi.ui import card, card_badge, card_recalculate_badge, html_highlight_code

STATIC_CODE = """
card(
    "My Card",
    tools=[
        card_badge("Ready", class_="bg-success shidashi-output-status"),
    ],
)
"""

DYNAMIC_CODE = """
# Use id to target a single badge (it gets the module prefix)
shidashi.set_card_badge(
    id="badge_status_demo",
    text="Refresh needed",
    add_class="bg-yellow",
    remove_class="bg-success",
)

# Use a class to target all badges with that class
shidashi.set_card_badge(
    class_="shidashi-output-status",
    text="Up-to-date",
    add_class="bg-success",
    remove_class="bg-yellow",
)
"""

RECALCULATE_CODE = """
# Mark output as stale
shidashi.enable_recalculate_badge()

# Mark output as up-to-date
shidashi.disable_recalculate_badge()
"""


def _button(id: str, label: str, class_: str) -> ui.Tag:
    return ui.input_action_button(id, label, class_=f"{class_} btn-sm w-100 mb-2")


def ui_card_badge() -> TagList:
    return TagList(
        # --- 1. Static badge in card header ---
        ui.column(
            4,
            card(
                "Static Badge",
                ui.div(
                    ui.p(
                        ui.tags.code("card_badge()"),
                        " places a badge in the card header. ",
                        "It is more flexible than ",
                        ui.tags.code("as_badge()"),
                        " because it can be updated from the server at runtime.",
                    ),
                    html_highlight_code(STATIC_CODE, hover="overflow-auto"),
                    class_="p-3",
                ),
                class_body="no-padding",
                tools=[card_badge("Ready", class_="bg-success shidashi-output-status")],
            ),
        ),
        # --- 2. Dynamic badge updated from the server ---
        ui.column(
            4,
            card(
                "Dynamic Badge",
                ui.div(
                    ui.p(
                        "Use ",
                        ui.tags.code("set_card_badge()"),
                        " on the server to change the badge text, add, or remove CSS"
                        " classes dynamically.",
                    ),
                    ui.row(
                        ui.column(6, _button("badge_set_refresh", "Need Refresh", "btn-warning")),
                        ui.column(6, _button("badge_set_ready", "Up-to-date", "btn-success")),
                    ),
                    html_highlight_code(DYNAMIC_CODE, hover="overflow-auto"),
                    class_="p-3",
                ),
                class_body="no-padding",
                tools=[
                    card_badge(
                        "Up-to-date",
                        class_="bg-success shidashi-output-status",
                        id="badge_status_demo",
                    )
                ],
            ),
        ),
        # --- 3. Recalculate badge convenience helpers ---
        ui.column(
            4,
            card(
                "Recalculate Badge",
                ui.div(
                    ui.p(
                        ui.tags.code("card_recalculate_badge()"),
                        " is a pre-styled badge that acts as a button to trigger re-run. ",
                        "Use ",
                        ui.tags.code("enable_recalculate_badge()"),
                        " / ",
                        ui.tags.code("disable_recalculate_badge()"),
                        " to flip it on/off from the server.",
                    ),
                    ui.row(
                        ui.column(6, _button("badge_enable_recalculate", "Enable", "btn-warning")),
                        ui.column(
                            6, _button("badge_disable_recalculate", "Disable", "btn-success")
                        ),
                    ),
                    html_highlight_code(RECALCULATE_CODE, hover="overflow-auto"),
                    class_="p-3",
                ),
                class_body="no-padding",
                tools=[card_recalculate_badge()],
            ),
        ),
    )
