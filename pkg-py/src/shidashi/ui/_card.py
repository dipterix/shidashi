"""Cards, card tools and badges, and card tab-sets (R: R/card.R,
R/card-tool.R, R/card-badge.R and R/card-tabset.R).

``card`` and ``card2`` render the template's ``views/card.html`` and
``views/card2.html``, as R does; the others build their tags here, as R's do.
"""

from __future__ import annotations

import random
import string
from collections.abc import Sequence
from typing import Literal

from htmltools import Tag, TagAttrValue, TagChild, TagList, tags
from shiny.module import resolve_id

from .._template import render_view
from ._icons import _combine_class, as_icon
from ._layout import flex_item

CardWidget = Literal["maximize", "collapse", "remove", "flip", "refresh", "link", "custom"]

_WIDGETS = ("maximize", "collapse", "remove", "flip", "refresh", "link", "custom")
# R's icons for the widgets (collapse takes plus or minus)
_WIDGET_ICONS = {
    "maximize": "expand",
    "remove": "times",
    "refresh": "sync-alt",
    "link": "external-link-alt",
    "flip": "adjust",
}


def _rand_string(prefix: str = "", length: int = 10) -> str:
    """A random id (R: rand_string)."""
    return prefix + "".join(random.choices(string.ascii_letters + string.digits, k=length))


def _has(value: object) -> bool:
    """R's ``length(value) > 0`` for the values components take."""
    if value is None:
        return False
    if isinstance(value, (list, tuple)):
        return len(value) > 0
    return True


def _data_title(title: object) -> str:
    """The card title as text for ``data-title`` (R:
    ``trimws(as.character(title[[1]])[[1]])``); ``""`` for a title made of
    tags."""
    if isinstance(title, (list, tuple)) and title:
        title = title[0]
    return title.strip(" \t\r\n") if isinstance(title, str) else ""


def _card_id(id: str | None) -> str:
    if id is None:
        return ""
    if '"' in id or "'" in id:
        raise ValueError("A card's id cannot contain quotation marks")
    return f' id="{resolve_id(id)}"'


def card(
    title: TagChild,
    *body: TagChild,
    footer: TagChild = None,
    tools: TagChild = None,
    id: str | None = None,
    class_: str = "",
    class_header: str = "",
    class_body: str = "",
    class_foot: str = "",
    style_header: str | Sequence[str] | None = None,
    style_body: str | Sequence[str] | None = None,
    start_collapsed: bool = False,
    resizable: bool = False,
) -> TagList:
    """A card (R: ``card()``), drawn from the template's ``views/card.html``.

    Parameters
    ----------
    title
        The card title.
    *body
        The card body.
    footer
        The footer; ``None`` for no footer.
    tools
        Tools and badges at the top right, from `card_tool()`, `card_badge()`
        or `as_badge()`.
    id
        The card's id, for `card_operate()`. It gets the module prefix inside
        a module.
    class_, class_header, class_body, class_foot
        Extra classes of the card and its parts.
    style_header, style_body
        CSS of the header and body; a list is joined with ``;``.
    start_collapsed
        Whether the card starts collapsed.
    resizable
        Whether the body can be resized vertically. The body then has no
        padding, and a height of 400 pixels unless ``class_body`` sets a
        height (``height-<n>`` or ``min-height-<n>``, ``n`` a multiple of 50).
    """
    card_id = _card_id(id)
    content: TagChild = TagList(*body)
    if resizable:
        default_class_body = "height-400 resize-vertical flex-container no-padding"
        sizes = []
        for name in class_body.split():
            if name.startswith(("height-", "min-height-")):
                try:
                    sizes.append(float(name.rsplit("-", 1)[1]))
                except ValueError:
                    pass
        if sizes and all(size % 50 == 0 for size in sizes):
            default_class_body = "resize-vertical flex-container no-padding"
        class_body = _combine_class(default_class_body, class_body)
        content = flex_item(content, class_="fill-height fill-width fill-max-width")
    else:
        class_body = _combine_class("fill-width fill-height", class_body)
    return render_view(
        "card.html",
        {
            "title": title,
            "body": content,
            "class": class_,
            "class_header": class_header,
            "class_body": class_body,
            "style_header": style_header,
            "style_body": style_body,
            "footer": tags.div(footer, class_=_combine_class("card-footer", class_foot))
            if _has(footer)
            else "",
            "tools": tags.div(tools, class_="card-tools") if _has(tools) else "",
            "card_id": card_id,
            "start_collapsed": start_collapsed,
            "data_title": _data_title(title),
        },
    )


