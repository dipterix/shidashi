"""Flip box: boxes with two sides (R: R/demo-flip-box.R)."""

import asyncio
import math
import random

from htmltools import HTML, Tag
from shiny import Inputs, Outputs, Session, reactive, render, ui

import shidashi
from shidashi.ui import card, card_tool, flip_box, info_box

from .data import SPECIES, iris
from .helpers import infobox_with_code


def double_click_flip_box() -> Tag:
    return flip_box(
        front=info_box(ui.p("This is the front side. Double-click me"), icon="bookmark"),
        back=info_box(ui.p("This is the back side. Double-click me to toggle back."), icon=None),
    )


def manual_flip_box() -> Tag:
    return flip_box(
        active_on="manual",
        id="flip_demo_3",
        front=info_box(
            ui.p("This is the front side. Click this button"),
            ui.input_action_button("flip_btn_1", "Flip"),
            icon="arrow-right",
        ),
        back=info_box(
            ui.p("This is the back side. Click this button"),
            ui.input_action_button("flip_btn_2", "Flip again"),
            icon="arrow-left",
        ),
    )


def click_front_flip_box() -> Tag:
    return flip_box(
        active_on="click-front",
        id="flip_demo_2",
        front=info_box(ui.p("This is the front side. Double-click me"), icon="th"),
        back=info_box(
            ui.output_plot("flip_box_plot"),
            ui.p(
                "Click this button and a progress will run. ",
                "Once the progress finishes, the box will flip back.",
            ),
            ui.input_action_button("show_progress", "Show Progress"),
            icon=None,
        ),
    )


def ui_flip_box() -> list[Tag]:
    return [
        ui.column(12, infobox_with_code(double_click_flip_box)),
        ui.column(12, infobox_with_code(manual_flip_box)),
        ui.column(12, infobox_with_code(click_front_flip_box)),
    ]


def ui_flip_card() -> Tag:
    return ui.column(
        12,
        card(
            "Card with flip box",
            flip_box(
                front=ui.div(
                    ui.p(
                        "While you can still flip the box by double-clicking, ",
                        "alternatively, clicking the 'flip' icon in the tool bar also "
                        "flips the box.",
                        class_="padding-20",
                    ),
                    ui.output_plot("flip_card_plot"),
                ),
                back=ui.div(
                    ui.p("The data used to generate the figure"),
                    ui.output_ui("flip_card_table"),
                    class_="padding-20",
                ),
            ),
            class_body="no-padding",
            tools=card_tool(widget="flip"),
        ),
    )


def server_flip_box(input: Inputs, output: Outputs, session: Session) -> None:
    @render.plot
    def flip_box_plot() -> object:
        from matplotlib.figure import Figure

        rng = random.Random(100)
        response = [rng.gauss(10 * math.sin(2 * i / 99), 1) for i in range(100)]
        fig = Figure()
        ax = fig.subplots()
        ax.scatter(range(1, 101), response, color="black", s=12)
        ax.set(xlabel="Index", ylabel="Response")
        return fig

    @shidashi.effect
    @reactive.event(input.show_progress)
    async def show_progress() -> None:
        # the progress closes at the end of the "with" block
        with shidashi.shiny_progress("Running algorithms", max=10) as progress:
            for i in range(1, 11):
                progress.inc(f"Running part {i}")
                await asyncio.sleep(0.1)
        shidashi.flip("flip_demo_2")

    @shidashi.effect
    @reactive.event(input.flip_btn_1)
    def flip_front() -> None:
        shidashi.flip("flip_demo_3")

    @shidashi.effect
    @reactive.event(input.flip_btn_2)
    def flip_back() -> None:
        shidashi.flip("flip_demo_3")

    @render.plot
    def flip_card_plot() -> object:
        from matplotlib.figure import Figure

        columns, species = iris()
        x, y = columns["Sepal.Length"], columns["Sepal.Width"]
        fig = Figure()
        ax = fig.subplots()
        # R's palette() colors 1 to 3
        for name, color in zip(SPECIES, ("black", "#DF536B", "#61D04F"), strict=True):
            keep = [i for i, s in enumerate(species) if s == name]
            ax.scatter([x[i] for i in keep], [y[i] for i in keep], color=color, s=12)
        ax.set(xlabel="Sepal.Length", ylabel="Sepal.Width")
        return fig

    # two decimals, as R's renderTable() shows doubles
    # (render.ui: render.table() makes the same html but also needs Jinja2)
    @render.ui
    def flip_card_table() -> HTML:
        import pandas as pd

        columns, species = iris()
        return HTML(
            pd.DataFrame({**columns, "Species": species}).to_html(
                index=False,
                classes="table shiny-table w-auto",
                border=0,
                float_format="{:.2f}".format,
            )
        )
