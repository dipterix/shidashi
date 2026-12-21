"""Info box: boxes for figures, task progress and short notes
(R: R/demo-info-box.R).

Each example is a function that makes one box; the button at its top right
copies the function's code.
"""

import asyncio

from htmltools import TagList
from shiny import Inputs, Outputs, Session, reactive, ui
from shiny.types import SafeException

import shidashi
from shidashi.ui import info_box, output_progress

from .helpers import infobox_with_code


def message_box() -> TagList:
    return info_box("Message", icon=None)


def likes_box() -> TagList:
    return info_box(
        ui.span("Likes", class_="info-box-text"),
        ui.span("20,331", class_="info-box-number"),
        icon=None,
    )


def ui_info_box_basic() -> TagList:
    return TagList(
        ui.column(3, infobox_with_code(message_box)),
        ui.column(3, infobox_with_code(likes_box)),
    )


def configurations_box() -> TagList:
    return info_box(
        ui.span("Configurations", class_="info-box-text"),
        ui.span("With icon", class_="info-box-number"),
        icon="cogs",
    )


def colored_icon_box() -> TagList:
    return info_box(
        ui.span("Likes", class_="info-box-text"),
        ui.span("Colored icon", class_="info-box-number"),
        icon="thumbs-up",
        class_icon="bg-green",
    )


def calendars_box() -> TagList:
    return info_box(
        ui.span("Calendars", class_="info-box-text"),
        ui.span("4 items", class_="info-box-number"),
        icon="calendar-alt",
        class_="bg-yellow",
        class_icon=None,
    )


def colored_box() -> TagList:
    return info_box(
        ui.span("Yes!", class_="info-box-text"),
        ui.span("Colored differently", class_="info-box-number"),
        icon="star",
        class_="bg-yellow",
    )


def progress_box() -> TagList:
    return info_box(
        ui.span(
            "Progress | ",
            ui.input_action_link("infobox_make_progress", "Keep clicking me"),
            " | ",
            ui.input_action_link("infobox_make_progress_alt", "Alternative process"),
            class_="info-box-text",
        ),
        output_progress("infobox_progress"),
        icon="sync",
    )


def ui_info_box_advanced() -> TagList:
    return TagList(
        ui.column(3, infobox_with_code(configurations_box)),
        ui.column(3, infobox_with_code(colored_icon_box)),
        ui.column(3, infobox_with_code(calendars_box)),
        ui.column(3, infobox_with_code(colored_box)),
        ui.column(8, infobox_with_code(progress_box)),
    )


def server_info_box(input: Inputs, output: Outputs, session: Session) -> None:
    @shidashi.render_progress
    def infobox_progress() -> dict[str, object]:
        value = input.infobox_make_progress() % 5
        if value == 2:
            # a SafeException's message shows in the output
            raise SafeException("Click again")
        return {"value": value / 4 * 100, "description": f"Progress {value} of 4"}

    @shidashi.effect
    @reactive.event(input.infobox_make_progress_alt)
    async def infobox_alternative() -> None:
        progress = shidashi.shiny_progress(
            "Alternative Procedure", max=10, output_id="infobox_progress"
        )
        for i in range(1, 11):
            progress.inc(f"Step {i}")
            await asyncio.sleep(1)
