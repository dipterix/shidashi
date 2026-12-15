"""App: routing a request to a page, error pages, and starting a module's
server."""

from __future__ import annotations

import ast
import logging
import re
import sys
from pathlib import Path

import pytest
from shiny import reactive
from shiny._connection import MockConnection
from shiny.session import session_context
from shiny.session._session import AppSession

import shidashi
from _helpers import load_app, render
from shidashi._app import module_to_run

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
        ("views/module-ui.html", "{{ view.head_content() }}{{ view.nope() }}", "nope", True),
        ("views/module-ui.html", "{{ view.include('missing.html') }}", "missing.html", True),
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
    frame = "<html><body>{{ view.module_title() }}</body></html>"
    app = load_app(_demo(make_template, **{"views/module-ui.html": frame}))
    html = render(app, "module=demo&shared_id=abc")
    assert "500 Error Page" in html
    assert "head_content" in html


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
    session = AppSession(app.shiny, "test", MockConnection())
    session.input[".clientdata_url_search"]._set("?module=demo&shared_id=abc")
    with session_context(session), reactive.isolate():
        shidashi.run_module(session)
    outputs = session.output._outputs
    # the default drawer text, and the module's own server
    assert "demo-shidashi_drawer" in outputs
    assert "demo-y" in outputs
    assert sys.modules["modules.demo.module"].CALLS == ["demo"]


def test_run_module_on_index_page_does_nothing(template_app):
    session = AppSession(template_app.shiny, "test", MockConnection())
    session.input[".clientdata_url_search"]._set("")
    with session_context(session), reactive.isolate():
        shidashi.run_module(session)
    assert not session.output._outputs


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
