"""Code blocks (R: html_highlight_code(), R/aaa.R)."""

from __future__ import annotations

import textwrap
from typing import Literal

from htmltools import Tag, tags


def html_highlight_code(
    code: str,
    *,
    class_: str | None = None,
    language: str = "python",
    copy_on_click: bool = True,
    hover: Literal["overflow-visible-on-hover", "overflow-auto"] = "overflow-visible-on-hover",
) -> Tag:
    """A block of code that copies itself when clicked.

    Parameters
    ----------
    code
        The code. Common indentation and leading and trailing blank lines are
        removed, so it can be written as an indented triple-quoted string.
    class_
        Extra classes for the ``<pre>``.
    language
        The class of the ``<code>``, such as ``"python"``, ``"yaml"`` or ``"text"``.
    copy_on_click
        Whether clicking the block copies the code.
    hover
        ``"overflow-visible-on-hover"`` shows long lines in full while the mouse
        is over the block; ``"overflow-auto"`` scrolls them.
    """
    text = textwrap.dedent(code).strip("\n")
    classes = ["pre-compact", "no-padding", "bg-gray-90", hover]
    if class_:
        classes.append(class_)
    attrs: dict[str, str] = {}
    if copy_on_click:
        classes += ["clipboard-btn", "shidashi-clipboard-output"]
        attrs = {"data-clipboard-text": text, "role": "button", "title": "Click to copy!"}
    return tags.pre(tags.code(text, class_=language), class_=" ".join(classes), **attrs)
