"""The Demo page's rows (R: R/demo-ui.R)."""

import datetime

from htmltools import Tag, TagChild, TagList
from shiny import ui

from shidashi.ui import (
    as_badge,
    as_icon,
    card,
    card2,
    card_tabset,
    card_tool,
    flip_box,
    info_box,
    output_progress,
)


def ui_demo_summary() -> Tag:
    return ui.row(
        ui.column(
            3,
            info_box(
                ui.span("Memory Usage", class_="info-box-text"),
                ui.span("324 MB", class_="info-box-number"),
                icon="cog",
            ),
        ),
        ui.column(
            3,
            info_box(
                ui.span("Likes", class_="info-box-text"),
                ui.span("12,320", class_="info-box-number"),
                icon="thumbs-up",
                class_icon="bg-red",
            ),
        ),
        ui.column(
            3,
            info_box(
                ui.span("Sales", class_="info-box-text"),
                ui.span("1,829", class_="info-box-number"),
                icon="shopping-cart",
                class_icon="bg-success",
            ),
        ),
        ui.column(
            3,
            info_box(
                ui.span("Users", class_="info-box-text"),
                ui.span("1,290", class_="info-box-number"),
                icon="users",
                class_icon="bg-yellow",
            ),
        ),
    )


def _description(change: str, text_class: str, icon: str, header: str, text: str, border: bool) -> Tag:
    return ui.div(
        ui.span(as_icon(icon), change, class_=f"description-percentage {text_class}"),
        ui.h5(header, class_="description-header"),
        ui.span(text, class_="description-text"),
        class_="description-block border-right" if border else "description-block",
    )


def _goal(id: str, label: str, count: str, value: float, class_: str = "bg-primary") -> TagChild:
    return output_progress(
        id, label, ui.span(count, class_="float-end"), description="", class_=class_, value=value
    )


def ui_demo_monthly() -> Tag:
    return ui.row(
        ui.column(
            9,
            ui.div("Sales Report", class_="shidashi-anchor max-height-0 visibility-none"),
            card(
                "Sales Report",
                flip_box(
                    front=ui.output_plot("sales_report", height="100%"),
                    back=ui.output_table("sales_table"),
                    class_="fill",
                ),
                class_body="height-300",
                resizable=True,
                tools=TagList(
                    as_badge(f"{datetime.date.today()}|bg-primary"),
                    card_tool(widget="flip", title="See details"),
                    card_tool(widget="collapse"),
                    card_tool(widget="link", href="https://github.com/dipterix/shidashi"),
                    card_tool(widget="maximize"),
                ),
                footer=ui.row(
                    ui.column(
                        4,
                        _description("17%", "text-success", "caret-up", "$35,210.43", "TOTAL REVENUE", True),
                    ),
                    ui.column(
                        4,
                        _description("0%", "text-warning", "caret-left", "$10,390.90", "TOTAL COST", True),
                    ),
                    ui.column(
                        4,
                        _description("10%", "text-success", "caret-up", "$14,123.90", "TOTAL PROFIT", False),
                    ),
                ),
            ),
        ),
        ui.column(
            3,
            card(
                "Goal Completion",
                ui.column(
                    12,
                    ui.h6("Goal Completion", class_="text-center"),
                    _goal("sales_report_prog1", "Add Products to Cart", "123/150", 123 / 150 * 100),
                    _goal("sales_report_prog2", "Complete Purchase", "310/400", 310 / 400 * 100, "bg-red"),
                    _goal("sales_report_prog3", "Visit Premium Page", "480/800", 480 / 800 * 100, "bg-success"),
                    _goal("sales_report_prog4", "Inquiries", "250/500", 250 / 500 * 100, "bg-yellow"),
                ),
                class_body="height-300",
                tools=card_tool(widget="collapse"),
                footer=ui.row(
                    ui.column(
                        12,
                        _description("30%", "text-danger", "caret-down", "1163", "GOAL COMPLETIONS", False),
                    )
                ),
            ),
        ),
    )


def ui_demo_details() -> Tag:
    return ui.row(
        ui.column(
            4,
            card2(
                "Scatter plot",
                flip_box(
                    front=ui.div(
                        ui.output_ui("iris_plot_hint"),
                        ui.output_plot("iris_plot", height="100%"),
                        class_="fill-width height-450 min-height-450 resize-vertical",
                    ),
                    back=ui.output_table("iris_plot_data"),
                ),
                ui.div(
                    ui.input_slider(
                        "iris_threshold", "Threshold by Petal.Width", min=0, max=3, value=0, step=0.1
                    ),
                    class_="padding-top-50",
                ),
                class_body="no-padding",
            ),
        ),
        ui.column(
            8,
            ui.div("Analysis", class_="shidashi-anchor max-height-0 visibility-none"),
            card_tabset(
                ui.div(
                    ui.output_ui("distibution_hint"),
                    ui.output_plot("distibution_plot", height="100%"),
                    class_="fill position-absolute",
                ),
                ui.div(
                    ui.output_ui("summary_hint"),
                    ui.output_table("summary_table"),
                    class_="fill position-absolute overflow-auto",
                ),
                names=["Histogram", "Summary"],
                title="Analysis",
                class_body="fill flex-container no-padding min-height-450",
                tools=TagList(
                    card_tool(widget="custom", icon="sync", id="refresh", title="Generate analysis"),
                    card_tool(widget="maximize"),
                ),
            ),
        ),
    )
