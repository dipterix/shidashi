"""Widgets: notifications, progress bars, info and flip boxes, accordions,
and more (R: modules/widgets/)."""

from htmltools import TagList
from shiny import Inputs, Outputs, Session, module, ui

import shidashi

from .demo_accordion import server_accordion, ui_accordion
from .demo_flip_box import server_flip_box, ui_flip_box, ui_flip_card
from .demo_info_box import server_info_box, ui_info_box_advanced, ui_info_box_basic
from .demo_new_features import server_new_features, ui_new_features
from .demo_notification import server_notification, ui_notification
from .demo_progress import server_progress, ui_progress


@module.ui
def module_ui() -> TagList:
    return TagList(
        ui.h3("Notification"),
        ui.p(
            "The notification system supports flexible configurations. Try ",
            ui.tags.code("help(shidashi.show_notification)", class_="inline-all"),
            " for more details.",
        ),
        ui.div(ui_notification(), class_="row"),
        ui.hr(),
        ui.h3("Progress Bar"),
        ui.p(
            "Besides native shiny progress bars, we have the new ",
            ui.tags.code("shidashi.ui.output_progress()", class_="inline-all"),
            " allowing your progress bar to be at any desired location.",
        ),
        ui.div(ui_progress(), class_="row"),
        ui.hr(),
        ui.h3("Info box"),
        ui.p(
            "The info box can be used to display statistical snippets, "
            "track task progress, or show simple documentations."
        ),
        ui.div(ui_info_box_basic(), class_="row"),
        ui.hr(),
        ui.h3("Info box (advanced)"),
        ui.div(ui_info_box_advanced(), class_="row"),
        ui.hr(),
        ui.h3("Flip box"),
        ui.div(
            ui.div(
                ui.p(
                    "Flip box provides a box that has two sides. "
                    "There are three ways to trigger the flip box:"
                ),
                ui.tags.ul(
                    ui.tags.li(
                        ui.tags.code('active_on="click"', class_="inline-all"),
                        ": the boxes flip when clicking both the front side and the back side.",
                    ),
                    ui.tags.li(
                        ui.tags.code('active_on="click-front"', class_="inline-all"),
                        ": the boxes flip only when clicking the front side and you have to "
                        "manually flip them back by calling ",
                        ui.tags.code('shidashi.flip("widget id")', class_="inline-all"),
                        " in Python.",
                    ),
                    ui.tags.li(
                        ui.tags.code('active_on="manual"', class_="inline-all"),
                        ": the boxes flip manually via ",
                        ui.tags.code('shidashi.flip("widget id")', class_="inline-all"),
                        " in Python.",
                    ),
                ),
                ui.p("Here are examples of flip-boxes containing info-boxes."),
                ui.div(*ui_flip_box(), class_="row"),
                class_="col-sm-6",
            ),
            ui.div(
                ui.p(
                    "The flip box can be used within card body, with ",
                    ui.tags.code('card_tool(widget="flip")'),
                ),
                ui.div(ui_flip_card(), class_="row"),
                class_="col-sm-6",
            ),
            class_="row",
        ),
        ui.hr(),
        ui.h3("Accordion"),
        ui_accordion(),
        ui.hr(),
        ui.h3("New Features (v0.3)"),
        ui.p("Drawer, header control, URL opener, current module info, and resize handles."),
        ui.div(ui_new_features(), class_="row"),
        ui.hr(),
    )


@module.server
def module_server(input: Inputs, output: Outputs, session: Session) -> None:
    shidashi.enable_comments(session=session)
    server_notification(input, output, session)
    server_progress(input, output, session)
    server_info_box(input, output, session)
    server_flip_box(input, output, session)
    server_accordion(input, output, session)
    server_new_features(input, output, session)
