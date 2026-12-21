"""Cards: cards, their tools and badges, card tab-sets, and controlling them
from server code (R: modules/card/)."""

import random
import statistics
import string

from htmltools import TagChild, TagList
from shiny import Inputs, Outputs, Session, module, reactive, render, ui

import shidashi
from shidashi.ui import as_icon

from .basic import ui_card_basic
from .card2 import ui_card2
from .card_badge import ui_card_badge
from .card_set import ui_card_set
from .card_tools import ui_card_tools
from .demo_card import ui_card_controls


def _section(title: str, description: TagChild, content: TagChild, anchor: bool = True) -> ui.Tag:
    return ui.div(
        ui.div(
            ui.h3(title, class_="shidashi-anchor" if anchor else None),
            description,
            class_="col-sm-12",
        ),
        content,
        class_="row",
    )


@module.ui
def module_ui() -> TagList:
    return TagList(
        _section(
            "Card (Basic)",
            ui.p(
                "The cards can be used to include inputs, output results. This template "
                "comes with various themes to choose."
            ),
            ui_card_basic(),
        ),
        ui.hr(),
        _section(
            "Card (with tools/badges)",
            ui.p("You can add tool buttons, badges to any card"),
            ui_card_tools(),
        ),
        ui.hr(),
        _section(
            'Card with "B"-Side',
            ui.p(
                'A card with "Back" side can be used to tune the output-specific parameters. '
                "Click on the ",
                ui.tags.button(
                    ui.tags.i(class_="fas fa-ellipsis-v"), class_="btn btn-secondary btn-sm"
                ),
                " icon to explore!",
            ),
            ui_card2(),
        ),
        ui.hr(),
        _section("Sets of Cards", ui.p("When there are simply too many cards..."), ui_card_set()),
        ui.hr(),
        _section(
            "Card Badges",
            ui.p(
                "Use ",
                ui.tags.code("card_badge()"),
                " to place a badge in the card header that can be updated dynamically at "
                "runtime from the server via ",
                ui.tags.code("set_card_badge()"),
                ".",
            ),
            ui_card_badge(),
        ),
        ui.hr(),
        _section(
            "Server-side Control",
            ui.p("Python functions that can control the cards."),
            ui_card_controls(),
            anchor=False,
        ),
    )


