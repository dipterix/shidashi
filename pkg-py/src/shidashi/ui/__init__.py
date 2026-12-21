"""Components for shidashi dashboards."""

from .._comments import use_comments
from ._boxes import AccordionItem, accordion, accordion_item, flip_box, info_box
from ._card import (
    card,
    card2,
    card_badge,
    card_recalculate_badge,
    card_tabset,
    card_tool,
)
from ._clipboard import output_clipboard
from ._code import html_highlight_code
from ._icons import as_badge, as_icon, font_awesome_dependency
from ._layout import flex_break, flex_container, flex_item
from ._progress import output_progress

__all__ = (
    "AccordionItem",
    "accordion",
    "accordion_item",
    "as_badge",
    "as_icon",
    "card",
    "card2",
    "card_badge",
    "card_recalculate_badge",
    "card_tabset",
    "card_tool",
    "flex_break",
    "flex_container",
    "flex_item",
    "flip_box",
    "font_awesome_dependency",
    "html_highlight_code",
    "info_box",
    "output_clipboard",
    "output_progress",
    "use_comments",
)
