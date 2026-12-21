"""Shows an example widget with a button that copies its code (R: R/aaa.R)."""

import inspect
import textwrap
from collections.abc import Callable

from htmltools import Tag, TagChild
from shiny import ui

from shidashi.ui import output_clipboard


def infobox_with_code(example: Callable[[], TagChild]) -> Tag:
    """The widget that ``example()`` makes, with a button at its top right
    that copies the source of ``example`` (R: ``infobox_with_code()``)."""
    code = textwrap.dedent(inspect.getsource(example))
    return ui.div(
        ui.span(
            output_clipboard(clip_text=code, as_card_tool=True, message="Copy to clipboard"),
            class_="position-absolute padding-bottom-5 bg-gray",
            style="right: 0; z-index: 100;",
        ),
        example(),
        class_="fill-width position-relative",
    )
