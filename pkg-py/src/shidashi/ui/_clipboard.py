"""Buttons that copy text (R: clipboardOutput() and renderClipboard(),
R/clipboard.R)."""

from __future__ import annotations

from htmltools import Tag, tags
from shiny.module import ResolvedId, resolve_id
from shiny.render.renderer import Jsonifiable, Renderer

from ._card import _rand_string, card_tool
from ._icons import _combine_class


def output_clipboard(
    id: str | None = None,
    message: str = "Copy to clipboard",
    clip_text: str = "",
    class_: str | None = None,
    as_card_tool: bool = False,
) -> Tag:
    """A button that copies text when clicked (R: ``clipboardOutput()``);
    `render_clipboard` sets the text.

    Parameters
    ----------
    id
        The output id; a random one by default.
    message
        The button's text (its tooltip as a card tool).
    clip_text
        The text to copy, until `render_clipboard` sets it.
    class_
        Extra classes of the button.
    as_card_tool
        Whether to make it a `card_tool()` for a card's header.
    """
    # A random id is not given the module prefix: it is unique as it is
    output_id = resolve_id(id) if id is not None else ResolvedId(_rand_string("clipboard"))
    if as_card_tool:
        tool = card_tool(
            title=message,
            widget="custom",
            icon="copy",
            class_=_combine_class("clipboard-btn", "shidashi-clipboard-output", class_ or ""),
            data_clipboard_text=clip_text,
        )
        # The id goes on without card_tool(id=...), which would also make the
        # tool an action button: an input with the output's id (R does that;
        # py-shiny's dev mode then reports "Shared input/output IDs")
        tool.attrs["id"] = output_id
        return tool
    return tags.div(
        tags.button(
            message,
            class_=_combine_class("clipboard-btn btn btn-default", class_ or ""),
            data_clipboard_text=clip_text,
            role="button",
        ),
        id=output_id,
        class_="shidashi-clipboard-output",
    )


class render_clipboard(Renderer[object]):
    """Sets the text that an `output_clipboard()` copies (R:
    ``renderClipboard()``). The function returns the text; a list is joined
    one item per line."""

    def auto_output_ui(self) -> Tag:
        return output_clipboard(self.output_id)

    async def transform(self, value: object) -> Jsonifiable:
        if isinstance(value, str):
            return value
        if isinstance(value, (list, tuple)):
            return "\n".join(str(item) for item in value)
        return str(value)
