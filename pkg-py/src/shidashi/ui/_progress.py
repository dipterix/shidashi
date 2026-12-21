"""Progress bars as outputs (R: progressOutput() and renderProgress(),
R/progress.R)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from htmltools import Tag, TagChild, tags
from shiny.module import resolve_id
from shiny.render.renderer import Jsonifiable, Renderer

from ._icons import _combine_class

_SIZES = ("md", "sm", "xs")


def _percent(value: float) -> float:
    return min(max(value, 0), 100)


def output_progress(
    id: str,
    *args: TagChild,
    description: str = "Initializing",
    width: str = "100%",
    class_: str = "bg-primary",
    value: float = 0,
    size: Literal["md", "sm", "xs"] = "md",
) -> Tag:
    """A progress bar that `render_progress` fills (R: ``progressOutput()``).

    Parameters
    ----------
    id
        The output id.
    *args
        Content above the bar, such as a label.
    description
        The text under the bar.
    width
        The CSS width.
    class_
        Classes of the bar, such as ``"bg-success"``.
    value
        The starting percentage, from 0 to 100.
    size
        ``"md"``, ``"sm"`` or ``"xs"``.
    """
    if size not in _SIZES:
        raise ValueError(f"size must be one of {', '.join(_SIZES)}; got {size!r}")
    return tags.div(
        *args,
        tags.div(
            tags.div(
                class_=_combine_class("progress-bar", class_),
                style=f"width: {_percent(value):.0f}%",
            ),
            class_=f"progress progress-{size}",
        ),
        # spaced as R writes them
        tags.span(description, class_="progress-description progress-message", _add_ws=True),
        tags.span(class_="progress-description progress-error", _add_ws=True),
        class_="shidashi-progress-output progress-group",
        id=resolve_id(id),
        style=f"width: {width};",
    )


class render_progress(Renderer[object]):
    """Fills an `output_progress()` (R: ``renderProgress()``).

    The function returns the percentage (0 to 100), or a dict with
    ``"value"`` and ``"description"`` (the text under the bar).
    """

    def auto_output_ui(self) -> Tag:
        return output_progress(self.output_id)

    async def render(self) -> Jsonifiable:
        # None is 0, as in R: py-shiny would send null, which the browser's
        # progress binding cannot read
        return await self.transform(await self.fn())

    async def transform(self, value: object) -> Jsonifiable:
        description = None
        if isinstance(value, Mapping):
            description = value.get("description")
            value = value.get("value")
        percent = 0 if value is None else int(value)  # type: ignore[call-overload]
        return {"value": int(_percent(percent)), "description": description}
