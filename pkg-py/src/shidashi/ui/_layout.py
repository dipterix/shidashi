"""Flex layout boxes (R: flex_container(), flex_item() and flex_break(),
R/widgets.R)."""

from __future__ import annotations

from typing import Literal

from htmltools import Tag, TagChild, tags

from .._rsyntax import as_character
from ._icons import _combine_class

_DIRECTIONS = ("row", "column")
_WRAPS = ("wrap", "nowrap", "wrap-reverse")
_JUSTIFY = ("flex-start", "center", "flex-end", "space-around", "space-between")
_ALIGN_BOX = ("stretch", "flex-start", "center", "flex-end", "baseline")
_ALIGN_CONTENT = ("stretch", "flex-start", "flex-end", "space-between", "space-around", "center")
_ALIGN = ("flex-start", "flex-end", "center")


def _check(name: str, value: str, choices: tuple[str, ...]) -> None:
    if value not in choices:
        raise ValueError(f"{name} must be one of {', '.join(choices)}; got {value!r}")


def flex_container(
    *args: TagChild,
    style: str | None = None,
    direction: Literal["row", "column"] = "row",
    wrap: Literal["wrap", "nowrap", "wrap-reverse"] = "wrap",
    justify: Literal[
        "flex-start", "center", "flex-end", "space-around", "space-between"
    ] = "flex-start",
    align_box: Literal["stretch", "flex-start", "center", "flex-end", "baseline"] = "stretch",
    align_content: Literal[
        "stretch", "flex-start", "flex-end", "space-between", "space-around", "center"
    ] = "stretch",
) -> Tag:
    """A flex box (R: ``flex_container()``) holding `flex_item()`s.

    ``direction``, ``wrap`` and ``justify`` set the CSS of the same names
    (``flex-direction``, ``flex-wrap``, ``justify-content``); ``align_box``
    sets ``align-content`` and ``align_content`` sets ``align-items``, as in
    R. ``style`` is more CSS.
    """
    _check("direction", direction, _DIRECTIONS)
    _check("wrap", wrap, _WRAPS)
    _check("justify", justify, _JUSTIFY)
    _check("align_box", align_box, _ALIGN_BOX)
    _check("align_content", align_content, _ALIGN_CONTENT)
    css = (
        f"flex-direction:{direction}; flex-wrap:{wrap}; justify-content:{justify};"
        f" align-content:{align_box}; align-items:{align_content}; display:flex"
    )
    if style is not None:
        css = f"{css}; {style}"
    return tags.div(*args, style=css)


def flex_item(
    *args: TagChild,
    size: float = 1,
    style: str | None = None,
    order: int | None = None,
    flex: str | None = None,
    align: Literal["flex-start", "flex-end", "center"] | None = None,
    class_: str | None = None,
    base_class: str = "fill-width padding-5",
) -> Tag:
    """An item of a `flex_container()` (R: ``flex_item()``).

    Parameters
    ----------
    *args
        The content.
    size
        The item's relative size (CSS ``flex``), unless ``flex`` is given.
    style
        More CSS.
    order, flex, align
        CSS ``order``, ``flex`` and ``align-self``.
    class_
        Extra classes.
    base_class
        The item's own classes (R's ``.class``).
    """
    parts = []
    if align is not None:
        _check("align", align, _ALIGN)
        parts.append(f"align-self:{align}")
    if order is not None:
        parts.append(f"order:{as_character(order)[0]}")
    parts.append(f"flex:{flex if flex is not None else as_character(size)[0]}")
    css = "; ".join(parts)
    if style is not None:
        css = f"{css}; {style}"
    return tags.div(*args, style=css, class_=_combine_class(class_ or "", base_class))


def flex_break(*args: TagChild, class_: str | None = None) -> Tag:
    """A line break in a `flex_container()` (R: ``flex_break()``)."""
    return tags.div(*args, class_=_combine_class(class_ or "", "flex-break"))
