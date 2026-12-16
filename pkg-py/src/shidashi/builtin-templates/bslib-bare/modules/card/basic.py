"""Card (Basic): cards in the colors of the theme (R: R/basic.R).

Each example is a function that makes one card; the button in its footer
copies the function's code.
"""

from htmltools import TagChild, TagList
from shiny import ui

from shidashi.ui import card

from .helpers import card_with_code


def basic_card(footer: TagChild = None) -> TagList:
    return card("Basic Card Example", "Card body", footer=footer)


def primary_card_1(footer: TagChild = None) -> TagList:
    return card(
        "Primary Card Example 1",
        'class_="card-outline card-primary"',
        class_="card-outline card-primary",
        footer=footer,
    )


def primary_card_2(footer: TagChild = None) -> TagList:
    return card(
        "Primary Card Example 2",
        'class_="card-primary"',
        class_="card-primary",
        footer=footer,
    )


def primary_card_3(footer: TagChild = None) -> TagList:
    return card(
        "Primary Card Example 3",
        'class_="bg-primary"',
        class_="bg-primary",
        footer=footer,
    )


def secondary_card(footer: TagChild = None) -> TagList:
    return card(
        "Secondary Card",
        'class_="card-secondary"',
        class_="card-secondary",
        footer=footer,
    )


def success_card(footer: TagChild = None) -> TagList:
    return card("Success Card", 'class_="card-success"', class_="card-success", footer=footer)


def info_card(footer: TagChild = None) -> TagList:
    return card("Info Card", 'class_="card-info"', class_="card-info", footer=footer)


def warning_card(footer: TagChild = None) -> TagList:
    return card("Warning Card", 'class_="card-warning"', class_="card-warning", footer=footer)


def danger_card(footer: TagChild = None) -> TagList:
    return card("Danger Card", 'class_="card-danger"', class_="card-danger", footer=footer)


def dark_card(footer: TagChild = None) -> TagList:
    return card("Dark Card", 'class_="card-dark"', class_="card-dark", footer=footer)


def light_card(footer: TagChild = None) -> TagList:
    return card("Light Card", 'class_="card-light"', class_="card-light", footer=footer)


def ui_card_basic() -> TagList:
    examples = [
        basic_card,
        primary_card_1,
        primary_card_2,
        primary_card_3,
        secondary_card,
        success_card,
        info_card,
        warning_card,
        danger_card,
        dark_card,
        light_card,
    ]
    return TagList(*(ui.column(3, card_with_code(example)) for example in examples))
