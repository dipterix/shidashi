"""App: routing a request to a page, error pages, and starting a module's
server."""

from __future__ import annotations

import ast
import asyncio
import logging
import re
import sys
from pathlib import Path

import pytest
from htmltools import html_escape
from shiny import req, ui
from shiny._connection import MockConnection
from shiny.reactive._reactives import Effect_
from shiny.session import session_context
from shiny.session._session import AppSession
from shiny.types import NotifyException, SafeException

import shidashi
from _helpers import custom, load_app, make_session, render, run_in_session
from shidashi._app import module_to_run
from shidashi._template import current_templates

DEMO_YAML = 'modules:\n  demo:\n    label: "Demo Page"\n'

DEMO_MODULE = """\
from shiny import module, render, ui

CALLS = []


@module.ui
def module_ui():
    return ui.input_text("x", "X")


@module.server
def module_server(input, output, session):
    CALLS.append(str(session.ns))

    @render.text
    def y():
        return "y"
"""

BROKEN_UI = """\
from shiny import module


@module.ui
def module_ui():
    raise RuntimeError("boom")


@module.server
def module_server(input, output, session):
    pass
"""


SERVER_ERROR = """\
from shiny import module, ui


@module.ui
def module_ui():
    return ui.div()


@module.server
def module_server(input, output, session):
    raise RuntimeError("server boom")
"""

EFFECT_ERROR = """\
import shidashi
from shiny import module, ui


@module.ui
def module_ui():
    return ui.div()


@module.server
def module_server(input, output, session):
    @shidashi.effect
    def _():
        raise RuntimeError("effect failed")
"""

NO_SERVER = """\
from shiny import module, ui


@module.ui
def module_ui():
    return ui.div()
"""


def _demo(make_template, **files: str):
    return make_template(
        {"modules.yaml": DEMO_YAML, "modules/demo/module.py": DEMO_MODULE, **files}
    )


def test_index_page(template_app):
    html = render(template_app, "")
    assert '<body class="overflow-hidden dark-mode shidashi-drawer-no-overlay">' in html
    # ui.page_html() adds jQuery and Shiny; the page must not add them again
    assert len(re.findall(r'<script[^>]*src="[^"]*/jquery[^"/]*\.js"', html)) == 1
    assert html.count("shiny.min.js") == 1
    assert re.search(r'<link[^>]*bootstrap-5[^>]*\.css', html)
    assert "font-awesome-6.5.2/css/all.min.css" in html
    assert 'shiny-module="getstarted"' in html


def test_module_page_uses_shared_frame(make_template):
    html = render(load_app(_demo(make_template)), "module=demo&shared_id=abc")
    assert "<title>Demo Page</title>" in html
    assert 'id="demo-x"' in html
    assert 'id="demo-shidashi_drawer"' in html
    assert '<body class="dark-mode">' in html


def test_module_page_uses_own_frame(template_app):
    html = render(template_app, "module=page500&shared_id=abc")
    assert "<title>Error 500</title>" in html
    assert "Internal Server Error" in html
    assert "shidashi-drawer" not in html


@pytest.mark.parametrize(
    "value", ["nope", "../app", "1abc", "getstarted%2F..", "Getstarted", "Page500"]
)
def test_module_query_values_that_are_not_modules_give_404(template_app, value):
    html = render(template_app, f"module={value}&shared_id=abc")
    assert "404 Error Page" in html
    assert not [name for name in sys.modules if name.startswith("modules.")]


def test_module_ui_error_gives_500_and_next_request_works(make_template, caplog):
    app = load_app(_demo(make_template, **{"modules/demo/module.py": BROKEN_UI}))
    with caplog.at_level(logging.ERROR, logger="shidashi"):
        html = render(app, "module=demo&shared_id=abc")
    assert "500 Error Page" in html
    assert "boom" in html
    assert "Traceback" in html
    assert [r.name for r in caplog.records] == ["shidashi"]
    assert 'shiny-module="demo"' in render(app, "")


