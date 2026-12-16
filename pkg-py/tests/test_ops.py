"""Events and operations: the session registry, fire_event() and get_event()
within a page and across the pages of one dashboard window, the browser's
events, current_module(), the operations that change the page (the messages
of R's functions of the same names), and shiny_progress()."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from shiny import reactive, ui
from shiny.module import ResolvedId

import shidashi
from _helpers import custom, load_app, make_session, run_in_session


def _event_input(session):
    return session.input[ResolvedId("@shidashi_event@")]


def test_register_session_reads_shared_id_and_sends_get_theme(template_app):
    session, conn = make_session(template_app, "module=getstarted&shared_id=AbC_1")
    entries = []
    run_in_session(session, lambda: entries.append(shidashi.register_session()))
    (entry,) = entries
    assert entry.token == session.id
    assert entry.shared_id == "abc_1"
    assert entry.url == "?module=getstarted&shared_id=AbC_1"
    assert entry.namespace == ""
    assert template_app._sessions == {session.id: entry}
    assert custom(conn, "shidashi.get_theme") == [{}]
    # again: the same entry, and nothing sent
    run_in_session(session, lambda: entries.append(shidashi.register_session()))
    assert entries[1] is entry
    assert len(custom(conn, "shidashi.get_theme")) == 1


def test_run_module_registers_the_module_session(template_app):
    session, _ = make_session(template_app, "module=getstarted&shared_id=abc")
    run_in_session(session, lambda: shidashi.run_module(session))
    (entry,) = template_app._sessions.values()
    assert entry.namespace == "getstarted"
    assert entry.shared_id == "abc"


def test_fire_and_get_event_in_one_session(template_app):
    session, _ = make_session(template_app, "shared_id=abc")
    seen = []

    def server() -> None:
        @reactive.effect
        def _():
            seen.append(shidashi.get_event("demo.key", default="none"))

    run_in_session(session, server)
    assert seen == ["none"]
    run_in_session(session, lambda: shidashi.fire_event("demo.key", 1))
    assert seen == ["none", 1]
    # outside server code there is no session: the default
    assert shidashi.get_event("demo.key", default="x") == "x"


def test_global_event_reaches_same_shared_id_only(template_app):
    sessions = {
        "a": make_session(template_app, "module=getstarted&shared_id=one")[0],
        "b": make_session(template_app, "shared_id=one")[0],
        "c": make_session(template_app, "shared_id=two")[0],
    }
    values: dict[str, object] = {}

    def watch(name: str):
        def server() -> None:
            @reactive.effect
            def _():
                values[name] = shidashi.get_event("k")

        return server

    for name, session in sessions.items():
        run_in_session(session, watch(name))
    run_in_session(sessions["a"], lambda: shidashi.fire_event("k", "local"))
    assert values == {"a": "local", "b": None, "c": None}
    run_in_session(sessions["a"], lambda: shidashi.fire_event("k", "everywhere", global_=True))
    assert values == {"a": "everywhere", "b": "everywhere", "c": None}


def test_ended_session_leaves_registry(template_app):
    one, _ = make_session(template_app, "shared_id=abc")
    two, _ = make_session(template_app, "shared_id=abc")
    run_in_session(one, shidashi.register_session)
    run_in_session(two, shidashi.register_session)
    assert set(template_app._sessions) == {one.id, two.id}
    asyncio.run(one.close())
    assert set(template_app._sessions) == {two.id}
    # a global event no longer reaches the ended session
    run_in_session(two, lambda: shidashi.fire_event("k", 1, global_=True))


def test_browser_event_input_sets_event(template_app):
    session, _ = make_session(template_app, "shared_id=abc")
    themes = []

    def server() -> None:
        shidashi.register_session()

        @reactive.effect
        def _():
            themes.append(shidashi.get_theme())

    run_in_session(session, server)
    assert themes == [{"theme": "light", "background": "#FFFFFF", "foreground": "#000000"}]
    dark = {"theme": "dark", "background": "#343a40", "foreground": "#FFFFFF"}
    event = {"type": "theme.changed", "message": dark, "shared_id": "abc", "private_id": "p"}
    run_in_session(session, lambda: _event_input(session)._set(event))
    assert themes[-1] == dark
    # an event without a usable type changes nothing
    for bad in ({"type": "", "message": 1}, {"message": 1}, "text", {"type": ["a"]}):
        run_in_session(session, lambda bad=bad: _event_input(session)._set(bad))
    assert themes[-1] == dark
    assert len(themes) == 2


def test_register_session_needs_a_shidashi_app():
    from shiny import App, ui
    from shiny.session._session import AppSession

    from _helpers import RecordingConnection

    session = AppSession(App(ui.page_fluid(), None), "plain", RecordingConnection())
    try:
        run_in_session(session, shidashi.register_session)
    except TypeError as error:
        assert "shidashi.App" in str(error)
    else:
        raise AssertionError("register_session() accepted a plain shiny.App")


def test_current_module(make_template):
    settings = (
        "groups:\n  Cards:\n    icon: clone\n"
        "modules:\n"
        "  card:\n    group: Cards\n    label: Cards\n    icon: square\n    extra: 1\n"
        "  demo:\n    group: Nope\n"
    )
    app = load_app(make_template({"modules.yaml": settings}))
    infos = []
    for query in ("module=card&shared_id=abc", "module=demo", "", "module=nope"):
        session, _ = make_session(app, query)
        run_in_session(session, lambda: infos.append(shidashi.current_module()))
    # R: module_info(); a group that groups: does not list is NA
    assert infos == [
        {
            "id": "card",
            "group": "Cards",
            "label": "Cards",
            "icon": "square",
            "badge": "",
            "url": "/?extra=1&module=card",
        },
        {"id": "demo", "group": None, "label": "", "icon": "", "badge": "", "url": "/?module=demo"},
        None,
        None,
    ]


# ---- Operations ----


def _sent(app, fn: Callable[[], object]) -> list[tuple[str, Any]]:
    """The custom messages that ``fn`` sends from the module session ``mod``."""
    session, conn = make_session(app)
    run_in_session(session.make_scope("mod"), fn)
    return [(type, payload) for m in conn.messages for type, payload in m.get("custom", {}).items()]


BADGE = "#mod-b.shidashi-card-badge"
RECALCULATE = ".shidashi-button-recalculate.shidashi-card-badge"

OPERATIONS: dict[str, tuple[Callable[[], object], list[tuple[str, Any]]]] = {
    "card_operate-id": (
        lambda: shidashi.card_operate("x", method="toggleMaximize"),
        [("shidashi.cardwidget", {"method": "toggleMaximize", "inputId": "mod-x"})],
    ),
    "card_operate-title": (
        lambda: shidashi.card_operate(title="Card A"),
        [("shidashi.cardwidget", {"method": "collapse", "title": "Card A"})],
    ),
    "card2_open": (
        lambda: shidashi.card2_open("x"),
        [
            (
                "shidashi.card2widget",
                {"selector": "#mod-x:not(.direct-chat-contacts-open) .card-tools>.btn-tool.card2-switch"},
            )
        ],
    ),
    "card2_close": (
        lambda: shidashi.card2_close("x"),
        [
            (
                "shidashi.card2widget",
                {"selector": "#mod-x.direct-chat-contacts-open .card-tools>.btn-tool.card2-switch"},
            )
        ],
    ),
    "card2_toggle": (
        lambda: shidashi.card2_toggle("x"),
        [("shidashi.card2widget", {"selector": "#mod-x .card-tools>.btn-tool.card2-switch"})],
    ),
    "card_tabset_insert": (
        lambda: shidashi.card_tabset_insert("x", "Tab 3", ui.tags.p("New"), active=False),
        [
            (
                "shidashi.card_tabset_insert",
                {
                    "inputId": "mod-x",
                    "title": "Tab 3",
                    "body": "<p>New</p>",
                    "active": False,
                    "notify_on_failure": True,
                },
            )
        ],
    ),
    "card_tabset_remove": (
        lambda: shidashi.card_tabset_remove("x", "Tab 3", notify_on_failure=False),
        [
            (
                "shidashi.card_tabset_remove",
                {"inputId": "mod-x", "title": "Tab 3", "notify_on_failure": False},
            )
        ],
    ),
    "card_tabset_activate": (
        lambda: shidashi.card_tabset_activate("x", "Tab 1"),
        [
            (
                "shidashi.card_tabset_activate",
                {"inputId": "mod-x", "title": "Tab 1", "notify_on_failure": True},
            )
        ],
    ),
    "set_card_badge-id": (
        lambda: shidashi.set_card_badge(
            id="b", text="Done", add_class="bg-success", remove_class="bg-yellow"
        ),
        [
            ("shidashi.set_html", {"selector": BADGE, "content": "Done"}),
            ("shidashi.add_class", {"selector": BADGE, "class": "bg-success"}),
            ("shidashi.remove_class", {"selector": BADGE, "class": "bg-yellow"}),
        ],
    ),
    "set_card_badge-class": (
        lambda: shidashi.set_card_badge(class_="mine", text="1"),
        [("shidashi.set_html", {"selector": ".mine.shidashi-card-badge", "content": "1"})],
    ),
    "set_card_badge-all": (
        lambda: shidashi.set_card_badge(text="1"),
        [("shidashi.set_html", {"selector": ".shidashi-card-badge", "content": "1"})],
    ),
    "enable_recalculate_badge": (
        lambda: shidashi.enable_recalculate_badge(),
        [
            ("shidashi.set_html", {"selector": RECALCULATE, "content": "Recalculate needed"}),
            *[
                ("shidashi.add_class", {"selector": RECALCULATE, "class": name})
                for name in ["btn", "btn-default", "shidashi-button", "bg-yellow", "shidashi-button-recalculate"]
            ],
            ("shidashi.remove_class", {"selector": RECALCULATE, "class": "disabled"}),
        ],
    ),
    "disable_recalculate_badge": (
        lambda: shidashi.disable_recalculate_badge(),
        [
            ("shidashi.set_html", {"selector": RECALCULATE, "content": "Up-to-date"}),
            ("shidashi.add_class", {"selector": RECALCULATE, "class": "disabled"}),
            *[
                ("shidashi.remove_class", {"selector": RECALCULATE, "class": name})
                for name in ["btn", "btn-default", "shidashi-button", "bg-yellow"]
            ],
        ],
    ),
    "flip": (lambda: shidashi.flip("x"), [("shidashi.box_flip", {"inputId": "mod-x"})]),
    "accordion_operate-id": (
        lambda: shidashi.accordion_operate("acc", item_id="i", method="collapse"),
        [
            (
                "shidashi.accordion",
                {
                    "selector": "#mod-acc .card-accordion-item#mod-i-accordion-header .card-accordion-title",
                    "method": "collapse",
                },
            )
        ],
    ),
    "accordion_operate-title": (
        lambda: shidashi.accordion_operate("acc", item_title="Item 1"),
        [
            (
                "shidashi.accordion",
                {"selector": "#mod-acc .card-accordion-header [data-title='Item 1']", "method": "expand"},
            )
        ],
    ),
    "drawer_open": (lambda: shidashi.drawer_open(), [("shidashi.drawer_open", {})]),
    "drawer_close": (lambda: shidashi.drawer_close(), [("shidashi.drawer_close", {})]),
    "drawer_toggle": (lambda: shidashi.drawer_toggle(), [("shidashi.drawer_toggle", {})]),
    "open_url": (
        lambda: shidashi.open_url("https://example.com"),
        [("shidashi.open_url", {"url": "https://example.com", "target": "_blank"})],
    ),
    "add_class": (
        lambda: shidashi.add_class("#a", "hidden"),
        [("shidashi.add_class", {"selector": "#a", "class": "hidden"})],
    ),
    "remove_class": (
        lambda: shidashi.remove_class(".b", "hidden"),
        [("shidashi.remove_class", {"selector": ".b", "class": "hidden"})],
    ),
    "reset_output": (
        lambda: shidashi.reset_output("out"),
        [("shidashi.reset_output", {"outputId": "mod-out", "message": "This output has been reset"})],
    ),
}


@pytest.mark.parametrize("name", list(OPERATIONS))
def test_operation_payloads(template_app, name):
    operation, expected = OPERATIONS[name]
    assert _sent(template_app, operation) == expected


def test_set_card_badge_never_removes_output_status(template_app):
    sent = _sent(
        template_app,
        lambda: shidashi.set_card_badge(id="b", remove_class="shidashi-output-status bg-yellow"),
    )
    assert sent == [("shidashi.remove_class", {"selector": BADGE, "class": "bg-yellow"})]


def test_card_tabset_insert_body_has_module_ids(template_app):
    sent = _sent(
        template_app,
        lambda: shidashi.card_tabset_insert("x", "Tab", shidashi.ui.output_progress("prog")),
    )
    assert 'id="mod-prog"' in sent[0][1]["body"]


def test_operations_need_a_session():
    with pytest.raises(RuntimeError, match="no session"):
        shidashi.flip("x")
    # as in R, a badge without a session is left alone
    assert shidashi.set_card_badge(text="x") is None


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        (lambda: shidashi.card_operate(), "id or title"),
        (lambda: shidashi.card_operate("x", method="shrink"), "method"),  # type: ignore[arg-type]
        (lambda: shidashi.accordion_operate("acc"), "item_id or item_title"),
        (lambda: shidashi.accordion_operate("acc", item_id="i", method="open"), "method"),  # type: ignore[arg-type]
    ],
)
def test_operation_arguments_are_checked(operation, message):
    with pytest.raises(ValueError, match=message):
        operation()


# ---- shiny_progress() ----


def test_shiny_progress_output_mode_messages(template_app):
    session, conn = make_session(template_app)
    state: dict[str, object] = {}

    def run() -> None:
        progress = shidashi.shiny_progress("T", max=3, output_id="prog")
        progress.inc("a")
        progress.inc("b")
        state["value"] = progress.get_value()
        progress.close()
        state["closed"] = progress.is_closed()
        progress.reset("again", message="U", value=1)

    run_in_session(session.make_scope("mod"), run)
    sent = custom(conn, "shidashi.set_progress")
    assert sent == [
        {"outputId": "mod-prog", "value": 1, "max": 3, "description": "T - a"},
        {"outputId": "mod-prog", "value": 2, "max": 3, "description": "T - b"},
        {"outputId": "mod-prog", "value": 3, "max": 3, "description": "Finished"},
        {"outputId": "mod-prog", "value": 1, "max": 3, "description": "U - again"},
    ]
    assert state == {"value": 2, "closed": True}


def test_shiny_progress_quiet_logs():
    # without a session, the progress is written to the console (here: log)
    lines: list[str] = []
    progress = shidashi.shiny_progress("T", max=2, log=lines.append)
    progress.inc("a")
    progress.inc("b", message="U")
    progress.close()
    assert lines == ["[T]: initializing...", "[T]: a (1 out of 2)", "[U]: b (2 out of 2)", "Finished"]
    with pytest.raises(RuntimeError, match="closed"):
        progress.inc("c")
    # quiet: nothing
    quiet: list[str] = []
    progress = shidashi.shiny_progress("T", quiet=True, log=quiet.append)
    progress.inc("a")
    progress.close()
    assert quiet == []
    assert progress.get_value() == 1


def test_shiny_progress_quiet_in_a_session_sends_nothing(template_app):
    session, conn = make_session(template_app)
    run_in_session(
        session, lambda: shidashi.shiny_progress("T", quiet=True, output_id="prog").inc("a")
    )
    assert conn.messages == []


def test_shiny_progress_context_manager_closes(template_app):
    session, conn = make_session(template_app)

    def run() -> None:
        with (
            pytest.raises(ValueError, match="stop"),
            shidashi.shiny_progress("T", max=2, output_id="prog") as progress,
        ):
            progress.inc("a")
            raise ValueError("stop")
        # closing twice sends "Finished" once
        with shidashi.shiny_progress("V", max=1, output_id="prog") as progress:
            progress.close()

    run_in_session(session.make_scope("mod"), run)
    descriptions = [p["description"] for p in custom(conn, "shidashi.set_progress")]
    assert descriptions == ["T - a", "Finished", "Finished"]


def test_shiny_progress_without_output_uses_shiny_progress(template_app):
    session, conn = make_session(template_app)
    values: list[float] = []

    def run() -> None:
        with shidashi.shiny_progress("T", max=4) as progress:
            progress.inc("a")
            values.append(progress.get_value())

    run_in_session(session, run)
    sent = [m["progress"] for m in conn.messages if "progress" in m]
    assert [m["type"] for m in sent] == ["open", "update", "update", "close"]
    assert sent[1]["message"]["message"] == "T"
    assert sent[1]["message"]["detail"] == "Initializing..."
    assert sent[2]["message"]["detail"] == "a"
    assert sent[2]["message"]["value"] == 0.25
    assert values == [1]
