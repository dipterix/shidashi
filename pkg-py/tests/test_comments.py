"""UI commenting & tagging (v2): app-root disk storage, reactive state_key
digest filtering, automatic per-App session archiving, author attribution,
disk-streamed screenshot endpoint, Open snapshot refresh vs Archived immutability,
registered-only I/O labels, delete, path-traversal protection, and standalone injection."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import pytest
from shiny import App as ShinyApp
from shiny import reactive, ui
from shiny.module import ResolvedId
from shiny.session._session import AppSession
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse

import shidashi
from _helpers import RecordingConnection, custom, load_app, make_session, run_in_session
from shidashi._comments import _compute_comment_digest, _make_screenshot_handler

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=="
)
WHITE_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mP8//8/AAX+Av7czFnnAAAAAElFTkSuQmCC"
)


def _action_input(session):
    return session.root_scope().input[ResolvedId("@shidashi_comment_action@")]


def _ready_input(session):
    return session.root_scope().input[ResolvedId("@shidashi_comments_ready@")]


def _fake_request(query: str) -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/shidashi_comment_img",
        "query_string": query.encode("utf-8"),
        "headers": [],
    }
    return Request(scope)


def test_enable_comments_creates_self_contained_folder_and_keeps_ram_light(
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
    app = shidashi.App(root, username="alice")
    session, conn = make_session(app, "module=demo&shared_id=abc")
    scoped = session.make_scope("demo")
    session.input[ResolvedId("demo-iris_threshold")]._set(1.25)
    session.input[ResolvedId("demo-refresh")]._set(2)
    session.input[ResolvedId("demo-secret_pw")]._set("super-secret")
    session.input[ResolvedId("demo-ignored_key")]._set("skip-me")
    session.input[ResolvedId("@shidashi_event@")]._set({"type": "theme.changed"})
    session.input[ResolvedId(".clientdata_pixelratio")]._set(2)

    events: list[tuple[str, str]] = []
    stores: list[shidashi.CommentStore | None] = []

    run_in_session(
        scoped,
        lambda: stores.append(
            shidashi.enable_comments(
                tags=("bug", "question"),
                context=lambda sess: f"- Threshold now: `{sess.input['iris_threshold']()}`",
                storage_path=tmp_path,
                exclude_inputs=("ignored_key",),
                on_comment=lambda rec, action, sess: events.append((action, str(rec["id"]))),
                inject=False,
            )
        ),
    )
    store = stores[0]
    assert store is not None

    configs = custom(conn, "shidashi.comments_config")
    assert len(configs) == 1
    assert configs[0]["enabled"] is True
    assert configs[0]["author"] == "alice"
    assert configs[0]["digest"] == _compute_comment_digest(None)[0]
    assert configs[0]["tags"] == ["bug", "question"]
    assert configs[0]["comments"] == []

    payload = {
        "action": "add",
        "comment": "Threshold cuts off setosa points.",
        "tags": ["bug", "New Tag"],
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
    assert s.author == "alice"
    assert s.module_id == "demo"
    assert s.digest == _compute_comment_digest(None)[0]
    assert s.archived is False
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
    # No state key: state_content is saved as an empty JSON object
    assert json.loads((cdir / "meta.json").read_text(encoding="utf-8"))["state_content"] == {}
    assert (cdir / "figures" / "figure-01-demo-brain_viewer.png").is_file()
    assert (cdir / "tables" / "table-01-demo-sales_table.csv").is_file()
    assert (tmp_path / "tags.json").is_file()

    csv_lines = (
        (cdir / "tables" / "table-01-demo-sales_table.csv")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert csv_lines == ['Month,"Sales, USD"', "Jan,100", "Feb,200"]

    rec = shidashi.read_comment(s.id, session=scoped)
    assert rec is not None
    assert rec.author == "alice"
    assert rec.inputs == {"iris_threshold": 1.25, "refresh": 2}
    assert "secret_pw" not in rec.inputs
    assert "ignored_key" not in rec.inputs
    assert rec.shiny_elements["inputs"][0]["input_id"] == "iris_threshold"
    assert rec.shiny_elements["inputs"][0]["value"] == 1.25
    assert rec.shiny_elements["inputs"][1]["value"] == "[redacted]"
    assert rec.shiny_elements["outputs"][0]["output_id"] == "brain_viewer"

    assert rec.context_md is not None
    assert "**Author:** alice" in rec.context_md
    assert "Threshold cuts off setosa points." in rec.context_md
    assert "Threshold now: `1.25`" in rec.context_md
    assert "![Selection screenshot](screenshot.png)" in rec.context_md
    assert "figure-01-demo-brain_viewer.png" in rec.context_md
    assert "table-01-demo-sales_table.csv" in rec.context_md
    assert '"iris_threshold": 1.25' in rec.context_md

    # Screenshot route handler validates IDs & serves FileResponse
    handler = _make_screenshot_handler(store)
    resp_ok = handler(_fake_request(f"id={s.id}"))
    assert isinstance(resp_ok, FileResponse)
    assert Path(resp_ok.path) == cdir / "screenshot.png"

    resp_bad = handler(_fake_request("id=../etc/passwd"))
    assert isinstance(resp_bad, PlainTextResponse)
    assert resp_bad.status_code == 400

    resp_missing = handler(_fake_request("id=comment-261221T000000-zzzz"))
    assert isinstance(resp_missing, PlainTextResponse)
    assert resp_missing.status_code == 404

    assert tags == ["bug", "question", "New Tag"]
    assert events == [("add", s.id)]


def test_state_key_digest_filtering_and_auto_archiving_across_app_restarts(
    make_template, tmp_path: Path
):
    root = make_template(
        {
            "modules.yaml": 'modules:\n  demo:\n    label: "Demo"\n  other:\n    label: "Other"\n',
            "modules/demo/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
            "modules/other/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
        }
    )

    # App launch 1
    app1 = shidashi.App(root, username="bob")
    sess1, conn1 = make_session(app1, "module=demo&shared_id=abc")
    scoped1 = sess1.make_scope("demo")
    sess1.input[ResolvedId("demo-subject")]._set("sub-01")
    sess1.input[ResolvedId("demo-x")]._set(10)

    run_in_session(
        scoped1,
        lambda: shidashi.enable_comments(
            state_key=lambda s: {"subject": s.input["subject"]()},
            storage_path=tmp_path,
            inject=False,
        ),
    )

    run_in_session(
        scoped1,
        lambda: _action_input(scoped1)._set(
            {
                "action": "add",
                "comment": "Sub-01 observation",
                "tags": ["sub01"],
                "selection": {
                    "mode": "element",
                    "text": "Plot A",
                    "html": "<div>Plot A</div>",
                    "markdown": "Plot A",
                    "css_selector": "#demo-plot",
                },
                "screenshot": {"mime_type": "image/png", "data_base64": TINY_PNG_B64},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )

    d1 = _compute_comment_digest({"subject": "sub-01"})[0]
    d2 = _compute_comment_digest({"subject": "sub-02"})[0]

    with reactive.isolate():
        c_sub1 = shidashi.get_comments(session=scoped1)
    assert len(c_sub1) == 1
    assert c_sub1[0].digest == d1
    assert c_sub1[0].archived is False
    c1_id = c_sub1[0].id

    # The content that generated the digest is saved next to it in meta.json
    meta1 = json.loads((c_sub1[0].path / "meta.json").read_text(encoding="utf-8"))
    assert meta1["state_content"] == {"subject": "sub-01"}

    # The order of keys (nested dicts included) changes neither the digest nor
    # the saved content
    key_ab = _compute_comment_digest({"a": 1, "b": {"d": "x", "c": 2}})
    key_ba = _compute_comment_digest({"b": {"c": 2, "d": "x"}, "a": 1})
    assert key_ab == key_ba
    assert list(key_ba[1]) == ["a", "b"]
    assert list(key_ba[1]["b"]) == ["c", "d"]
    assert _compute_comment_digest({"a": 1, "b": 2})[0] != _compute_comment_digest({"a": 2, "b": 1})[0]
    # Lists keep their order: position is content
    assert _compute_comment_digest([1, 2])[0] != _compute_comment_digest([2, 1])[0]
    # A state key that is not a dict is saved as it is
    assert _compute_comment_digest("sub-01")[1] == "sub-01"

    # Switch reactive input to sub-02 -> sub-01 comment disappears
    run_in_session(scoped1, lambda: sess1.input[ResolvedId("demo-subject")]._set("sub-02"))
    with reactive.isolate():
        assert shidashi.get_comments(session=scoped1) == []
    syncs = custom(conn1, "shidashi.comments_sync")
    assert syncs[-1]["digest"] == d2
    assert syncs[-1]["comments"] == []

    # Add sub-02 comment
    run_in_session(
        scoped1,
        lambda: _action_input(scoped1)._set(
            {
                "action": "add",
                "comment": "Sub-02 observation",
                "tags": ["sub02"],
                "selection": {"mode": "element", "text": "Plot A", "html": "<div>Plot A</div>", "markdown": "Plot A"},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )
    with reactive.isolate():
        c_sub2 = shidashi.get_comments(session=scoped1)
    assert [c.comment for c in c_sub2] == ["Sub-02 observation"]

    # Switch back to sub-01 -> comment1 returns
    run_in_session(scoped1, lambda: sess1.input[ResolvedId("demo-subject")]._set("sub-01"))
    with reactive.isolate():
        assert [c.id for c in shidashi.get_comments(session=scoped1)] == [c1_id]

    # Another module ("other") with same digest DOES see demo's comment (pipeline sharing),
    # and cross-module edits update ONLY the comment text (preserving tags & snapshot)
    sess_other, _ = make_session(app1, "module=other&shared_id=abc")
    scoped_other = sess_other.make_scope("other")
    sess_other.input[ResolvedId("other-subject")]._set("sub-01")
    sess_other.input[ResolvedId("other-x")]._set(777)
    run_in_session(
        scoped_other,
        lambda: shidashi.enable_comments(
            state_key=lambda s: {"subject": s.input["subject"]()},
            storage_path=tmp_path,
            inject=False,
        ),
    )
    with reactive.isolate():
        other_seen = shidashi.get_comments(session=scoped_other)
    assert len(other_seen) == 1
    assert other_seen[0].id == c1_id
    assert other_seen[0].module_id == "demo"
    assert other_seen[0].module_label == "Demo"

    shot_before_cross = (tmp_path / c1_id / "screenshot.png").read_bytes()
    run_in_session(
        scoped_other,
        lambda: _action_input(scoped_other)._set(
            {
                "action": "update",
                "id": c1_id,
                "comment": "Cross-module edit",
                "tags": ["sub01", "cross-module"],
                "refresh_snapshot": True,
                "screenshot": {"mime_type": "image/png", "data_base64": WHITE_PNG_B64},
                "selection": {"mode": "element", "text": "Other", "html": "<div>Other</div>", "markdown": "Other"},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )
    rec_cross = shidashi.read_comment(c1_id, session=scoped_other)
    assert rec_cross is not None
    assert rec_cross.comment == "Cross-module edit"
    assert rec_cross.tags == ["sub01", "cross-module"]
    assert rec_cross.inputs["x"] == 10
    assert (tmp_path / c1_id / "screenshot.png").read_bytes() == shot_before_cross

    # App launch 2 (new App -> new _app_session_token) -> comment1 is automatically Archived
    app2 = shidashi.App(root, username="bob")
    assert app2._app_session_token != app1._app_session_token
    sess2, _ = make_session(app2, "module=demo&shared_id=abc")
    scoped2 = sess2.make_scope("demo")
    sess2.input[ResolvedId("demo-subject")]._set("sub-01")
    sess2.input[ResolvedId("demo-x")]._set(999)
    run_in_session(
        scoped2,
        lambda: shidashi.enable_comments(
            state_key=lambda s: {"subject": s.input["subject"]()},
            storage_path=tmp_path,
            inject=False,
        ),
    )

    with reactive.isolate():
        run2_all = shidashi.get_comments(session=scoped2)
        run2_open = shidashi.get_comments(session=scoped2, archived=False)
        run2_arch = shidashi.get_comments(session=scoped2, archived=True)
        run2_every_digest = shidashi.get_comments(session=scoped2, digest="all")

    assert len(run2_all) == 1
    assert run2_all[0].id == c1_id
    assert run2_all[0].archived is True
    assert run2_open == []
    assert len(run2_arch) == 1
    assert len(run2_every_digest) == 2

    # Editing an Archived comment MUST NOT overwrite screenshot or inputs even if refresh_snapshot=True
    shot_before = (tmp_path / c1_id / "screenshot.png").read_bytes()
    run_in_session(
        scoped2,
        lambda: _action_input(scoped2)._set(
            {
                "action": "update",
                "id": c1_id,
                "comment": "Updated archived note",
                "tags": ["sub01", "reviewed"],
                "refresh_snapshot": True,
                "screenshot": {"mime_type": "image/png", "data_base64": WHITE_PNG_B64},
                "selection": {"mode": "element", "text": "Changed", "html": "<div>Changed</div>", "markdown": "Changed"},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )

    rec = shidashi.read_comment(c1_id, session=scoped2)
    assert rec is not None
    assert rec.comment == "Updated archived note"
    assert rec.tags == ["sub01", "reviewed"]
    assert rec.inputs["x"] == 10
    assert (tmp_path / c1_id / "screenshot.png").read_bytes() == shot_before


def test_open_edit_preserves_by_default_and_refreshes_on_opt_in(template_app, tmp_path: Path):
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
    shot_tiny = (tmp_path / s1.id / "screenshot.png").read_bytes()

    # Default edit preserves original snapshot (x = 42, TINY_PNG)
    session.input[ResolvedId("demo-x")]._set(999)
    run_in_session(
        scoped,
        lambda: _action_input(scoped)._set(
            {
                "action": "update",
                "id": s1.id,
                "comment": "Edited note without refresh",
                "tags": ["bug", "follow-up"],
                "refresh_snapshot": False,
            }
        ),
    )

    rec1 = shidashi.read_comment(s1.id, session=scoped)
    assert rec1 is not None
    assert rec1.comment == "Edited note without refresh"
    assert rec1.inputs["x"] == 42
    assert (tmp_path / s1.id / "screenshot.png").read_bytes() == shot_tiny

    # Open edit with refresh_snapshot=True updates screenshot & live inputs
    run_in_session(
        scoped,
        lambda: _action_input(scoped)._set(
            {
                "action": "update",
                "id": s1.id,
                "comment": "Edited note with refresh",
                "tags": ["bug", "refreshed"],
                "refresh_snapshot": True,
                "selection": {
                    "mode": "element",
                    "text": "Updated",
                    "html": "<p>Updated</p>",
                    "markdown": "Updated",
                    "css_selector": "#demo-p",
                },
                "screenshot": {"mime_type": "image/png", "data_base64": WHITE_PNG_B64},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )

    rec2 = shidashi.read_comment(s1.id, session=scoped)
    assert rec2 is not None
    assert rec2.comment == "Edited note with refresh"
    assert rec2.inputs["x"] == 999
    assert rec2.anchor["css_selector"] == "#demo-p"
    assert (tmp_path / s1.id / "screenshot.png").read_bytes() == base64.b64decode(WHITE_PNG_B64)

    # Reload a fresh CommentStore from disk
    store2 = shidashi.CommentStore(tmp_path)
    reloaded = store2.list_summaries()
    assert len(reloaded) == 1
    assert reloaded[0].comment == "Edited note with refresh"
    assert "refreshed" in store2.tags


def test_registered_io_filtering_and_labels(template_app, tmp_path: Path):
    session, conn = make_session(template_app, "module=demo&shared_id=abc")
    scoped = session.make_scope("demo")
    session.input[ResolvedId("demo-iris_threshold")]._set(1.5)
    session.input[ResolvedId("demo-unregistered_slider")]._set(77)

    run_in_session(
        scoped,
        lambda: shidashi.enable_comments(
            storage_path=tmp_path,
            registered_inputs={"iris_threshold": "Threshold Petal.Width"},
            registered_outputs={"iris_plot": "Scatter plot of iris flowers."},
            inject=False,
        ),
    )

    cfg = custom(conn, "shidashi.comments_config")[-1]
    assert cfg["has_registry"] is True
    assert "demo-iris_threshold" in cfg["registered_inputs"]
    assert "demo-iris_plot" in cfg["registered_outputs"]

    run_in_session(
        scoped,
        lambda: _action_input(scoped)._set(
            {
                "action": "add",
                "comment": "Check registered elements",
                "tags": [],
                "selection": {"mode": "element", "text": "Card", "html": "<div>Card</div>", "markdown": "Card"},
                "shiny_elements": {
                    "inputs": [
                        {"dom_id": "demo-iris_threshold", "label": "Threshold by Petal.Width"},
                        {"dom_id": "demo-unregistered_slider", "label": "Internal Slider"},
                    ],
                    "outputs": [
                        {"dom_id": "demo-iris_plot"},
                        {"dom_id": "demo-unregistered_table"},
                    ],
                },
            }
        ),
    )

    with reactive.isolate():
        s = shidashi.get_comments(session=scoped)[0]
    assert s.covered_input_ids == ("iris_threshold",)
    assert s.covered_input_labels == ("Threshold by Petal.Width",)
    assert s.covered_output_ids == ("iris_plot",)
    assert s.covered_output_labels == ("Scatter plot of iris flowers.",)

    rec = shidashi.read_comment(s.id, session=scoped)
    assert rec is not None
    assert len(rec.shiny_elements["inputs"]) == 1
    assert len(rec.shiny_elements["outputs"]) == 1
    assert rec.inputs == {"iris_threshold": 1.5, "unregistered_slider": 77}


def test_delete_removes_folder_and_invalid_ids_rejected(template_app, tmp_path: Path):
    session, _ = make_session(template_app, "module=demo")
    stores: list[shidashi.CommentStore | None] = []
    run_in_session(
        session,
        lambda: stores.append(
            shidashi.enable_comments(storage_path=tmp_path, inject=False)
        ),
    )
    store = stores[0]
    assert store is not None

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


def test_default_app_root_storage_tags_ready_disable_and_standalone_inject(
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
    stores: list[shidashi.CommentStore | None] = []
    run_in_session(
        scoped,
        lambda: stores.append(shidashi.enable_comments(tags=("alpha",), inject=False)),
    )
    assert stores[0] is not None
    assert stores[0].path == (root / "comments").resolve()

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


def test_comments_enabled_respects_app_flag_and_modules_yaml(make_template):
    root = make_template(
        {
            "modules.yaml": (
                "modules:\n"
                "  alpha:\n"
                '    label: "Alpha"\n'
                "  beta:\n"
                '    label: "Beta"\n'
                "    enable_comments: no\n"
                "  gamma:\n"
                '    label: "Gamma"\n'
            ),
            "modules/alpha/module.py": (
                "from shiny import module, ui\n"
                "import shidashi\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n"
                "    shidashi.enable_comments(session=session)\n"
            ),
            "modules/beta/module.py": (
                "from shiny import module, ui\n"
                "import shidashi\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n"
                "    shidashi.enable_comments(session=session)\n"
            ),
            "modules/gamma/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
        }
    )

    # Default app has enable_comments=True; modules.yaml can disable individual modules
    app = load_app(root)
    assert app.enable_comments is True
    assert shidashi.comments_enabled(module_id="alpha", root=root) is True
    assert shidashi.comments_enabled(module_id="beta", root=root) is False

    # modules.yaml enable_comments key does not leak into sidebar URLs
    from shidashi._modules import module_info, read_settings

    beta_info = module_info(read_settings(root), "beta")
    assert beta_info is not None
    assert "enable_comments" not in (beta_info["url"] or "")

    # gamma does not call enable_comments() -> run_module() does NOT auto-enable
    sess_g, conn_g = make_session(app, "module=gamma&shared_id=abc")
    run_in_session(sess_g, lambda: shidashi.run_module(sess_g))
    assert custom(conn_g, "shidashi.comments_config") == []

    # alpha calls enable_comments() -> enabled in <root>/comments
    sess_a, conn_a = make_session(app, "module=alpha&shared_id=abc")
    run_in_session(sess_a, lambda: shidashi.run_module(sess_a))
    configs_a = custom(conn_a, "shidashi.comments_config")
    assert len(configs_a) == 1
    assert configs_a[0]["enabled"] is True
    assert (root / "comments").resolve() in app._comment_stores

    # beta has enable_comments: no -> enable_comments() disables automatically
    sess_b, conn_b = make_session(app, "module=beta&shared_id=abc")
    run_in_session(sess_b, lambda: shidashi.run_module(sess_b))
    configs_b = custom(conn_b, "shidashi.comments_config")
    assert len(configs_b) == 1
    assert configs_b[0]["enabled"] is False

    # App-level enable_comments=False disables all modules
    app_off = shidashi.App(root, enable_comments=False)
    sess_off, conn_off = make_session(app_off, "module=alpha&shared_id=abc")
    run_in_session(sess_off, lambda: shidashi.run_module(sess_off))
    configs_off = custom(conn_off, "shidashi.comments_config")
    assert len(configs_off) == 1
    assert configs_off[0]["enabled"] is False
    assert (root / "comments").resolve() not in app_off._comment_stores


def test_wildcard_state_key_and_max_comments(make_template, tmp_path: Path):
    root = make_template(
        {
            "modules.yaml": (
                "modules:\n"
                "  mod_a:\n"
                "    label: Module A\n"
                "  summary_mod:\n"
                "    label: Summary\n"
                "  dyn_mod:\n"
                "    label: Dynamic\n"
            ),
            "modules/mod_a/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
            "modules/summary_mod/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
            "modules/dyn_mod/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
        },
    )
    storage_dir = tmp_path / "comments"

    # Default max_comments is 40
    app_default = shidashi.App(root, username="alice")
    sess_a, conn_a = make_session(app_default, "module=mod_a&shared_id=abc")
    scoped_a = sess_a.make_scope("mod_a")
    sess_a.input[ResolvedId("mod_a-subject")]._set("sub-01")
    run_in_session(
        scoped_a,
        lambda: shidashi.enable_comments(
            state_key=lambda s: {"subject": s.input["subject"]()},
            storage_path=storage_dir,
            inject=False,
        ),
    )
    cfg_a = custom(conn_a, "shidashi.comments_config")[-1]
    assert cfg_a["max_comments"] == 40

    run_in_session(
        scoped_a,
        lambda: _action_input(scoped_a)._set(
            {
                "action": "add",
                "comment": "Sub-01 note",
                "tags": ["sub01"],
                "selection": {"mode": "element", "text": "A1", "html": "<div>A1</div>", "markdown": "A1"},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )

    run_in_session(scoped_a, lambda: sess_a.input[ResolvedId("mod_a-subject")]._set("sub-02"))
    run_in_session(
        scoped_a,
        lambda: _action_input(scoped_a)._set(
            {
                "action": "add",
                "comment": "Sub-02 note",
                "tags": ["sub02"],
                "selection": {"mode": "element", "text": "A2", "html": "<div>A2</div>", "markdown": "A2"},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )

    with reactive.isolate():
        assert len(shidashi.get_comments(session=scoped_a)) == 1
        assert len(shidashi.get_comments(session=scoped_a, digest="*")) == 2

    # Summary module with wildcard state_key="*" (and custom max_comments=15) sees all digests
    app_custom = shidashi.App(root, username="alice", max_comments=15)
    sess_meta, conn_meta = make_session(app_custom, "module=summary_mod&shared_id=abc")
    scoped_meta = sess_meta.make_scope("summary_mod")
    run_in_session(
        scoped_meta,
        lambda: shidashi.enable_comments(
            state_key="*",
            storage_path=storage_dir,
            inject=False,
        ),
    )
    cfg_meta = custom(conn_meta, "shidashi.comments_config")[-1]
    assert cfg_meta["digest"] == "*"
    assert cfg_meta["max_comments"] == 15
    assert len(cfg_meta["comments"]) == 2

    # Comment added inside wildcard module stores digest="*" without leaking into mod_a
    run_in_session(
        scoped_meta,
        lambda: _action_input(scoped_meta)._set(
            {
                "action": "add",
                "comment": "Meta-analysis summary note",
                "tags": ["meta"],
                "selection": {"mode": "element", "text": "Meta", "html": "<div>Meta</div>", "markdown": "Meta"},
                "shiny_elements": {"inputs": [], "outputs": []},
            }
        ),
    )
    with reactive.isolate():
        meta_all = shidashi.get_comments(session=scoped_meta)
        assert len(meta_all) == 3
        own = [c for c in meta_all if c.module_id == "summary_mod"]
        assert len(own) == 1
        assert own[0].digest == "*"
        # Wildcard: state_content is saved as JSON null
        meta_own = json.loads((own[0].path / "meta.json").read_text(encoding="utf-8"))
        assert "state_content" in meta_own
        assert meta_own["state_content"] is None
        # Reload mod_a store to ensure "*" comment does not leak into sub-02 filter
        mod_a_store = shidashi._comments._session_state(scoped_a)
        assert mod_a_store is not None
        mod_a_store.store.reload()
        assert len(shidashi.get_comments(session=scoped_a)) == 1

    # Dynamic callable returning float("nan") / ... switches to wildcard cleanly
    sess_dyn, _ = make_session(app_custom, "module=dyn_mod&shared_id=abc")
    scoped_dyn = sess_dyn.make_scope("dyn_mod")
    sess_dyn.input[ResolvedId("dyn_mod-mode")]._set("single")
    sess_dyn.input[ResolvedId("dyn_mod-subject")]._set("sub-01")
    run_in_session(
        scoped_dyn,
        lambda: shidashi.enable_comments(
            state_key=lambda s: float("nan")
            if s.input["mode"]() == "all"
            else {"subject": s.input["subject"]()},
            storage_path=storage_dir,
            inject=False,
        ),
    )
    with reactive.isolate():
        assert len(shidashi.get_comments(session=scoped_dyn)) == 1

    run_in_session(scoped_dyn, lambda: sess_dyn.input[ResolvedId("dyn_mod-mode")]._set("all"))
    with reactive.isolate():
        assert len(shidashi.get_comments(session=scoped_dyn)) == 3

    # max_comments=0 means unlimited; negative/NaN falls back to 40
    assert shidashi._comments._resolve_max_comments_value(0) == 0
    assert shidashi._comments._resolve_max_comments_value(float("inf")) == 0
    assert shidashi._comments._resolve_max_comments_value(-5) == 40
    assert shidashi._comments._resolve_max_comments_value(float("nan")) == 40


def test_comment_path_relative_and_absolute(make_template, tmp_path: Path):
    root = make_template(
        {
            "modules.yaml": "modules:\n  demo:\n    label: Demo\n",
            "modules/demo/module.py": (
                "from shiny import module, ui\n"
                "@module.ui\ndef module_ui():\n    return ui.div()\n"
                "@module.server\ndef module_server(input, output, session):\n    pass\n"
            ),
        }
    )
    resolved_root = root.resolve()

    # Default "./comments" resolves at app.root
    app_default = shidashi.App(root)
    sess_def, _ = make_session(app_default, "module=demo&shared_id=abc")
    scoped_def = sess_def.make_scope("demo")
    run_in_session(scoped_def, lambda: shidashi.enable_comments(inject=False))
    st_def = shidashi._comments._session_state(scoped_def)
    assert st_def is not None
    assert st_def.store.path == resolved_root / "comments"

    # Relative nested & parent paths resolve at app.root
    app_rel = shidashi.App(root, comment_path="data/review_comments")
    sess_rel, _ = make_session(app_rel, "module=demo&shared_id=abc")
    scoped_rel = sess_rel.make_scope("demo")
    run_in_session(scoped_rel, lambda: shidashi.enable_comments(inject=False))
    st_rel = shidashi._comments._session_state(scoped_rel)
    assert st_rel is not None
    assert st_rel.store.path == resolved_root / "data" / "review_comments"

    app_parent = shidashi.App(root, comment_path="../shared_comments")
    sess_par, _ = make_session(app_parent, "module=demo&shared_id=abc")
    scoped_par = sess_par.make_scope("demo")
    run_in_session(scoped_par, lambda: shidashi.enable_comments(inject=False))
    st_par = shidashi._comments._session_state(scoped_par)
    assert st_par is not None
    assert st_par.store.path == (resolved_root.parent / "shared_comments").resolve()

    # Absolute comment_path is used directly
    ext_dir = (tmp_path / "external_comments").resolve()
    app_abs = shidashi.App(root, comment_path=ext_dir)
    sess_abs, _ = make_session(app_abs, "module=demo&shared_id=abc")
    scoped_abs = sess_abs.make_scope("demo")
    run_in_session(scoped_abs, lambda: shidashi.enable_comments(inject=False))
    st_abs = shidashi._comments._session_state(scoped_abs)
    assert st_abs is not None
    assert st_abs.store.path == ext_dir

    # Explicit relative storage_path resolves at app.root, overriding comment_path
    run_in_session(
        scoped_abs,
        lambda: shidashi.enable_comments(storage_path="./override_notes", inject=False),
    )
    st_ovr = shidashi._comments._session_state(scoped_abs)
    assert st_ovr is not None
    assert st_ovr.store.path == resolved_root / "override_notes"