def test_module_syntax_error_gives_500(make_template):
    app = load_app(_demo(make_template, **{"modules/demo/module.py": "def (\n"}))
    html = render(app, "module=demo&shared_id=abc")
    assert "500 Error Page" in html
    assert "SyntaxError" in html


@pytest.mark.parametrize(
    ("path", "text", "expected", "page_500"),
    [
        ("views/module-ui.html", "{{ headContent() }}{{ nope() }}", "nope", True),
        ("views/module-ui.html", "{{ shidashi::include_view('missing.html') }}", "missing.html", True),
        # the 500 page includes the footer too, so only the minimal page is left
        ("views/footer.html", "{{ nope }}", "nope", False),
    ],
)
def test_template_errors_give_500(make_template, path, text, expected, page_500):
    app = load_app(_demo(make_template, **{path: text}))
    html = render(app, "module=demo&shared_id=abc")
    assert expected in html
    assert ("500 Error Page" in html) is page_500
    assert "Traceback" in html


def test_frame_without_head_content_gives_500(make_template):
    frame = "<html><body>{{ module_title() }}</body></html>"
    app = load_app(_demo(make_template, **{"views/module-ui.html": frame}))
    html = render(app, "module=demo&shared_id=abc")
    assert "500 Error Page" in html
    assert "must call headContent() in its &lt;head&gt;" in html


def test_unsupported_construct_gives_500_naming_file_and_line(make_template):
    frame = "{{ headContent() }}\n{{ x[1] }}"
    app = load_app(_demo(make_template, **{"views/module-ui.html": frame}))
    html = render(app, "module=demo&shared_id=abc")
    assert "500 Error Page" in html
    assert "views/module-ui.html, line 2: `[` is not supported in templates" in html


def test_rave_style_include_with_env(make_template):
    frame = '{{ headContent() }}{{ shidashi::include_view("500.html", .env = list(error = "E1")) }}'
    app = load_app(_demo(make_template, **{"views/module-ui.html": frame}))
    html = render(app, "module=demo&shared_id=abc")
    assert "<p>E1</p>" in html
    assert "Traceback" not in html


def test_page_variables_match_r(make_template):
    frame = (
        "{{ headContent() }}[{{ .request$QUERY_STRING }}|{{ .request$PATH_INFO }}"
        "|{{ .request$REQUEST_METHOD }}|{{ .shared_id }}|{{ .module_id }}|{{ ns('x') }}]"
    )
    app = load_app(_demo(make_template, **{"views/module-ui.html": frame}))
    html = render(app, "module=demo&shared_id=abc")
    assert "[?module=demo&amp;shared_id=abc|/|GET|abc|demo|demo-x]" in html


def test_missing_404_view_gives_minimal_page(make_template, tmp_path):
    root = make_template({})
    (root / "views" / "404.html").unlink()
    html = render(load_app(root), "module=nope")
    assert "Page not found (404)" in html


def test_app_needs_index_html(tmp_path):
    with pytest.raises(ValueError, match="index.html"):
        shidashi.App(tmp_path)


def test_app_rejects_bad_module_folders(make_template):
    root = make_template({"modules/bad-name/module-ui.html": ""})
    with pytest.raises(ValueError, match="bad-name"):
        shidashi.App(root)


def test_module_to_run(builtin_root):
    assert module_to_run(builtin_root, "?module=page500&shared_id=x") == "page500"
    for search in ["", "?module=nope", "?module=../x", "?module=Page500"]:
        assert module_to_run(builtin_root, search) is None


def test_run_module_starts_the_module(make_template):
    app = load_app(_demo(make_template))
    session, _ = _run_demo(app)
    outputs = session.output._outputs
    # the default drawer text, and the module's own server
    assert "demo-shidashi_drawer" in outputs
    assert "demo-y" in outputs
    assert sys.modules["modules.demo.module"].CALLS == ["demo"]


def test_current_templates_in_a_session(template_app):
    session = AppSession(template_app.shiny, "test", MockConnection())
    with session_context(session):
        assert current_templates() is template_app.templates


def test_run_module_on_index_page_does_nothing(template_app):
    session, conn = make_session(template_app, "")
    run_in_session(session, lambda: shidashi.run_module(session))
    assert not session.output._outputs
    assert conn.messages == []
    assert template_app._sessions == {}


