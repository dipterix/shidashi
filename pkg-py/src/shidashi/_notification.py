"""Bootstrap toasts on the page (R: show_notification() and
clear_notifications(), R/notification.R)."""

from __future__ import annotations

from collections.abc import Sequence

from htmltools import Tag, TagChild, TagList
from shiny import Session

from ._messages import send
from .ui._icons import _combine_class, as_icon

_TYPES = ("default", "info", "warning", "success", "danger", "white", "dark")
_POSITIONS = ("topRight", "topLeft", "bottomRight", "bottomLeft")


def _choice(name: str, value: str, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise ValueError(f"{name} must be one of {', '.join(choices)}; not {value!r}")
    return value


def show_notification(
    message: TagChild,
    title: str = "Notification!",
    subtitle: str = "",
    type: str = "default",
    close: bool = True,
    position: str = "topRight",
    autohide: bool = True,
    fixed: bool = True,
    delay: int | None = 5000,
    icon: str | Tag | None = None,
    session: Session | None = None,
    class_: str | None = None,
    **extra: object,
) -> None:
    """Show a toast on the session's page.

    Parameters
    ----------
    message
        The body: tags, or a string of HTML (escape untrusted text with
        ``htmltools.html_escape()``).
    title, subtitle
        The title, and the smaller text next to it.
    type
        ``"default"``, ``"info"``, ``"warning"``, ``"success"``, ``"danger"``,
        ``"white"`` or ``"dark"``: the toast gets the class ``bg-<type>``.
    close
        Whether the toast has a close button.
    position
        ``"topRight"``, ``"topLeft"``, ``"bottomRight"`` or ``"bottomLeft"``.
    autohide, delay
        Whether the toast hides itself, after ``delay`` milliseconds. A delay
        that is not positive is 5000, and the toast then has a close button.
    fixed
        Whether the toast stays at its place when the page scrolls.
    icon
        An icon for the title (see ``shidashi.ui.as_icon()``).
    session
        The session; by default the current one.
    class_
        More classes, for styling, or for ``clear_notifications()`` to close
        toasts of one kind.
    **extra
        Other options of the toast, sent as they are.
    """
    _choice("type", type, _TYPES)
    _choice("position", position, _POSITIONS)
    if delay is None or int(delay) <= 0:
        delay, close = 5000, True
    tag = as_icon(icon)
    body = message if isinstance(message, str) else TagList(message).tagify().get_html_string()
    send(
        session,
        "shidashi.show_notification",
        {
            "position": position,
            "autohide": bool(autohide),
            "delay": int(delay),
            "icon": str(tag.attrs["class"]) if isinstance(tag, Tag) else None,
            "title": title,
            "subtitle": subtitle,
            "close": bool(close),
            "body": body,
            "fixed": bool(fixed),
            "class": _combine_class(f"bg-{type}", class_ or ""),
            **extra,
        },
    )


def clear_notifications(
    class_: str | Sequence[str] | None = None, session: Session | None = None
) -> None:
    """Close the toasts on the session's page that have all the classes in
    ``class_``; without ``class_``, all of them."""
    classes = [class_] if isinstance(class_, str) else list(class_ or [])
    classes = [name.replace(" ", "") for name in dict.fromkeys([*classes, "toast"])]
    selector = "".join(f".{name}" for name in classes if name)
    send(session, "shidashi.clear_notification", {"selector": selector})
