"""The session registry, and events within a page and across the pages of a
dashboard window (R: R/session-events.R)."""

from datetime import datetime

from htmltools import TagList
from shiny import Inputs, Outputs, Session, reactive, render, ui

import shidashi
from shidashi.ui import card, card_tool, html_highlight_code

# ---------------------------------------------------------------------------
# Section 1: the session registry
# ---------------------------------------------------------------------------


def ui_session_info() -> TagList:
    return TagList(
        ui.h3("Session Registry", class_="shidashi-anchor mt-0"),
        ui.p(
            ui.tags.code("shidashi.register_session()"),
            " stores the session of each page in the App's registry, keyed by ",
            "the root session's id (",
            ui.tags.code("session.root_scope().id"),
            "). The registry entry holds the ",
            ui.tags.code("shared_id"),
            " (resolved from the URL query string or auto-generated), the module ",
            "namespace, the page's URL, and a reactive event bus.",
            class_="inline-all",
        ),
        ui.row(
            ui.column(
                6,
                card(
                    "Registry Entry for This Session",
                    ui.div(
                        ui.p(
                            "The entry below is what ",
                            ui.tags.code("shidashi.register_session()"),
                            " returns; ",
                            ui.tags.code("run_module()"),
                            " registered this page before the module's server code ran.",
                            class_="inline-all",
                        ),
                        ui.output_code("session_entry_info"),
                    ),
                    class_body="min-height-200",
                    tools=card_tool(widget="collapse"),
                    footer=ui.input_action_button(
                        "refresh_entry", "Refresh", class_="btn-sm btn-outline-primary"
                    ),
                ),
            ),
            ui.column(
                6,
                card(
                    "register_session() \u2014 shared_id resolution",
                    ui.div(
                        ui.p(
                            ui.tags.code("shidashi.register_session()"),
                            " reads ",
                            ui.tags.code("shared_id"),
                            " directly from the URL query string ",
                            "(`?shared_id=my_id`) or generates a random string. ",
                            "It is stored in the registry entry, as ",
                            ui.tags.code("shidashi.register_session().shared_id"),
                            ".",
                            class_="inline-all",
                        ),
                        html_highlight_code(
                            """
                            # In module server code:
                            entry = shidashi.register_session()
                            # entry.shared_id is resolved from:
                            #   1. ?shared_id= query param (URL)
                            #   2. auto-generated random string
                            shidashi.fire_event("demo.ping", {"ts": datetime.now()})
                            """,
                            hover="overflow-auto",
                        ),
                    ),
                    class_body="min-height-200",
                    tools=card_tool(widget="collapse"),
                ),
            ),
        ),
    )


# ---------------------------------------------------------------------------
# Section 2: local events
# ---------------------------------------------------------------------------


def ui_local_events() -> TagList:
    return TagList(
        ui.hr(),
        ui.h3("Local Events", class_="shidashi-anchor"),
        ui.p(
            ui.tags.code("shidashi.fire_event(key, value)"),
            " stores a reactive value on the current session's event bus. ",
            ui.tags.code("shidashi.get_event(key)"),
            " reads it back within a reactive context. ",
            "Events are scoped to the session by default (",
            ui.tags.code("global_=False"),
            ").",
            class_="inline-all",
        ),
        ui.row(
            ui.column(
                6,
                card(
                    "fire_event / get_event",
                    ui.div(
                        html_highlight_code(
                            """
                            shidashi.fire_event("my.key", {"value": 42, "ts": datetime.now()})
                            event = shidashi.get_event("my.key")
                            event["value"]  # 42
                            """,
                            hover="overflow-auto",
                        ),
                        ui.hr(),
                        ui.row(
                            ui.column(
                                6, ui.input_numeric("local_value", "Value to send", value=1, min=1)
                            ),
                            ui.column(6, ui.input_text("local_key", "Event key", value="demo.local")),
                        ),
                    ),
                    class_body="min-height-250",
                    tools=card_tool(widget="collapse"),
                    footer=ui.row(
                        ui.column(
                            6,
                            ui.input_action_button(
                                "fire_local", "fire_event()", class_="btn-sm btn-primary w-100"
                            ),
                        ),
                        ui.column(
                            6,
                            ui.input_action_button(
                                "read_local", "get_event()", class_="btn-sm btn-outline-secondary w-100"
                            ),
                        ),
                    ),
                ),
            ),
            ui.column(
                6,
                card(
                    "Local Event Log",
                    ui.output_code("local_event_log"),
                    class_body="height-300 overflow-auto",
                    tools=card_tool(widget="collapse"),
                ),
            ),
        ),
    )


# ---------------------------------------------------------------------------
# Section 3: global (cross-tab) events
# ---------------------------------------------------------------------------