def test_builtin_template():
    root = shidashi.builtin_template()
    assert (root / "index.html").is_file()
    assert root.name == "bslib-bare"


def test_no_runtime_imports_from_private_shiny_modules():
    """The package uses only public py-shiny and htmltools API when it runs: a
    new release may move private modules. Imports for type hints go under
    TYPE_CHECKING."""
    package = Path(shidashi.__file__).parent
    private = []
    for path in sorted(package.rglob("*.py")):
        if "builtin-templates" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for statement in tree.body:
            if isinstance(statement, ast.If) and ast.unparse(statement.test) == "TYPE_CHECKING":
                continue
            for node in ast.walk(statement):
                if isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                elif isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                else:
                    continue
                for name in names:
                    parts = name.split(".")
                    if parts[0] in ("shiny", "htmltools") and any(p.startswith("_") for p in parts):
                        private.append(f"{path.name}: {name}")
    assert private == []


# ---- Notifications ----


def test_show_notification_payload_matches_r(template_app):
    session, conn = make_session(template_app)
    run_in_session(
        session,
        lambda: shidashi.show_notification(
            "Hi", title="T", subtitle="S", type="success", icon="kiwi-bird", class_="x"
        ),
    )
    (payload,) = custom(conn, "shidashi.show_notification")
    # R: show_notification("Hi", title = "T", subtitle = "S", type = "success",
    #    icon = "kiwi-bird", class = "x")
    assert payload == {
        "position": "topRight",
        "autohide": True,
        "delay": 5000,
        "icon": "fas fa-kiwi-bird",
        "title": "T",
        "subtitle": "S",
        "close": True,
        "body": "Hi",
        "fixed": True,
        "class": "bg-success x",
    }
    assert list(payload) == [
        "position",
        "autohide",
        "delay",
        "icon",
        "title",
        "subtitle",
        "close",
        "body",
        "fixed",
        "class",
    ]


def test_show_notification_options(template_app):
    session, conn = make_session(template_app)
    run_in_session(
        session,
        lambda: shidashi.show_notification(ui.strong("<b>"), close=False, delay=0, extra_option=1),
    )
    (payload,) = custom(conn, "shidashi.show_notification")
    assert payload["body"] == "<strong>&lt;b&gt;</strong>"
    # R: a delay that is not positive is 5000, and the toast gets a close button
    assert payload["delay"] == 5000
    assert payload["close"] is True
    assert payload["icon"] is None
    assert payload["class"] == "bg-default"
    assert list(payload)[-1] == "extra_option"
    with pytest.raises(ValueError, match="danger"):
        shidashi.show_notification("x", type="error", session=session)
    with pytest.raises(ValueError, match="bottomLeft"):
        shidashi.show_notification("x", position="middle", session=session)
    with pytest.raises(RuntimeError, match="session="):
        shidashi.show_notification("x")


def test_clear_notifications_selector(template_app):
    session, conn = make_session(template_app)

    def clear() -> None:
        shidashi.clear_notifications("notif_7")
        shidashi.clear_notifications()
        shidashi.clear_notifications(["a", "b c", "toast"])

    run_in_session(session, clear)
    assert custom(conn, "shidashi.clear_notification") == [
        {"selector": ".notif_7.toast"},
        {"selector": ".toast"},
        {"selector": ".a.bc.toast"},
    ]


# ---- Errors in module code: @shidashi.effect and run_module() ----


def _toasts(conn) -> list[dict]:
    return custom(conn, "shidashi.show_notification")


def _run_demo(app):
    session, conn = make_session(app, "module=demo&shared_id=abc")
    run_in_session(session, lambda: shidashi.run_module(session))
    return session, conn


def test_effect_error_shows_toast_and_keeps_session(template_app, caplog):
    session, conn = make_session(template_app)

    def server() -> None:
        @shidashi.effect
        def _():
            raise ValueError("bad <value>")

    with caplog.at_level(logging.ERROR, logger="shidashi"):
        run_in_session(session, server)
    (toast,) = _toasts(conn)
    assert toast["class"] == "bg-danger"
    assert toast["title"] == "Error"
    assert toast["body"] == "ValueError: bad &lt;value&gt;"
    assert toast["autohide"] is True
    assert toast["delay"] == 30000
    assert not conn.closed
    assert [r.name for r in caplog.records] == ["shidashi"]
    assert caplog.records[0].exc_info is not None


