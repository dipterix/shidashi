"""Sessions and their events: the registry of the App's open pages, events
that server code fires and reads, the browser's events (such as theme
changes), and the module a session shows (R: register_session(),
fire_event(), get_event(), get_theme() and current_module(), R/globals.R and
R/modules.R)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, cast

from shiny import Session, reactive
from shiny.module import ResolvedId
from shiny.session import get_current_session

from ._messages import send
from ._modules import module_info, parse_query, read_settings

if TYPE_CHECKING:
    from ._app import App

# The input where the browser reports events: {type, message, ...}
_EVENT_INPUT = ResolvedId("@shidashi_event@")

_DEFAULT_THEME = {"theme": "light", "background": "#FFFFFF", "foreground": "#000000"}


@dataclass
class SessionEntry:
    """A registered page: one per browser session (a module page or the
    dashboard page).

    Attributes
    ----------
    token
        The id of the page's root session.
    shared_id
        The id shared by the pages of one dashboard window (``?shared_id=``).
    namespace
        The module the page shows; empty until a module session registers.
    url
        The page's query string, with its ``?``.
    registered_at
        When the page registered.
    """

    token: str
    shared_id: str
    namespace: str
    url: str
    registered_at: datetime
    _events: dict[str, reactive.Value[object]] = field(
        default_factory=dict, init=False, repr=False
    )

    def _event(self, key: str) -> reactive.Value[object]:
        value = self._events.get(key)
        if value is None:
            value = self._events[key] = reactive.Value(None)
        return value


def _session(session: Session | None, function: str) -> Session:
    if session is None:
        session = get_current_session()
    if session is None:
        raise RuntimeError(f"{function}() works in server code, or with session=")
    return session


def _app(session: Session) -> App:
    app = getattr(session.app, "shidashi", None)
    if app is None:
        raise TypeError("shidashi's events need a session of a shidashi.App")
    return cast("App", app)


def register_session(session: Session | None = None) -> SessionEntry:
    """The registry entry of the session's page; the first call makes it.

    The entry reads the page's ``shared_id``, follows the events that the
    browser reports (``get_theme()`` reads the theme ones; the page is asked
    for its theme now), and leaves the registry when the session ends.
    ``run_module()`` registers each module page, so module code rarely needs
    to call it.
    """
    session = _session(session, "register_session")
    app = _app(session)
    root = session.root_scope()
    namespace = str(session.ns)
    entry = app._sessions.get(root.id)
    if entry is not None:
        if namespace:
            entry.namespace = namespace
        return entry

    with reactive.isolate():
        url = str(root.clientdata.url_search())
    entry = SessionEntry(
        token=root.id,
        shared_id=parse_query(url)[1],
        namespace=namespace,
        url=url,
        registered_at=datetime.now().astimezone(),
    )
    app._sessions[root.id] = entry
    browser_event = root.input[_EVENT_INPUT]

    # R: the "session events" observer
    @reactive.effect(session=root)
    def _browser_event() -> None:
        event = browser_event()
        if not isinstance(event, dict):
            return
        kind = event.get("type")
        if isinstance(kind, str) and kind:
            entry._event(kind).set(event.get("message"))

    def forget() -> None:
        app._sessions.pop(root.id, None)

    send(session, "shidashi.get_theme", {})
    root.on_ended(forget)
    return entry


def fire_event(
    key: str, value: object, session: Session | None = None, global_: bool = False
) -> None:
    """Set the event ``key`` of the session's page to ``value``; with
    ``global_``, also of the other open pages of the same dashboard window
    (the same ``shared_id``). ``get_event()`` reads it."""
    session = _session(session, "fire_event")
    entry = register_session(session)
    entry._event(key).set(value)
    if global_:
        for other in list(_app(session)._sessions.values()):
            if other is not entry and other.shared_id == entry.shared_id:
                other._event(key).set(value)


def get_event(key: str, session: Session | None = None, default: object = None) -> object:
    """The value of the event ``key`` of the session's page, or ``default``
    while it has none. A reactive read: code that reads it runs again when
    the event fires. Outside server code it is ``default``."""
    if session is None:
        session = get_current_session()
    if session is None:
        return default
    value = register_session(session)._event(key)()
    return default if value is None else value


def get_theme(session: Session | None = None) -> dict[str, str]:
    """The page's theme as the browser reports it: ``theme`` (``"light"`` or
    ``"dark"``), ``background`` and ``foreground`` colors. A reactive read."""
    return cast("dict[str, str]", get_event("theme.changed", session, dict(_DEFAULT_THEME)))


def current_module(session: Session | None = None) -> dict[str, str | None] | None:
    """The module that the session's page shows, as modules.yaml describes it:
    ``id``, ``group``, ``label``, ``icon``, ``badge`` and ``url``; ``None``
    on the dashboard page or outside server code."""
    if session is None:
        session = get_current_session()
    if session is None:
        return None
    root = session.root_scope()
    with reactive.isolate():
        module_id, _ = parse_query(str(root.clientdata.url_search()))
    if module_id is None:
        return None
    return module_info(read_settings(_app(session).root), module_id)
