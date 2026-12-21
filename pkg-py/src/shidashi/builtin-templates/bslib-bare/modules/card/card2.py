"""Card with "B"-Side: a card whose second side holds the plot's settings
(R: R/card2.R). The plot is made in module.py."""

import inspect
import textwrap

from htmltools import TagList
from shiny import ui

from shidashi.ui import card2, card_tabset, card_tool, html_highlight_code

SERVER_CODE = """
@render.plot
def card2_plot():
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
"""


def card2_example() -> TagList:
    return card2(
        "Card2 Example",
        ui.output_plot("card2_plot", height="100%"),
        ui.row(
            ui.column(6, ui.input_text("card2_plot_title", "Plot title")),
            ui.column(
                6,
                ui.input_slider("card2_plot_npts", "# of points", min=1, max=100, value=10, step=1),
            ),
        ),
        class_body="height-300",
        tools=[
            card_tool(widget="link", href="https://github.com/dipterix"),
            card_tool(widget="refresh"),
            card_tool(widget="collapse"),
            card_tool(widget="maximize"),
        ],
    )


def ui_card2() -> TagList:
    return TagList(
        ui.column(4, card2_example()),
        ui.column(
            8,
            card_tabset(
                ui.row(
                    ui.column(
                        12,
                        html_highlight_code(
                            textwrap.dedent(inspect.getsource(card2_example)),
                            hover="overflow-auto",
                        ),
                    )
                ),
                ui.row(ui.column(12, html_highlight_code(SERVER_CODE, hover="overflow-auto"))),
                names=["UI code", "module.py"],
                id="card2_code_cardset",
                class_body="height-300 overflow-y-auto",
            ),
        ),
    )
