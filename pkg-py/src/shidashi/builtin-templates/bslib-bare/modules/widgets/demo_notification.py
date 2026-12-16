"""Notification: toasts from server code (R: R/demo-notification.R)."""

import asyncio

from htmltools import Tag
from shiny import Inputs, Outputs, Session, reactive, render, ui

import shidashi
from shidashi.ui import output_progress


def ui_notification() -> Tag:
    return ui.column(
        6,
        ui.input_action_button("notif_1", "Default notification", width="auto"),
        ui.input_action_button("notif_2", "autohide=False", width="auto"),
        ui.input_action_button("notif_3", "With title, subtitle, and icon", width="auto"),
        ui.input_action_button("notif_4", "With different types", width="auto"),
        ui.input_action_button("notif_5", "Notification that does not close", width="auto"),
        ui.input_action_button("notif_6", "With shiny components", width="auto"),
        ui.input_action_button("notif_7", "With progress bar", width="auto"),
        ui.input_action_button("notif_8", "Clear notifications", width="auto"),
    )


def server_notification(input: Inputs, output: Outputs, session: Session) -> None:
    @shidashi.effect
    @reactive.event(input.notif_1)
    def notif_1() -> None:
        shidashi.show_notification(
            "This is a default notification. It automatically hides itself after "
            "5 seconds, or you can close it via `x` button."
        )

    @shidashi.effect
    @reactive.event(input.notif_2)
    def notif_2() -> None:
        shidashi.show_notification(
            "This notification does not automatically hide itself", autohide=False
        )

    @shidashi.effect
    @reactive.event(input.notif_3)
    def notif_3() -> None:
        shidashi.show_notification(
            "This notification has title and subtitle",
            autohide=False,
            title="Hi there!",
            subtitle="Welcome!",
            icon="kiwi-bird",
        )

    @shidashi.effect
    @reactive.event(input.notif_4)
    def notif_4() -> None:
        shidashi.show_notification(
            "This validation process has finished. You are welcome to proceed.",
            autohide=False,
            title="Success!",
            subtitle="type='success'",
            type="success",
        )
        shidashi.show_notification(
            "Here are some information.",
            autohide=False,
            title="Information",
            subtitle="type='info'",
            type="info",
        )
        shidashi.show_notification(
            "Here are some information.",
            autohide=False,
            title="Attention!",
            subtitle="type='warning'",
            type="warning",
        )
        shidashi.show_notification(
            "Here are some information.",
            autohide=False,
            title="Error!",
            subtitle="type='danger'",
            type="danger",
        )

    @shidashi.effect
    @reactive.event(input.notif_5)
    def notif_5() -> None:
        shidashi.show_notification(
            "This notification cannot be closed. It does not automatically disappear. "
            "You have to call `shidashi.clear_notifications()` to remove it.",
            close=False,
            autohide=False,
            title="Running...",
            type="info",
        )

    @render.plot
    def notif_6_out() -> object:
        from matplotlib.figure import Figure

        fig = Figure()
        ax = fig.subplots()
        ax.scatter(range(1, 11), range(1, 11), facecolors="none", edgecolors=input.notif_6_inp())
        ax.set(xlabel="Index", ylabel="Value")
        return fig

    @shidashi.effect
    @reactive.event(input.notif_6)
    def notif_6() -> None:
        # ids in server code get the module's prefix too
        shidashi.show_notification(
            ui.div(
                ui.input_select(
                    "notif_6_inp", "Choose a color?", choices=["red", "blue", "green", "yellow"]
                ),
                ui.output_plot("notif_6_out", height="300px"),
            ),
            autohide=False,
            title="Shiny inputs & outputs",
        )

    @shidashi.effect
    @reactive.event(input.notif_7)
    async def notif_7() -> None:
        shidashi.show_notification(
            ui.div(
                "The wavelet might take a while to run. Grab a cup of coffee and wait.",
                output_progress("notif_7_prg"),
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
                # waiting with asyncio leaves the other pages responsive
                await asyncio.sleep(0.5)
                progress.inc(detail=f"Channel {i}")
        finally:
            shidashi.clear_notifications(class_="notif_7_autoclose")

    @shidashi.effect
    @reactive.event(input.notif_8)
    def notif_8() -> None:
        shidashi.clear_notifications()