def card2(
    title: TagChild,
    body_main: TagChild,
    body_side: TagChild = None,
    *,
    footer: TagChild = None,
    tools: TagChild = None,
    id: str | None = None,
    class_: str = "",
    class_header: str = "",
    class_body: str = "min-height-400",
    class_foot: str = "",
    style_header: str | Sequence[str] | None = None,
    style_body: str | Sequence[str] | None = None,
    start_collapsed: bool = False,
) -> TagList:
    """A card with a second side (R: ``card2()``), drawn from the template's
    ``views/card2.html``. The button at the top right, or `card2_open()`,
    shows ``body_side`` over ``body_main``. The other arguments are those of
    `card()`."""
    return render_view(
        "card2.html",
        {
            "title": title,
            "body_main": body_main,
            "body_side": body_side,
            "class": class_,
            "class_header": class_header,
            "class_body": class_body,
            "style_header": style_header,
            "style_body": style_body,
            "footer": tags.div(footer, class_=_combine_class("card-footer", class_foot))
            if _has(footer)
            else "",
            "tools": TagList(tools) if _has(tools) else "",
            "card_id": _card_id(id),
            "start_collapsed": start_collapsed,
            "data_title": _data_title(title),
        },
    )


def card_tool(
    id: str | None = None,
    title: str | None = None,
    widget: CardWidget = "maximize",
    icon: str | Tag | None = None,
    class_: str = "",
    href: str = "#",
    target: str = "_blank",
    start_collapsed: bool = False,
    **attrs: TagAttrValue,
) -> Tag:
    """A tool button for a card's header (R: ``card_tool()``).

    Parameters
    ----------
    id
        Makes the tool an action button: ``input[id]`` counts its clicks.
    title
        The tooltip.
    widget
        What a click does: ``"maximize"``, ``"collapse"``, ``"remove"``,
        ``"flip"`` (turns a `flip_box()` in the card), ``"refresh"``,
        ``"link"`` (opens ``href``), or ``"custom"`` (nothing; give ``id``
        and ``icon``).
    icon
        The icon; each widget but ``"custom"`` has a default.
    class_
        Extra classes.
    href, target
        The link of a ``"link"`` tool.
    start_collapsed
        Whether the card starts collapsed (the collapse tool then shows a
        plus).
    **attrs
        More attributes of the button.
    """
    if widget not in _WIDGETS:
        raise ValueError(f"widget must be one of {', '.join(_WIDGETS)}; got {widget!r}")
    if icon is None:
        if widget == "custom":
            raise ValueError('A custom card tool needs an icon, such as icon="gear"')
        if widget == "collapse":
            icon = "plus" if start_collapsed else "minus"
        else:
            icon = _WIDGET_ICONS[widget]
    if href.startswith("#"):
        target = "_self"
    return tags.a(
        as_icon(icon),
        id=resolve_id(id) if id is not None else None,
        type="button",
        href=href,
        target=target,
        class_=_combine_class("btn btn-tool action-button" if id is not None else "btn btn-tool", class_),
        data_card_widget=None if widget == "custom" else widget,
        title=title,
        # spaced as R writes it, so tools in a row have a gap between them
        _add_ws=True,
        **attrs,
    )


def card_badge(
    text: str | None = None,
    class_: str | None = None,
    id: str | None = None,
    **attrs: TagAttrValue,
) -> Tag:
    """A badge for a card's tools (R: ``card_badge()``); `set_card_badge()`
    changes it from server code, by ``id`` (which gets the module prefix, as
    in `set_card_badge()`) or by class."""
    return tags.span(
        text or "",
        id=resolve_id(id) if id is not None else None,
        class_=_combine_class("right badge shidashi-card-badge", class_ or ""),
        # spaced as R writes it, so badges in a row have a gap between them
        _add_ws=True,
        **attrs,
    )


