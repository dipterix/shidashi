"""Demo: a dashboard of info boxes, cards, plots and tables that follow the
page's theme (R: modules/demo/).

The plots need matplotlib and the tables pandas: ``pip install "shidashi[demo]"``.
The tables show pandas' ``DataFrame.to_html()`` with ``render.ui``. That is the
html ``render.table()`` makes, but ``render.table()`` also needs Jinja2, which
the extra does not install.
"""

from __future__ import annotations

import asyncio
import colorsys
import random
import string
from collections import Counter
from typing import TYPE_CHECKING, cast

from htmltools import HTML, Tag, TagList
from shiny import Inputs, Outputs, Session, module, reactive, render, ui

import shidashi
from shidashi.ui import output_progress

from .data import MONTHS, SALES_TABLE, SPECIES, air_passengers, iris
from .demo_ui import ui_demo_details, ui_demo_monthly, ui_demo_summary

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.collections import PolyCollection
    from matplotlib.figure import Figure

NO_ANALYSIS = "Please press the refresh button on the top-right tool bar"


@module.ui
def module_ui() -> TagList:
    return TagList(ui_demo_summary(), ui_demo_monthly(), ui_demo_details())


def _themed_figure(theme: dict[str, str]) -> tuple[Figure, Axes]:
    """A figure in the colors of the page's theme, without a grid or a box
    (R: ``generate_ggtheme()``)."""
    from matplotlib.figure import Figure

    background, foreground = theme["background"], theme["foreground"]
    fig = Figure(facecolor=background, layout="tight")
    ax = fig.subplots()
    ax.set_facecolor(background)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color(foreground)
    ax.tick_params(colors=foreground)
    ax.title.set_color(foreground)
    ax.xaxis.label.set_color(foreground)
    ax.yaxis.label.set_color(foreground)
    return fig, ax


def _hint(message: str) -> Tag:
    """A message in the grey of shiny's validation errors, as R's
    ``validate(need(...))`` shows them; py-shiny's output errors are red."""
    return ui.div(message, class_="shiny-output-error-validation")


def _hues(n: int) -> list[tuple[float, float, float]]:
    """``n`` colors around the color wheel, as ggplot2 picks them."""
    return [colorsys.hls_to_rgb((15 + 360 * i / n) / 360 % 1, 0.65, 0.65) for i in range(n)]


