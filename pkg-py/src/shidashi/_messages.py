"""Messages to the page: the ``shidashi.*`` custom messages that the
dashboard's JavaScript handles (R: ``session$sendCustomMessage()``)."""

from __future__ import annotations

from collections.abc import Mapping

from shiny import Session
from shiny.session import get_current_session


def send(session: Session | None, type: str, message: Mapping[str, object]) -> None:
    """Send the custom message ``type`` to the page of ``session`` (by default
    the current session).

    The message leaves at once, also from code that is not async, as R's
    ``session$sendCustomMessage()`` does.
    """
    if session is None:
        session = get_current_session()
    if session is None:
        raise RuntimeError(
            f"Cannot send {type}: there is no session. Call it in server code, or pass session="
        )
    # py-shiny has no public way to send from sync code; its own
    # ui.notification_show() sends this way
    session._send_message_sync({"custom": {type: dict(message)}})
