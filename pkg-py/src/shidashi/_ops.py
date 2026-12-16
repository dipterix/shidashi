"""Operations on the page from server code: cards, tab-sets, badges, flip
boxes, accordions, the drawer, classes, URLs, outputs and progress bars.

Each sends the ``shidashi.*`` message of the R function of the same name, which
the dashboard's JavaScript carries out. Ids get the session's module prefix, as
R's ``session$ns()`` gives them; ``session=None`` means the current session.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from types import TracebackType
from typing import Literal, Self

from htmltools import TagChild, TagList
from shiny import Session, ui
from shiny.session import get_current_session

from ._messages import send
from ._rsyntax import as_character

CardMethod = Literal[
    "collapse", "expand", "remove", "toggle", "maximize", "minimize", "toggleMaximize"
]
AccordionMethod = Literal["expand", "collapse", "toggle"]

_CARD_METHODS = ("collapse", "expand", "remove", "toggle", "maximize", "minimize", "toggleMaximize")
_ACCORDION_METHODS = ("expand", "collapse", "toggle")
_CARD2_SWITCH = ".card-tools>.btn-tool.card2-switch"


def _check(name: str, value: str, choices: tuple[str, ...]) -> None:
    if value not in choices:
        raise ValueError(f"{name} must be one of {', '.join(choices)}; got {value!r}")


def _session(session: Session | None, what: str) -> Session:
    if session is None:
        session = get_current_session()
    if session is None:
        raise RuntimeError(
            f"Cannot {what}: there is no session. Call it in server code, or pass session="
        )
    return session


# ---- Cards ----


def card_operate(
    id: str | None = None,
    title: str | None = None,
    method: CardMethod = "collapse",
    session: Session | None = None,
) -> None:
    """Collapse, expand, remove, toggle, maximize or minimize a `ui.card()`,
    found by its id or else by its title (R: ``card_operate()``)."""
    _check("method", method, _CARD_METHODS)
    if id is None and title is None:
        raise ValueError("card_operate needs the card's id or title")
    session = _session(session, "operate a card")
    params: dict[str, object] = {"method": method}
    if id is not None:
        params["inputId"] = str(session.ns(id))
    else:
        params["title"] = title
    send(session, "shidashi.cardwidget", params)


def _card2(id: str, state: str, session: Session | None) -> None:
    session = _session(session, "switch a card2")
    selector = f"#{session.ns(id)}{state} {_CARD2_SWITCH}"
    send(session, "shidashi.card2widget", {"selector": selector})


def card2_open(id: str, session: Session | None = None) -> None:
    """Show the side body of a `ui.card2()` (R: ``card2_open()``)."""
    _card2(id, ":not(.direct-chat-contacts-open)", session)


def card2_close(id: str, session: Session | None = None) -> None:
    """Show the main body of a `ui.card2()` (R: ``card2_close()``)."""
    _card2(id, ".direct-chat-contacts-open", session)


def card2_toggle(id: str, session: Session | None = None) -> None:
    """Switch a `ui.card2()` between its bodies (R: ``card2_toggle()``)."""
    _card2(id, "", session)


def card_tabset_insert(
    id: str,
    title: str,
    *content: TagChild,
    active: bool = True,
    notify_on_failure: bool = True,
    session: Session | None = None,
) -> None:
    """Add a tab to a `ui.card_tabset()` (R: ``card_tabset_insert()``).

    Parameters
    ----------
    id
        The tab-set's id.
    title
        The new tab's title; it must differ from the titles of the other tabs.
    *content
        The new tab's content. Its HTML is sent; the page must already have
        the libraries it needs, as in R.
    active
        Whether to show the new tab.
    notify_on_failure
        Whether the page shows a notification when the tab cannot be added.
    """
    session = _session(session, "insert a tab")
    send(
        session,
        "shidashi.card_tabset_insert",
        {
            "inputId": str(session.ns(id)),
            "title": title,
            "body": TagList(*content).render()["html"],
            "active": active,
            "notify_on_failure": notify_on_failure,
        },
    )


def card_tabset_remove(
    id: str, title: str, notify_on_failure: bool = True, session: Session | None = None
) -> None:
    """Remove the tab ``title`` from a `ui.card_tabset()` (R:
    ``card_tabset_remove()``)."""
    session = _session(session, "remove a tab")
    send(
        session,
        "shidashi.card_tabset_remove",
        {"inputId": str(session.ns(id)), "title": title, "notify_on_failure": notify_on_failure},
    )


def card_tabset_activate(
    id: str, title: str, notify_on_failure: bool = True, session: Session | None = None
) -> None:
    """Show the tab ``title`` of a `ui.card_tabset()` (R:
    ``card_tabset_activate()``)."""
    session = _session(session, "activate a tab")
    send(
        session,
        "shidashi.card_tabset_activate",
        {"inputId": str(session.ns(id)), "title": title, "notify_on_failure": notify_on_failure},
    )


# ---- Badges ----


def set_card_badge(
    id: str | None = None,
    class_: str | None = None,
    text: str | None = None,
    add_class: str | None = None,
    remove_class: str | None = None,
    session: Session | None = None,
) -> None:
    """Change `ui.card_badge()`s: the one with ``id``, else those with the
    class ``class_``, else all of them (R: ``set_card_badge()``).

    Parameters
    ----------
    text
        The new text (HTML).
    add_class, remove_class
        Classes to add and remove, separated by spaces. The class
        ``shidashi-output-status`` is never removed.

    Without a session it does nothing, as in R.
    """
    if session is None:
        session = get_current_session()
    if session is None:
        return
    if id is not None:
        selector = f"#{session.ns(id)}.shidashi-card-badge"
    elif class_ is None or class_ == "shidashi-card-badge":
        selector = ".shidashi-card-badge"
    else:
        selector = f".{class_}.shidashi-card-badge"
    if text is not None:
        send(session, "shidashi.set_html", {"selector": selector, "content": text})
    for name in (add_class or "").split():
        send(session, "shidashi.add_class", {"selector": selector, "class": name})
    for name in (remove_class or "").split():
        if name != "shidashi-output-status":
            send(session, "shidashi.remove_class", {"selector": selector, "class": name})


def enable_recalculate_badge(
    text: str = "Recalculate needed", session: Session | None = None
) -> None:
    """Show the `ui.card_recalculate_badge()`s as clickable (R:
    ``enable_recalculate_badge()``)."""
    set_card_badge(
        class_="shidashi-button-recalculate",
        text=text,
        add_class="btn btn-default shidashi-button bg-yellow shidashi-button-recalculate",
        remove_class="disabled",
        session=session,
    )


def disable_recalculate_badge(text: str = "Up-to-date", session: Session | None = None) -> None:
    """Show the `ui.card_recalculate_badge()`s as done (R:
    ``disable_recalculate_badge()``)."""
    set_card_badge(
        class_="shidashi-button-recalculate",
        text=text,
        add_class="disabled",
        remove_class="btn btn-default shidashi-button bg-yellow",
        session=session,
    )


# ---- Boxes, the drawer, classes, URLs and outputs ----


def flip(id: str, session: Session | None = None) -> None:
    """Turn a `ui.flip_box()` over (R: ``flip()``)."""
    session = _session(session, "flip a box")
    send(session, "shidashi.box_flip", {"inputId": str(session.ns(id))})


def accordion_operate(
    id: str,
    item_id: str | None = None,
    item_title: str | None = None,
    method: AccordionMethod = "expand",
    session: Session | None = None,
) -> None:
    """Expand, collapse or toggle an item of a `ui.accordion()`, found by its
    id or else by its title (R: ``accordion_operate()``)."""
    _check("method", method, _ACCORDION_METHODS)
    if item_id is None and item_title is None:
        raise ValueError("accordion_operate needs the item's item_id or item_title")
    session = _session(session, "operate an accordion")
    if item_id is None:
        selector = f"#{session.ns(id)} .card-accordion-header [data-title='{item_title}']"
    else:
        selector = (
            f"#{session.ns(id)} .card-accordion-item#{session.ns(item_id)}-accordion-header"
            " .card-accordion-title"
        )
    send(session, "shidashi.accordion", {"selector": selector, "method": method})


def drawer_open(session: Session | None = None) -> None:
    """Open the module's drawer (R: ``drawer_open()``)."""
    send(_session(session, "open the drawer"), "shidashi.drawer_open", {})


