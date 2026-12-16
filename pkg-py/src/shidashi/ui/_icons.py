"""Font Awesome icons and badges (R: as_icon() and as_badge(), R/menu-item.R)."""

from __future__ import annotations

import copy

from htmltools import HTMLDependency, Tag, tags

# Font Awesome style classes; an icon gets the first one its classes name
_STYLES = ("fas", "far", "fab")


def font_awesome_dependency() -> HTMLDependency:
    """The Font Awesome Free files shipped with shidashi.

    The version is the one R's shiny::icon() uses, so icon names work the same
    in R and Python dashboards.
    """
    return HTMLDependency(
        name="font-awesome",
        version="6.5.2",
        source={"package": "shidashi", "subdir": "lib/font-awesome"},
        stylesheet=[{"href": "css/all.min.css"}, {"href": "css/v4-shims.min.css"}],
        all_files=True,
    )


def _combine_class(*values: str) -> str:
    """Join class strings, dropping repeated and empty classes (R: combine_class)."""
    seen: dict[str, None] = {}
    for value in values:
        for token in value.split():
            seen.setdefault(token, None)
    return " ".join(seen)


def as_icon(icon: str | Tag | None = None, class_: str = "fas") -> Tag | str:
    """A Font Awesome icon.

    Parameters
    ----------
    icon
        An icon name such as ``"rocket"``, or a tag that gets ``class_`` added.
        ``None`` or ``""`` gives an empty string.
    class_
        Extra classes. The style (``fas``, ``far`` or ``fab``) is the first one
        named here, otherwise ``fas``.
    """
    if icon is None or (isinstance(icon, str) and icon == ""):
        return ""
    extra = class_.split()
    if isinstance(icon, Tag):
        tag = copy.deepcopy(icon)
        classes = _combine_class(str(tag.attrs.get("class", "")), class_).split()
        if "fa" not in extra:
            classes = [c for c in classes if c != "fa"]
        tag.attrs["class"] = " ".join(classes)
        return tag
    style = next((c for c in extra if c in _STYLES), "fas")
    return tags.i(
        font_awesome_dependency(),
        class_=_combine_class(style, f"fa-{icon}", class_),
        role="presentation",
        aria_label=f"{icon} icon",
    )


def as_badge(badge: str | Tag | None = None) -> Tag | str:
    """A badge for menu items and card titles.

    Parameters
    ----------
    badge
        A tag, which gets the classes ``right badge``, or a string ``"text"`` or
        ``"text|classes"``, such as ``"New|bg-success"``. ``None`` or ``""``
        gives an empty string.
    """
    if badge is None or (isinstance(badge, str) and badge == ""):
        return ""
    if isinstance(badge, Tag):
        tag = copy.deepcopy(badge)
        tag.attrs["class"] = _combine_class(str(tag.attrs.get("class", "")), "right badge")
        return tag
    # spaced as R writes it, so badges in a row have a gap between them
    parts = badge.split("|")
    if len(parts) > 1:
        return tags.span(parts[0], class_=f"right badge {parts[1]}", _add_ws=True)
    return tags.span(parts[0], class_="right badge", _add_ws=True)