def ui_global_events() -> TagList:
    return TagList(
        ui.hr(),
        ui.h3("Global Events (Cross-Tab Broadcasting)", class_="shidashi-anchor"),
        ui.p(
            "When ",
            ui.tags.code("global_=True"),
            " is passed to ",
            ui.tags.code("shidashi.fire_event()"),
            ", the event is propagated to ",
            ui.tags.em("all"),
            " live sessions that share the same ",
            ui.tags.code("shared_id"),
            ". Open this module in a second browser tab ",
            "and click the button \u2014 both tabs will receive the event.",
            class_="inline-all",
        ),
        ui.p(
            "Tabs share a ",
            ui.tags.code("shared_id"),
            " when they open the same ",
            "shidashi dashboard URL. You can also pin a specific ",
            ui.tags.code("shared_id"),
            " via the URL query string: ",
            ui.tags.code("?shared_id=your_id"),
            ".",
            class_="inline-all text-muted",
        ),
        ui.row(
            ui.column(
                6,
                card(
                    "Broadcast a Global Event",
                    ui.div(
                        html_highlight_code(
                            """
                            shidashi.fire_event(
                                "global.ping",
                                {"message": "Hello from another tab!", "ts": datetime.now()},
                                global_=True,  # broadcast to all tabs with same shared_id
                            )
                            """,
                            hover="overflow-auto",
                        ),
                        ui.hr(),
                        ui.input_text(
                            "global_message", "Message to broadcast", value="Hello from this tab!"
                        ),
                        ui.div(
                            "Shared ID: ",
                            ui.output_text("shared_id_display", inline=True),
                            class_="text-muted small mt-2",
                        ),
                    ),
                    class_body="min-height-250",
                    tools=card_tool(widget="collapse"),
                    footer=ui.input_action_button(
                        "fire_global",
                        "Broadcast: fire_event(global_=True)",
                        class_="btn-sm btn-warning w-100",
                    ),
                ),
            ),
            ui.column(
                6,
                card(
                    "Received Global Events",
                    ui.div(
                        ui.p(
                            "This panel updates reactively whenever a ",
                            ui.tags.code("global.ping"),
                            " event arrives \u2014 on any tab.",
                            class_="text-muted small inline-all",
                        ),
                        ui.output_code("global_event_log"),
                    ),
                    class_body="height-300 overflow-auto",
                    tools=card_tool(widget="collapse"),
                ),
            ),
        ),
    )


# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------


def _time(event: dict[object, object]) -> str:
    """The event's ``ts`` as hours, minutes and seconds."""
    ts = event.get("ts")
    return f"{ts:%H:%M:%S}" if isinstance(ts, datetime) else "?"


def server_session_events(input: Inputs, output: Outputs, session: Session) -> None:
    # the logs are lists of lines, newest last
    local_log: reactive.value[list[str]] = reactive.value([])
    global_log: reactive.value[list[str]] = reactive.value([])

    # ---- Section 1: session registry info ----------------------------------

    @render.code
    def session_entry_info() -> str:
        input.refresh_entry()
        entry = shidashi.register_session()
        return "\n".join(
            [
                f"token:      {entry.token}",
                f"shared_id:  {entry.shared_id}",
                f"namespace:  {entry.namespace}",
                f"url:        {entry.url}",
                f"registered: {entry.registered_at:%Y-%m-%d %H:%M:%S}",
            ]
        )

    # ---- Section 2: local events -------------------------------------------

    @render.text
    def shared_id_display() -> str:
        return shidashi.register_session().shared_id

    @shidashi.effect
    @reactive.event(input.fire_local)
    def fire_local() -> None:
        key = input.local_key().strip()
        if not key:
            shidashi.show_notification("Event key must not be empty.", type="warning")
            return
        value = input.local_value()
        value = None if value is None else int(value)
        shidashi.fire_event(key, {"value": value, "ts": datetime.now()})
        local_log.set([*local_log(), f"[{datetime.now():%H:%M:%S}] fired '{key}' = {value}"])

    @shidashi.effect
    @reactive.event(input.read_local)
    def read_local() -> None:
        key = input.local_key().strip()
        if not key:
            shidashi.show_notification("Event key must not be empty.", type="warning")
            return
        event = shidashi.get_event(key)
        if event is None:
            result = "None (not yet fired)"
        elif isinstance(event, dict):
            result = f"value={event.get('value', '?')} ts={_time(event)}"
        else:
            result = repr(event)
        local_log.set([*local_log(), f"[{datetime.now():%H:%M:%S}] get_event('{key}') -> {result}"])

    @render.code
    def local_event_log() -> str:
        log = local_log()
        if not log:
            return "(no events yet \u2014 fire one above)"
        return "\n".join(reversed(log))

    # ---- Section 3: global events ------------------------------------------

    @shidashi.effect
    @reactive.event(input.fire_global)
    def fire_global() -> None:
        message = input.global_message().strip() or "(empty message)"
        shidashi.fire_event(
            "global.ping",
            {
                "message": message,
                "ts": datetime.now(),
                "from_tab": shidashi.register_session().token,
            },
            global_=True,
        )

    # React to the global.ping event arriving on this session
    @shidashi.effect
    def receive_global() -> None:
        event = shidashi.get_event("global.ping")
        if not isinstance(event, dict):
            return
        line = '[{}] from_tab={} | "{}"'.format(
            _time(event) if "ts" in event else f"{datetime.now():%H:%M:%S}",
            str(event.get("from_tab", "?"))[:8],
            event.get("message", "(no message)"),
        )
        # isolate() keeps global_log from being a reactive dependency of this
        # effect: without it, writing global_log would run this effect again,
        # in an endless loop
        with reactive.isolate():
            global_log.set([*global_log(), line])

    @render.code
    def global_event_log() -> str:
        log = global_log()
        if not log:
            return "(no global events yet \u2014 click broadcast above, or open a second tab)"
        return "\n".join(reversed(log))