def drawer_close(session: Session | None = None) -> None:
    """Close the module's drawer (R: ``drawer_close()``)."""
    send(_session(session, "close the drawer"), "shidashi.drawer_close", {})


def drawer_toggle(session: Session | None = None) -> None:
    """Open or close the module's drawer (R: ``drawer_toggle()``)."""
    send(_session(session, "toggle the drawer"), "shidashi.drawer_toggle", {})


def open_url(url: str, target: str = "_blank", session: Session | None = None) -> None:
    """Open ``url`` in the browser (R: ``open_url()``); ``target`` is that of
    ``window.open``."""
    send(_session(session, "open a URL"), "shidashi.open_url", {"url": url, "target": target})


def add_class(selector: str, class_: str, session: Session | None = None) -> None:
    """Add a class to the elements that match a CSS selector (R:
    ``add_class()``); the selector is used as it is."""
    send(
        _session(session, "add a class"),
        "shidashi.add_class",
        {"selector": selector, "class": class_},
    )


def remove_class(selector: str, class_: str, session: Session | None = None) -> None:
    """Remove a class from the elements that match a CSS selector (R:
    ``remove_class()``); the selector is used as it is."""
    send(
        _session(session, "remove a class"),
        "shidashi.remove_class",
        {"selector": selector, "class": class_},
    )


