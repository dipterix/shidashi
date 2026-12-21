"""UI commenting & tagging: disk-first self-contained folders, low-memory
indexing, tag creation/persistence, authoritative input snapshotting,
in-UI edit/re-save, delete, path-traversal protection, and standalone injection."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from shiny import App as ShinyApp
from shiny import reactive, ui
from shiny.module import ResolvedId
from shiny.session._session import AppSession

import shidashi
from _helpers import RecordingConnection, custom, load_app, make_session, run_in_session

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=="
)


def _action_input(session):
    return session.root_scope().input[ResolvedId("@shidashi_comment_action@")]


def _ready_input(session):
    return session.root_scope().input[ResolvedId("@shidashi_comments_ready@")]


def test_enable_comments_creates_self_contained_folder_and_keeps_ram_light(
    template_app, tmp_path: Path
):
    session, conn = make_session(template_app, "module=demo&shared_id=abc")
    scoped = session.make_scope("demo")
    session.input[ResolvedId("demo-iris_threshold")]._set(1.25)
    session.input[ResolvedId("demo-refresh")]._set(2)
    session.input[ResolvedId("demo-secret_pw")]._set("super-secret")
    session.input[ResolvedId("demo-ignored_key")]._set("skip-me")
    session.input[ResolvedId("@shidashi_event@")]._set({"type": "theme.changed"})
    session.input[ResolvedId(".clientdata_pixelratio")]._set(2)

    events: list[tuple[str, str]] = []

    run_in_session(
        scoped,
        lambda: shidashi.enable_comments(
            tags=("bug", "question"),
            context=lambda sess: f"- Threshold now: `{sess.input['iris_threshold']()}`",
            storage_path=tmp_path,
            exclude_inputs=("ignored_key",),
            on_comment=lambda rec, action, sess: events.append((action, str(rec["id"]))),
            inject=False,
        ),
    )

    configs = custom(conn, "shidashi.comments_config")
    assert len(configs) == 1
    assert configs[0]["enabled"] is True
    assert configs[0]["tags"] == ["bug", "question"]
    assert configs[0]["comments"] == []

    payload = {
        "action": "add",
        "comment": "Threshold cuts off setosa points.",
        "tags": ["bug", "New Tag"],
        "status": "open",
        "selection": {
            "mode": "range",
            "text": "Petal.Width threshold 1.25",
            "html": "<div><label>Petal.Width threshold</label></div>",
            "markdown": "Petal.Width threshold",
            "css_selector": "#demo-iris_card .card-body",
            "opening_tag": '<div class="card-body">',
            "text_quote": {"prefix": "", "exact": "Petal.Width threshold", "suffix": ""},
        },
        "screenshot": {
            "mime_type": "image/png",
            "data_base64": TINY_PNG_B64,
            "width": 100,
            "height": 50,
        },
        "figures": [
            {
                "name": "demo-brain_viewer",
                "tag_name": "canvas",
                "is_threebrain": True,
                "mime_type": "image/png",
                "data_base64": TINY_PNG_B64,
                "width": 400,
                "height": 300,
            }
        ],
        "tables": [
            {
                "name": "demo-sales_table",
                "source_selector": "#demo-sales_table table",
                "headers": ("Month", "Sales, USD"),
                "rows": (("Jan", "100"), ("Feb", "200")),
                "total_rows": 2,
                "total_cols": 2,
            }
        ],
        "shiny_elements": {
            "inputs": [
                {
                    "dom_id": "demo-iris_threshold",
                    "relation": "intersects",
                    "binding": "shiny.sliderInput",
                    "tag_name": "input",
                    "label": "Petal.Width threshold",
                    "css_selector": "#demo-iris_threshold",
                    "is_password": False,
                },
                {
                    "dom_id": "demo-secret_pw",
                    "relation": "intersects",
                    "binding": "shiny.passwordInput",
                    "tag_name": "input",
                    "label": "Password",
                    "css_selector": "#demo-secret_pw",
                    "is_password": True,
                },
            ],
            "outputs": [
                {
                    "dom_id": "demo-brain_viewer",
                    "relation": "contains",
                    "binding": "threeBrain.threejsBrainOutput",
                    "tag_name": "div",
                    "css_selector": "#demo-brain_viewer",
                    "text_preview": "",
                    "recalculating": False,
                    "has_error": False,
                }
            ],
        },
        "password_input_ids": ["demo-secret_pw"],
        "ui_context": {
            "url_search": "?module=demo",
            "theme": "dark",
            "card_title": "Iris Card",
        },
    }
    run_in_session(scoped, lambda: _action_input(scoped)._set(payload))

    with reactive.isolate():
        summaries = shidashi.get_comments(session=scoped)
        tags = shidashi.get_comment_tags(session=scoped)

    assert len(summaries) == 1
    s = summaries[0]
    assert re.fullmatch(r"comment-[0-9]{6}T[0-9]{6}-[a-z0-9]{4}", s.id)
    assert s.comment == "Threshold cuts off setosa points."
    assert s.tags == ("bug", "New Tag")
    assert s.has_screenshot is True
    assert s.figure_count == 1
    assert s.table_count == 1
    assert not hasattr(s, "inputs")
    assert not hasattr(s, "content_html")

    cdir = tmp_path / s.id
    assert (cdir / "context.md").is_file()
    assert (cdir / "content.html").is_file()
    assert (cdir / "content.md").is_file()
    assert (cdir / "screenshot.png").is_file()
    assert (cdir / "meta.json").is_file()
    assert (cdir / "figures" / "figure-01-demo-brain_viewer.png").is_file()
    assert (cdir / "tables" / "table-01-demo-sales_table.csv").is_file()
    assert (tmp_path / "tags.json").is_file()

    csv_lines = (cdir / "tables" / "table-01-demo-sales_table.csv").read_text(encoding="utf-8").splitlines()
    assert csv_lines == ['Month,"Sales, USD"', "Jan,100", "Feb,200"]

    rec = shidashi.read_comment(s.id, session=scoped)
    assert rec is not None
    assert rec.inputs == {"iris_threshold": 1.25, "refresh": 2}
    assert "secret_pw" not in rec.inputs
    assert "ignored_key" not in rec.inputs
    assert rec.shiny_elements["inputs"][0]["input_id"] == "iris_threshold"
    assert rec.shiny_elements["inputs"][0]["value"] == 1.25
    assert rec.shiny_elements["inputs"][1]["value"] == "[redacted]"
    assert rec.shiny_elements["outputs"][0]["output_id"] == "brain_viewer"

    assert rec.context_md is not None
    assert "Threshold cuts off setosa points." in rec.context_md
    assert "Threshold now: `1.25`" in rec.context_md
    assert "![Selection screenshot](screenshot.png)" in rec.context_md
    assert "figure-01-demo-brain_viewer.png" in rec.context_md
    assert "table-01-demo-sales_table.csv" in rec.context_md
    assert '"iris_threshold": 1.25' in rec.context_md

    assert tags == ["bug", "question", "New Tag"]
    assert events == [("add", s.id)]


def test_edit_and_resave_preserves_snapshot_and_reloads_from_disk(template_app, tmp_path: Path):
    session, _ = make_session(template_app, "module=demo&shared_id=abc")
    scoped = session.make_scope("demo")
    session.input[ResolvedId("demo-x")]._set(42)

    run_in_session(
        scoped,
        lambda: shidashi.enable_comments(
            tags=("bug",),
            context="Static developer context line",
            storage_path=tmp_path,
            inject=False,
        ),
    )

    run_in_session(
        scoped,
        lambda: _action_input(scoped)._set(
            {
                "action": "add",
                "comment": "Initial note",
                "tags": ["bug"],
                "status": "open",
                "selection": {
                    "mode": "element",
                    "text": "Hello",
                    "html": "<p>Hello</p>",
                    "markdown": "Hello",
                    "css_selector": "#demo-p",
                },
                "screenshot": {"mime_type": "image/png", "data_base64": TINY_PNG_B64},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )

    with reactive.isolate():
        s1 = shidashi.get_comments(session=scoped)[0]
    shot_before = (tmp_path / s1.id / "screenshot.png").read_bytes()

    # Change live input — editing must preserve the original snapshot (x = 42)
    session.input[ResolvedId("demo-x")]._set(999)
    run_in_session(
        scoped,
        lambda: _action_input(scoped)._set(
            {
                "action": "update",
                "id": s1.id,
                "comment": "Edited note with extra detail",
                "tags": ["bug", "follow-up"],
                "status": "resolved",
            }
        ),
    )

    with reactive.isolate():
        s2 = shidashi.get_comments(session=scoped)[0]
    assert s2.comment == "Edited note with extra detail"
    assert s2.tags == ("bug", "follow-up")
    assert s2.status == "resolved"

    rec = shidashi.read_comment(s1.id, session=scoped)
    assert rec is not None
    assert rec.inputs["x"] == 42
    assert rec.developer_context == "Static developer context line"
    assert rec.context_md is not None
    assert "Edited note with extra detail" in rec.context_md
    assert "`follow-up`" in rec.context_md
    assert "Static developer context line" in rec.context_md
    assert (tmp_path / s1.id / "screenshot.png").read_bytes() == shot_before

    # Reload a fresh CommentStore from disk
    store2 = shidashi.CommentStore(tmp_path)
    reloaded = store2.list_summaries()
    assert len(reloaded) == 1
    assert reloaded[0].comment == "Edited note with extra detail"
    assert reloaded[0].status == "resolved"
    assert "follow-up" in store2.tags


def test_delete_removes_folder_and_invalid_ids_rejected(template_app, tmp_path: Path):
    session, _ = make_session(template_app, "module=demo")
    stores: list[shidashi.CommentStore] = []
    run_in_session(
        session,
        lambda: stores.append(
            shidashi.enable_comments(storage_path=tmp_path, inject=False)
        ),
    )
    store = stores[0]

    run_in_session(
        session,
        lambda: _action_input(session)._set(
            {
                "action": "add",
                "comment": "Temp comment",
                "tags": [],
                "selection": {"mode": "range", "text": "Hi", "html": "<b>Hi</b>", "markdown": "**Hi**"},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )
    with reactive.isolate():
        s = shidashi.get_comments(session=session)[0]
    assert (tmp_path / s.id).is_dir()

    for bad_id in ("../outside", "not-valid", "comment-../../etc"):
        with pytest.raises(ValueError, match="Invalid comment ID"):
            store.delete(bad_id)
        with pytest.raises(ValueError, match="Invalid comment ID"):
            store.update(bad_id, comment="x")
        with pytest.raises(ValueError, match="Invalid comment ID"):
            store.read(bad_id)

    run_in_session(session, lambda: _action_input(session)._set({"action": "delete", "id": s.id}))
    assert not (tmp_path / s.id).exists()
    with reactive.isolate():
        assert shidashi.get_comments(session=session) == []


def test_default_module_storage_path_tags_ready_disable_and_standalone_inject(
    make_template, tmp_path: Path
):
    root = make_template(
        {
            "modules.yaml": 'modules:\n  demo:\n    label: "Demo"\n',
            "modules/demo/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
        }
    )
    app = load_app(root)
    session, conn = make_session(app, "module=demo&shared_id=abc")
    scoped = session.make_scope("demo")
    stores: list[shidashi.CommentStore] = []
    run_in_session(
        scoped,
        lambda: stores.append(shidashi.enable_comments(tags=("alpha",), inject=False)),
    )
    assert stores[0].path == (root / "modules" / "demo" / "comments").resolve()

    run_in_session(scoped, lambda: shidashi.add_comment_tags(["beta", "ALPHA"]))
    with reactive.isolate():
        assert shidashi.get_comment_tags(session=scoped) == ["alpha", "beta"]

    # Ready signal re-pushes config
    before = len(custom(conn, "shidashi.comments_config"))
    run_in_session(scoped, lambda: _ready_input(scoped)._set({"timestamp": 12345}))
    assert len(custom(conn, "shidashi.comments_config")) > before

    run_in_session(scoped, shidashi.disable_comments)
    assert custom(conn, "shidashi.comments_config")[-1] == {"enabled": False}

    # Standalone shiny.App auto-injects via insert_ui + use_comments() points to synced files
    dep = shidashi.use_comments()
    assert dep.source is not None and "subdir" in dep.source
    subdir = Path(dep.source["subdir"])
    assert (subdir / "js" / "comments-standalone.js").is_file()
    assert (subdir / "css" / "comments-standalone.css").is_file()

    plain_conn = RecordingConnection()
    plain_session = AppSession(ShinyApp(ui.page_fluid(), None), "plain", plain_conn)
    run_in_session(
        plain_session,
        lambda: shidashi.enable_comments(storage_path=tmp_path / "plain_comments", inject="auto"),
    )
    assert any("shiny-insert-ui" in m for m in plain_conn.messages)
    assert custom(plain_conn, "shidashi.comments_config")[-1]["enabled"] is True


def test_app_enable_comments_flag_auto_enables_modules(make_template):
    root = make_template(
        {
            "modules.yaml": 'modules:\n  demo:\n    label: "Demo"\n',
            "modules/demo/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
        }
    )

    # Default (enable_comments=False): run_module does not send comments_config
    app_off = shidashi.App(root, enable_comments=False)
    sess_off, conn_off = make_session(app_off, "module=demo&shared_id=abc")
    run_in_session(sess_off, lambda: shidashi.run_module(sess_off))
    assert custom(conn_off, "shidashi.comments_config") == []

    # Opt-in (enable_comments=True): run_module auto-enables comments in modules/demo/comments
    app_on = shidashi.App(root, enable_comments=True)
    sess_on, conn_on = make_session(app_on, "module=demo&shared_id=abc")
    run_in_session(sess_on, lambda: shidashi.run_module(sess_on))
    configs = custom(conn_on, "shidashi.comments_config")
    assert len(configs) == 1
    assert configs[0]["enabled"] is True
    assert (root / "modules" / "demo" / "comments").resolve() in app_on._comment_stores

