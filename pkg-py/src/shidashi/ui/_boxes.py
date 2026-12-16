"""Info boxes, flip boxes and accordions (R: R/info-box.R and
R/accordion.R).

``info_box`` and ``accordion_item`` render the template's
``views/info-box.html`` and ``views/accordion-item.html``, as R does.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Literal

from htmltools import Tag, TagChild, TagList, tags
from shiny.module import resolve_id

from .._template import render_view
from ._card import _data_title, _has, _rand_string
from ._icons import _combine_class, as_icon

_ACTIVE_ON = ("click", "click-front", "manual")


def info_box(
    *body: TagChild,
    icon: str | Tag | None = "envelope",
    class_: str = "",
    class_icon: str | None = "bg-info",
    class_content: str = "",
) -> TagList:
    """A box with an icon and a short text (R: ``info_box()``), drawn from
    the template's ``views/info-box.html``.

    Parameters
    ----------
    *body
        The content, such as ``span(class_="info-box-text")`` and
        ``span(class_="info-box-number")``.
    icon
        The icon; ``None`` for none.
    class_, class_icon, class_content
        Classes of the box, its icon and its content.
    """
    return render_view(
        "info-box.html",
        {
            "icon": tags.span(as_icon(icon), class_=_combine_class("info-box-icon", class_icon or ""))
            if icon is not None
            else None,
            "body": TagList(*body),
            "class": _combine_class(class_),
            "class_content": _combine_class(class_content),
        },
    )


def flip_box(
    front: TagChild,
    back: TagChild,
    active_on: Literal["click", "click-front", "manual"] = "click",
    id: str | None = None,
    class_: str | None = None,
) -> Tag:
    """A box with two sides (R: ``flip_box()``).

    Parameters
    ----------
    front, back
        The two sides.
    active_on
        What turns the box: ``"click"`` (a double click on either side),
        ``"click-front"`` (a double click on the front), or ``"manual"``
        (`flip()` in server code, or a ``"flip"`` `card_tool()`).
    id
        The box's id, needed unless ``active_on`` is ``"click"``.
    class_
        Extra classes.
    """
    if active_on not in _ACTIVE_ON:
        raise ValueError(f"active_on must be one of {', '.join(_ACTIVE_ON)}; got {active_on!r}")
    if active_on != "click" and id is None:
        raise ValueError("A flip_box needs an id unless active_on is 'click'")
    return tags.div(
        tags.div(
            tags.div(back, class_="flip-box-back"),
            tags.div(front, class_="flip-box-front"),
            class_="flip-box-inner",
        ),
        class_=_combine_class("flip-box", class_ or ""),
        # AdminLTE3
        data_toggle=active_on,
        # Bootstrap 5
        data_bs_toggle=active_on,
        id=resolve_id(id) if id is not None else None,
    )


@dataclasses.dataclass(frozen=True)
class AccordionItem:
    """An item of an `accordion()`, from `accordion_item()`. It renders the
    template's ``views/accordion-item.html`` when it is shown, with the
    accordion's id as its parent."""

    title: TagChild
    body: TagList
    footer: TagChild
    class_: str
    collapsed: bool
    item_id: str
    parent_id: str
    style_header: str | Sequence[str] | None
    style_body: str | Sequence[str] | None

    def tagify(self) -> TagList:
        return render_view(
            "accordion-item.html",
            {
                "title": self.title,
                "data_title": _data_title(self.title),
                "body": self.body,
                "class": self.class_,
                "parentId": self.parent_id,
                "itemId": self.item_id,
                "style_header": self.style_header,
                "style_body": self.style_body,
                "footer": tags.div(self.footer, class_="card-footer") if _has(self.footer) else "",
                "collapsed": self.collapsed,
            },
        )


def accordion_item(
    title: TagChild,
    *body: TagChild,
    footer: TagChild = None,
    class_: str = "",
    collapsed: bool = True,
    item_id: str | None = None,
    parent_id: str | None = None,
    style_header: str | Sequence[str] | None = None,
    style_body: str | Sequence[str] | None = None,
) -> AccordionItem:
    """An item of an `accordion()` (R: ``accordion_item()``).

    Parameters
    ----------
    title
        The header text.
    *body
        The content.
    footer
        The footer; ``None`` for none.
    class_
        Extra classes.
    collapsed
        Whether the item starts collapsed.
    item_id
        The item's id, for `accordion_operate()`; a random one by default.
    parent_id
        The id of the accordion; `accordion()` sets it.
    style_header, style_body
        CSS of the header and body; `accordion()` can set them for all items.
    """
    return AccordionItem(
        title=title,
        body=TagList(*body),
        footer=footer,
        class_=class_,
        collapsed=collapsed,
        # Random ids are not given the module prefix: they are unique as they
        # are (and py-shiny's ids cannot contain "-")
        item_id=resolve_id(item_id) if item_id is not None else _rand_string("accordion-item-"),
        parent_id=resolve_id(parent_id) if parent_id is not None else _rand_string("accordion-"),
        style_header=style_header,
        style_body=style_body,
    )


def accordion(
    *items: AccordionItem,
    id: str | None = None,
    class_: str | None = None,
    style_header: str | Sequence[str] | None = None,
    style_body: str | Sequence[str] | None = None,
) -> Tag:
    """Items that open one at a time (R: ``accordion()``).

    Parameters
    ----------
    *items
        Items from `accordion_item()`.
    id
        The accordion's id; a random one by default.
    class_
        Extra classes.
    style_header, style_body
        CSS of every item's header and body, when given.
    """
    parent_id = resolve_id(id) if id is not None else _rand_string("accordion-")
    changes: dict[str, object] = {"parent_id": parent_id}
    if style_header is not None:
        changes["style_header"] = style_header
    if style_body is not None:
        changes["style_body"] = style_body
    for item in items:
        if not isinstance(item, AccordionItem):
            raise TypeError(
                f"accordion() takes items from accordion_item(), not {type(item).__name__}"
            )
    return tags.div(
        *(dataclasses.replace(item, **changes) for item in items),  # type: ignore[arg-type]
        id=parent_id,
        class_=_combine_class("card-accordion", class_ or ""),
    )