def test_async_effect_error_after_await(template_app):
    session, conn = make_session(template_app)

    def server() -> None:
        @shidashi.effect
        async def _():
            await asyncio.sleep(0)
            raise ValueError("late")

    run_in_session(session, server)
    (toast,) = _toasts(conn)
    assert toast["body"] == "ValueError: late"
    assert not conn.closed


def test_effect_req_is_silent(template_app):
    session, conn = make_session(template_app)

    def server() -> None:
        @shidashi.effect
        def _():
            req(False)

    run_in_session(session, server)
    assert _toasts(conn) == []
    assert not conn.closed


def test_effect_notify_exception_is_left_to_shiny(template_app):
    session, conn = make_session(template_app)

    def server() -> None:
        @shidashi.effect
        def _():
            raise NotifyException("note")

    with pytest.warns(RuntimeWarning, match="note"):
        run_in_session(session, server)
    assert _toasts(conn) == []
    assert [m for m in conn.messages if "notification" in m]
    assert not conn.closed


def test_effect_error_is_sanitized_when_the_app_says_so(template_app):
    template_app.shiny.sanitize_errors = True
    session, conn = make_session(template_app)

    def server() -> None:
        @shidashi.effect
        def _():
            raise ValueError("secret")

        @shidashi.effect
        def _safe():
            raise SafeException("shown")

    run_in_session(session, server)
    assert [t["body"] for t in _toasts(conn)] == [
        html_escape(template_app.shiny.sanitize_error_msg),
        "SafeException: shown",
    ]


def test_effect_passes_arguments(template_app):
    session, _ = make_session(template_app)
    runs: list[str] = []
    effects: list[Effect_] = []

    def server() -> None:
        @shidashi.effect(priority=1)
        def low():
            runs.append("low")

        @shidashi.effect(priority=10)
        def high():
            runs.append("high")

        @shidashi.effect(suspended=True)
        def paused():
            runs.append("paused")

        effects.append(paused)

    run_in_session(session, server)
    assert runs == ["high", "low"]
    assert isinstance(effects[0], Effect_)
    run_in_session(session, effects[0].resume)
    assert runs == ["high", "low", "paused"]


def test_module_effect_error_names_the_module(make_template):
    app = load_app(_demo(make_template, **{"modules/demo/module.py": EFFECT_ERROR}))
    _, conn = _run_demo(app)
    (toast,) = _toasts(conn)
    assert toast["subtitle"] == "demo"
    assert toast["body"] == "RuntimeError: effect failed"
    assert not conn.closed


def test_module_server_error_shows_toast(make_template, caplog):
    app = load_app(_demo(make_template, **{"modules/demo/module.py": SERVER_ERROR}))
    with caplog.at_level(logging.ERROR, logger="shidashi"):
        session, conn = _run_demo(app)
    (toast,) = _toasts(conn)
    assert toast["subtitle"] == "demo"
    assert toast["body"] == "RuntimeError: server boom"
    assert not conn.closed
    # the drawer has its default text all the same
    assert "demo-shidashi_drawer" in session.output._outputs
    assert [r.name for r in caplog.records] == ["shidashi"]


def test_module_import_error_shows_toast(make_template):
    app = load_app(_demo(make_template, **{"modules/demo/module.py": "1 / 0\n"}))
    _, conn = _run_demo(app)
    (toast,) = _toasts(conn)
    assert toast["body"] == "ZeroDivisionError: division by zero"
    assert not conn.closed


def test_module_without_module_server_shows_toast(make_template):
    app = load_app(_demo(make_template, **{"modules/demo/module.py": NO_SERVER}))
    _, conn = _run_demo(app)
    (toast,) = _toasts(conn)
    assert "module_server" in toast["body"]
    assert not conn.closed
