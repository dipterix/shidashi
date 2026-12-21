"""Progress Bar: progress bars anywhere on the page (R: R/demo-progress.R)."""

import asyncio

from htmltools import Tag
from shiny import Inputs, Outputs, Session, reactive, ui

import shidashi
from shidashi.ui import card, output_progress


def ui_progress() -> Tag:
    return ui.column(
        12,
        card(
            "Different styles of progress",
            ui.row(
                ui.column(
                    6,
                    output_progress(
                        "prog_1", description='class_="bg-primary" (default)', value=40
                    ),
                    output_progress(
                        "prog_2", description='class_="bg-info"', class_="bg-info", value=100
                    ),
                    output_progress(
                        "prog_3", description='class_="bg-success"', class_="bg-success", value=80
                    ),
                    output_progress(
                        "prog_4", description='class_="bg-warning"', class_="bg-warning", value=70
                    ),
                    output_progress(
                        "prog_5", description='class_="bg-danger"', class_="bg-danger", value=50
                    ),
                ),
                ui.column(
                    6,
                    ui.p(
                        ui.span(
                            "There are two ways of changing the progress. ",
                            "The first approach is via ",
                            ui.tags.code("@shidashi.render_progress"),
                            " method:",
                            ui.input_action_link("prog_btn1", "click me!"),
                            class_="inline-all",
                        )
                    ),
                    ui.p(
                        ui.span(
                            "The second choice is to use ",
                            ui.tags.code("shidashi.shiny_progress()"),
                            " function with output id:",
                            ui.input_action_link("prog_btn2", "click me!"),
                            class_="inline-all",
                        )
                    ),
                    ui.p(
                        "Here's an example of embedding progress bar in the notification.",
                        ui.input_action_button("prog_btn3", "Click me!"),
                    ),
                ),
            ),
        ),
    )


def server_progress(input: Inputs, output: Outputs, session: Session) -> None:
    count = 0

    @shidashi.render_progress
    def prog_1() -> dict[str, object]:
        nonlocal count
        input.prog_btn1()
        count = 0 if count + 10 > 100 else count + 10
        return {"value": count, "description": f"Progress: {count}%"}

    @shidashi.effect
    @reactive.event(input.prog_btn2)
    async def prog_btn2() -> None:
        progress = shidashi.shiny_progress("Method 2", max=10, output_id="prog_1")
        for i in range(1, 11):
            progress.inc(f"step - {i}")
            await asyncio.sleep(0.3)

    @shidashi.effect
    @reactive.event(input.prog_btn3)
    async def prog_btn3() -> None:
        shidashi.show_notification(
            ui.div(
                "The wavelet might take a while to run. Grab a cup of coffee and wait.",
                output_progress("notif_7_prg", class_="bg-success"),
            ),
            autohide=False,
            title="Brewing",
            icon="coffee",
            close=False,
            class_="notif_7_autoclose",
        )
        try:
            progress = shidashi.shiny_progress("Running", max=10, output_id="notif_7_prg")
            for i in range(1, 11):
                await asyncio.sleep(0.5)
                progress.inc(detail=f"Channel {i}")
        finally:
            shidashi.clear_notifications(class_="notif_7_autoclose")