@module.server
def module_server(input: Inputs, output: Outputs, session: Session) -> None:
    shidashi.enable_comments(session=session)

    @shidashi.effect
    @reactive.event(input.card_tool_modal)
    def show_alert() -> None:
        ui.modal_show(ui.modal("Click to dismiss", title="Alert", easy_close=True))

    @render.plot
    def card_defaulttool_plot() -> object:
        from matplotlib.figure import Figure

        rng = random.Random(20)
        values = [rng.gauss(0, 1) for _ in range(20)]
        fig = Figure()
        ax = fig.subplots()
        ax.scatter(range(1, 21), values, facecolors="none", edgecolors="black")
        ax.set(xlabel="Index", ylabel="Value")
        return fig

    @render.plot
    def card_tool_plot() -> object:
        from matplotlib.figure import Figure

        # each click on the shuffle button draws a new sample
        rng = random.Random(input.card_tool_rerun())
        fig = Figure()
        ax = fig.subplots()
        ax.hist([rng.gauss(0, 1) for _ in range(1000)], color="lightgray", edgecolor="black")
        ax.set(title="Histogram of a normal sample", xlabel="Value", ylabel="Frequency")
        return fig

    @render.plot
    def card2_plot() -> object:
        from matplotlib.figure import Figure

        npoints = input.card2_plot_npts()
        title = input.card2_plot_title() or "Normal Q-Q Plot"
        rng = random.Random(npoints)
        sample = sorted(rng.gauss(0, 1) for _ in range(npoints))
        normal = statistics.NormalDist()
        quantiles = [normal.inv_cdf((i + 0.5) / npoints) for i in range(npoints)]
        fig = Figure()
        ax = fig.subplots()
        ax.scatter(quantiles, sample, facecolors="none", edgecolors="black")
        ax.axline((0, 0), slope=1, color="darkorange", linestyle="--")
        ax.set(title=title, xlabel="Theoretical Quantiles", ylabel="Sample Quantiles")
        return fig

    @shidashi.effect
    @reactive.event(input.add_card)
    def add_card() -> None:
        if input.add_card() % 2:
            shidashi.card_tabset_insert(
                "card_tabset_expand_demo",
                "More...",
                ui.h4("A hidden playground!"),
                ui.hr(),
                ui.p(
                    "You can use `card_tabset_insert` to ",
                    "insert cards to the cardset. ",
                    "However, if you try to insert a card ",
                    "whose title has already existed, ",
                    "a notification will pop up to warn you.",
                ),
                ui.p("Now, try to click on the kiwi-bird (", as_icon("kiwi-bird"), ") again."),
                active=True,
            )
        else:
            shidashi.card_tabset_remove("card_tabset_expand_demo", "More...")

    @shidashi.effect
    @reactive.event(input.switch_tab_a)
    def switch_tab_a() -> None:
        shidashi.card_tabset_activate("card_control_1", "Tab A")

    @shidashi.effect
    @reactive.event(input.add_tab_a)
    def add_tab_a() -> None:
        shidashi.card_tabset_insert(
            "card_control_1",
            random.choice(string.ascii_uppercase),
            ui.tags.code("shidashi.card_tabset_insert(...)"),
        )

    @shidashi.effect
    @reactive.event(input.card_control_2_open)
    def open_side() -> None:
        shidashi.card2_open("card_control_2")

    @shidashi.effect
    @reactive.event(input.card_control_2_close)
    def close_side() -> None:
        shidashi.card2_close("card_control_2")

    @shidashi.effect
    @reactive.event(input.card_control_2_toggle)
    def toggle_side() -> None:
        shidashi.card2_toggle("card_control_2")

    @shidashi.effect
    @reactive.event(input.card_control_3_collapse)
    def collapse_card() -> None:
        shidashi.card_operate("card_control_3", method="collapse")

    @shidashi.effect
    @reactive.event(input.card_control_3_expand)
    def expand_card() -> None:
        shidashi.card_operate("card_control_3", method="expand")

    @shidashi.effect
    @reactive.event(input.card_control_3_maximize)
    def maximize_card() -> None:
        shidashi.card_operate("card_control_3", method="maximize")

    @shidashi.effect
    @reactive.event(input.card_control_3_minimize)
    def minimize_card() -> None:
        shidashi.card_operate("card_control_3", method="minimize")

    # --- card_badge demo ---

    @shidashi.effect
    @reactive.event(input.badge_set_refresh)
    def badge_set_refresh() -> None:
        shidashi.set_card_badge(
            id="badge_status_demo",
            text="Refresh needed",
            add_class="bg-yellow",
            remove_class="bg-success",
        )

    @shidashi.effect
    @reactive.event(input.badge_set_ready)
    def badge_set_ready() -> None:
        shidashi.set_card_badge(
            id="badge_status_demo",
            text="Up-to-date",
            add_class="bg-success",
            remove_class="bg-yellow",
        )

    @shidashi.effect
    @reactive.event(input.badge_enable_recalculate)
    def enable_recalculate() -> None:
        shidashi.enable_recalculate_badge()

    @shidashi.effect
    @reactive.event(input.badge_disable_recalculate)
    def disable_recalculate() -> None:
        shidashi.disable_recalculate_badge()

    # the recalculate badge fires the event "run_analysis" when clicked
    @shidashi.effect
    @reactive.event(lambda: shidashi.get_event("run_analysis"))
    def run_analysis() -> None:
        shidashi.show_notification("Run-analysis flag triggered")
        shidashi.disable_recalculate_badge()
