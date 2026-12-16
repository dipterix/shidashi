"""Shows an example card with a button that copies its code (R: R/aaa.R)."""

import inspect
import textwrap
from collections.abc import Callable

from htmltools import TagChild, TagList

from shidashi.ui import output_clipboard


def card_with_code(example: Callable[[TagChild], TagList]) -> TagList:
    """The card that ``example(footer)`` makes, with a button in its footer
    that copies the source of ``example`` (R: ``card_with_code()``)."""
    code = textwrap.dedent(inspect.getsource(example))
    return example(output_clipboard(clip_text=code, class_="float-end", as_card_tool=True))