@module.server
def module_server(input: Inputs, output: Outputs, session: Session) -> None:
    shidashi.enable_comments(session=session)
    # the generated analysis: group names and values
    analysis: reactive.value[tuple[list[str], list[float]] | None] = reactive.value(None)

    @render.plot
    def sales_report() -> object:
        theme = shidashi.get_theme()
        fig, ax = _themed_figure(theme)
        y = air_passengers()
        x = [1 + 11 * i / (len(y) - 1) for i in range(len(y))]
        ax.plot(x, y, color=theme["foreground"], linewidth=1)
        ax.set(title="Sales (1 year)", xlabel="Time")
        ax.set_xticks(range(1, 13), MONTHS)
        ax.set_yticks([100, 350, 600])
        return fig

    # two decimals, as R's renderTable() shows doubles
    @render.ui
    def sales_table() -> HTML:
        import pandas as pd

        return HTML(
            pd.DataFrame(SALES_TABLE).to_html(
                index=False,
                classes="table shiny-table table-hover table-sm w-100",
                border=0,
                float_format="{:.2f}".format,
            )
        )

    # two decimals, as R's renderTable() shows doubles
    @render.ui
    def iris_plot_data() -> HTML:
        import pandas as pd

        columns, species = iris()
        data = pd.DataFrame({**columns, "Species": species})
        selected = data["Petal.Width"] > input.iris_threshold()
        return HTML(
            data.loc[selected, ["Petal.Length", "Petal.Width", "Species"]].to_html(
                index=False,
                classes="table shiny-table table-striped table-sm w-100",
                border=0,
                float_format="{:.2f}".format,
            )
        )

    @reactive.calc
    def iris_selected() -> list[int]:
        """The flowers whose Petal.Width is over the threshold."""
        columns, _ = iris()
        return [i for i, w in enumerate(columns["Petal.Width"]) if w > input.iris_threshold()]

    @render.ui
    def iris_plot_hint() -> Tag | None:
        return None if iris_selected() else _hint("No data point selected")

    @render.plot
    def iris_plot() -> object:
        keep = iris_selected()
        if not keep:
            return None  # iris_plot_hint says why
        columns, species = iris()
        theme = shidashi.get_theme()
        fig, ax = _themed_figure(theme)
        x, y = columns["Sepal.Length"], columns["Petal.Length"]
        for name, color in zip(SPECIES, _hues(len(SPECIES)), strict=True):
            points = [i for i in keep if species[i] == name]
            if points:
                ax.scatter([x[i] for i in points], [y[i] for i in points], color=color, s=12, label=name)
        # rugs along both axes
        rug = {"color": "steelblue", "alpha": 0.1, "markersize": 10, "markeredgewidth": 1.5}
        ax.plot([x[i] for i in keep], [0] * len(keep), "|", transform=ax.get_xaxis_transform(), **rug)
        ax.plot([0] * len(keep), [y[i] for i in keep], "_", transform=ax.get_yaxis_transform(), **rug)
        ax.set(xlabel="Sepal.Length", ylabel="Petal.Length")
        legend = ax.legend(
            title="Species", frameon=False, loc="center left", bbox_to_anchor=(1, 0.5),
            labelcolor=theme["foreground"],
        )
        legend.get_title().set_color(theme["foreground"])
        return fig

    async def run_analysis() -> None:
        shidashi.show_notification(
            output_progress("data_gen_pro", description="Loading data...", size="xs", class_="bg-yellow"),
            title="Generating analysis...",
            subtitle="This might take a while",
            class_="bg-primary",
            close=False,
            autohide=False,
        )
        try:
            progress = shidashi.shiny_progress("", max=10, output_id="data_gen_pro")
            for i in range(1, 11):
                progress.inc(f"step {i}", message="Analyze data" if i > 5 else "Loading data")
                await asyncio.sleep(0.2)
            rng = random.Random()
            letters = [rng.choice(string.ascii_uppercase) for _ in range(20000)]
            names = ["A"] * 500 + ["B"] * 1000 + ["C"] * 20 + ["D"] * 100 + letters
            values = [
                *(rng.gauss(10, 5) for _ in range(500)),
                *(rng.gauss(13, 1) for _ in range(500)),
                *(rng.gauss(18, 1) for _ in range(500)),
                *(rng.gauss(25, 4) for _ in range(20)),
                *(rng.gauss(12, 1) for _ in range(100)),
                *(rng.gauss(15, 30) for _ in range(20000)),
            ]
            analysis.set((names, values))
        finally:
            shidashi.clear_notifications()

    @shidashi.effect
    @reactive.event(input.refresh)
    async def refresh() -> None:
        await run_analysis()

    @render.ui
    def distibution_hint() -> Tag | None:
        return _hint(NO_ANALYSIS) if analysis() is None else None

    @render.plot
    def distibution_plot() -> object:
        data = analysis()
        if data is None:
            return None  # distibution_hint says why
        groups: dict[str, list[float]] = {}
        for name, value in zip(*data, strict=True):
            groups.setdefault(name, []).append(value)
        names = sorted(groups)
        samples = [groups[name] for name in names]
        positions = list(range(1, len(names) + 1))
        theme = shidashi.get_theme()
        fig, ax = _themed_figure(theme)
        violins = ax.violinplot(samples, positions, widths=1, showextrema=False)
        # a list of collections, though matplotlib's types say one collection
        bodies = cast("list[PolyCollection]", violins["bodies"])
        for body, color in zip(bodies, _hues(len(names)), strict=True):
            body.set_facecolor(color)
            body.set_edgecolor(theme["foreground"])
            body.set_alpha(1)
        ax.boxplot(
            samples, positions=positions, widths=0.1, showfliers=False,
            boxprops={"color": "grey"}, whiskerprops={"color": "grey"},
            capprops={"color": "grey"}, medianprops={"color": "grey"},
        )
        rng = random.Random(0)
        ax.scatter(
            [p + rng.uniform(-0.1, 0.1) for p, sample in zip(positions, samples, strict=True) for _ in sample],
            [value for sample in samples for value in sample],
            s=0.1, alpha=0.2, color=theme["foreground"],
        )
        ax.set_xticks(positions, [f"{name}\nn={len(groups[name])}" for name in names])
        ax.spines["left"].set_visible(False)
        return fig

    @render.ui
    def summary_hint() -> Tag | None:
        return _hint(NO_ANALYSIS) if analysis() is None else None

    @render.ui
    def summary_table() -> HTML | None:
        import pandas as pd

        data = analysis()
        if data is None:
            return None  # summary_hint says why
        counts = Counter(data[0])
        names = sorted(counts)
        summary = pd.DataFrame({"name": names, "num": [counts[name] for name in names]})
        return HTML(summary.to_html(index=False, classes="table shiny-table w-100", border=0))