def card_recalculate_badge(
    text: str = "Recalculate needed",
    class_: str | None = None,
    event_name: str = "run_analysis",
    id: str | None = None,
    **attrs: TagAttrValue,
) -> Tag:
    """A card badge that fires the shidashi event ``event_name`` when clicked
    (R: ``card_recalculate_badge()``); read it with `get_event()`. ``id``
    gets the module prefix, as in `card_badge()`."""
    if not event_name:
        raise ValueError("event_name must be a non-empty string")
    return card_badge(
        text,
        class_=_combine_class(
            "btn btn-default shidashi-button shidashi-button-recalculate"
            " shidashi-output-status bg-yellow",
            class_ or "",
        ),
        data_shidashi_type=event_name,
        data_shidashi_action="shidashi-button",
        data_shidashi_dynamic="true",
        id=id,
        **attrs,
    )


def _tab_header(tabset_id: str, index: int, title: TagChild, active: bool) -> Tag:
    return tags.li(
        tags.a(
            title,
            class_="nav-link active" if active else "nav-link",
            id=f"{tabset_id}-{index}-tab",
            # AdminLTE3
            data_toggle="tab",
            # Bootstrap 5
            data_bs_toggle="tab",
            href=f"#{tabset_id}-{index}",
            role="tab",
            aria_controls=f"{tabset_id}-{index}",
            aria_selected="true" if active else "false",
        ),
        class_="nav-item nav-tab-header",
    )


def _tab_content(tabset_id: str, index: int, active: bool, body: TagChild) -> Tag:
    return tags.div(
        body,
        class_="tab-pane fade active fill-min-height show position-relative"
        if active
        else "tab-pane fade fill-min-height position-relative",
        id=f"{tabset_id}-{index}",
        role="tabpanel",
        aria_labelledby=f"{tabset_id}-{index}-tab",
    )


def card_tabset(
    *tabs: TagChild,
    names: Sequence[str],
    id: str | None = None,
    title: TagChild = None,
    active: str | None = None,
    tools: TagChild = None,
    footer: TagChild = None,
    class_: str = "",
    class_header: str = "",
    class_body: str = "",
    class_foot: str = "",
) -> Tag:
    """A card with tabs (R: ``card_tabset()``); `card_tabset_insert()`,
    `card_tabset_activate()` and `card_tabset_remove()` change it from server
    code.

    Parameters
    ----------
    *tabs
        The content of each tab.
    names
        The tab titles, one per tab.
    id
        The tab-set's id; a random one by default.
    title
        The card title, left of the tabs.
    active
        The title of the tab shown first; the first tab by default.
    tools, footer, class_, class_header, class_body, class_foot
        As in `card()`.
    """
    names = list(names)
    if len(names) != len(tabs):
        raise ValueError(
            f"card_tabset: names has {len(names)} titles for {len(tabs)} tabs;"
            " give one title per tab"
        )
    # A random id is not given the module prefix: it is unique as it is (and
    # py-shiny's ids cannot contain "-")
    tabset_id = resolve_id(id) if id is not None else _rand_string("tabset-")
    if active is None and names:
        active = names[0]
    return tags.div(
        tags.div(
            tags.ul(
                # Compatible with Bootstrap 4 and 5, to center the text vertically
                tags.li(tags.h4(title, class_="card-title"), class_="px-3 d-flex align-items-center")
                if title is not None
                else None,
                [_tab_header(tabset_id, i, name, name == active) for i, name in enumerate(names, 1)],
                tags.li(tags.div(tools, class_="card-tools"), class_="nav-item ml-auto ms-auto")
                if _has(tools)
                else None,
                class_="nav nav-tabs",
                id=tabset_id,
                role="tablist",
            ),
            class_=f"card-header p-0 pt-0 {class_header}",
        ),
        tags.div(
            tags.div(
                [
                    _tab_content(tabset_id, i, name == active, tab)
                    for i, (name, tab) in enumerate(zip(names, tabs, strict=True), 1)
                ],
                class_="tab-content",
                id=f"{tabset_id}Content",
            ),
            class_=_combine_class("card-body", class_body),
        ),
        tags.div(footer, class_=_combine_class("card-footer", class_foot))
        if footer is not None
        else None,
        class_=f"card card-tabs {class_}",
        data_title=_data_title(title),
    )