def reset_output(
    id: str, message: str = "This output has been reset", session: Session | None = None
) -> None:
    """Clear an output and show ``message`` in it (R: ``reset_output()``)."""
    session = _session(session, "reset an output")
    send(session, "shidashi.reset_output", {"outputId": str(session.ns(id)), "message": message})


# ---- Progress ----


def _number(value: float) -> str:
    return as_character(value)[0]


def _console(text: str, end: bool) -> None:
    """Write a progress line over the previous one, as R's ``message("\\r", ...)``
    does."""
    width = shutil.get_terminal_size().columns
    sys.stderr.write("\r" + text + " " * (width - len(text) % width) + ("\n" if end else ""))
    sys.stderr.flush()


class ShinyProgress:
    """A progress bar from `shiny_progress()`.

    Use it as a context manager to close it at the end (R's
    ``shiny_auto_close``).
    """

    def __init__(
        self,
        title: str,
        max: float,
        *,
        quiet: bool,
        session: Session | None,
        output_id: str | None,
        log: Callable[[str], object] | None,
    ) -> None:
        self._title = title
        self._max = max
        self._quiet = quiet
        self._log = log
        self._current: float = 0
        self._closed = False
        self._session = session
        self._output_id: str | None = None
        self._progress: ui.Progress | None = None
        if quiet or session is None:
            self._session = None
            self._write(f"[{title}]: initializing...")
        elif output_id is not None:
            self._output_id = str(session.ns(output_id))
        else:
            self._progress = ui.Progress(max=max, session=session)  # type: ignore[arg-type]
            self.inc("Initializing...", amount=0)

    def _write(self, text: str, end: bool = False) -> None:
        if self._quiet:
            return
        if self._log is not None:
            self._log(text)
        else:
            _console(text, end)

    def _send(self, value: float, description: str) -> None:
        send(
            self._session,
            "shidashi.set_progress",
            {
                "outputId": self._output_id,
                "value": value,
                "max": self._max,
                "description": description,
            },
        )

    def inc(self, detail: str = "", message: str | None = None, amount: float = 1) -> None:
        """Move the bar by ``amount`` and show ``detail``; ``message`` replaces
        the title."""
        if message is not None:
            self._title = message
        if self._progress is not None:
            self._current += amount
            self._progress.inc(amount=amount, message=self._title, detail=detail)
        elif self._output_id is not None:
            self._current += amount
            self._send(self._current, f"{self._title} - {detail}")
        else:
            if self._closed:
                raise RuntimeError(f"The progress {self._title!r} is closed")
            self._current += amount
            self._write(
                f"[{self._title}]: {detail} ({_number(self._current)} out of {_number(self._max)})"
            )

    def close(self, message: str = "Finished") -> None:
        """Close the bar; ``message`` is shown in a progress output, or written
        to the console."""
        if self._progress is not None:
            if not self._closed:
                self._progress.close()
        elif self._output_id is not None:
            self._send(self._max, message)
        else:
            self._write(message, end=True)
        self._closed = True

    def reset(self, detail: str = "", message: str = "", value: float = 0) -> None:
        """Set the bar to ``value``, with the title ``message`` and the text
        ``detail``."""
        self._title = message
        self._current = value
        if self._progress is not None:
            self._progress.set(value=value, message=message, detail=detail)
        elif self._output_id is not None:
            self._send(value, f"{message} - {detail}")

    def get_value(self) -> float:
        """The bar's value."""
        return self._current

    def is_closed(self) -> bool:
        """Whether the bar is closed."""
        return self._closed

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if not self._closed:
            self.close()


def shiny_progress(
    title: str = "",
    max: float = 1,
    *,
    quiet: bool = False,
    session: Session | None = None,
    output_id: str | None = None,
    log: Callable[[str], object] | None = None,
) -> ShinyProgress:
    """A progress bar that works in and outside of Shiny (R: ``shiny_progress()``).

    Parameters
    ----------
    title
        The title, shown before each step's text.
    max
        The value when done; each `ShinyProgress.inc()` adds 1 by default.
    quiet
        Whether to show nothing.
    session
        The session; by default the current one. Without one the progress is
        written to the console.
    output_id
        The id of a `ui.output_progress()` to fill; by default Shiny's progress
        notification is shown.
    log
        A function that takes each console line, instead of the console.
    """
    if session is None:
        session = get_current_session()
    return ShinyProgress(title, max, quiet=quiet, session=session, output_id=output_id, log=log)
