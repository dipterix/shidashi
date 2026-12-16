"""Template files: rendering their R blocks, errors that name the file and the
line, re-reading edited files, and the dependencies a page gets."""

from __future__ import annotations

from pathlib import Path

import pytest
from htmltools import HTMLDependency
from shiny import ui

from shidashi._rsyntax import TemplateError, TemplateSyntaxError
from shidashi._template import (
    PAGE_HTML_DEPENDENCY_NAMES,
    Templates,
    builtin_template,
    current_templates,
    render_view,
    resolve_dependencies,
    using_templates,
)
from shidashi.ui import as_icon


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_render_text_and_blocks(tmp_path):
    _write(tmp_path, "t.html", "<p>{{ x }}</p>\n{{ paste0('a', 1) }}")
    html, deps = Templates(tmp_path).render("t.html", {"x": "<b>"})
    assert html == "<p>&lt;b&gt;</p>\na1"
    assert deps == []


def test_assignments_stay_in_the_render(tmp_path):
    _write(tmp_path, "t.html", "{{ y <- 'b'; NULL }}{{ y }}")
    variables = {"x": 1}
    assert Templates(tmp_path).render("t.html", variables)[0] == "b"
    assert variables == {"x": 1}


def test_dependencies_are_returned(tmp_path):
    _write(tmp_path, "t.html", "<i>{{ icon }}</i>")
    html, deps = Templates(tmp_path).render("t.html", {"icon": as_icon("rocket")})
    assert "fa-rocket" in html
    assert [d.name for d in deps] == ["font-awesome"]


def test_errors_name_file_and_line(tmp_path):
    _write(tmp_path, "t.html", "a\n{{ nope() }}")
    with pytest.raises(TemplateError, match='could not find function "nope"') as info:
        Templates(tmp_path).render("t.html", {})
    assert info.value.__notes__ == ["In t.html, line 2: {{ nope() }}"]
    _write(tmp_path, "views/s.html", "a\n\n{{ x[1] }}")
    with pytest.raises(TemplateSyntaxError, match=r"^views/s.html, line 3: `\[` is not supported"):
        Templates(tmp_path).render("views/s.html", {})


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        Templates(tmp_path).render("nope.html", {})


def test_edited_file_is_read_again(tmp_path):
    _write(tmp_path, "t.html", "old")
    templates = Templates(tmp_path)
    assert templates.render("t.html", {})[0] == "old"
    assert templates.parse("t.html") is templates.parse("t.html")
    _write(tmp_path, "t.html", "new {{ 'text' }}")
    assert templates.render("t.html", {})[0] == "new text"


def test_current_templates_defaults_to_builtin(tmp_path):
    assert current_templates().root == builtin_template()
    templates = Templates(tmp_path)
    with using_templates(templates):
        assert current_templates() is templates
    assert current_templates().root == builtin_template()


def test_render_view_uses_the_current_templates(tmp_path):
    _write(tmp_path, "views/x.html", "<i>{{ y }}</i>{{ icon }}")
    with using_templates(Templates(tmp_path)):
        out = render_view("x.html", {"y": 1, "icon": as_icon("rocket")})
    assert str(out).startswith("<i>1</i>")
    assert [d.name for d in out.get_dependencies()] == ["font-awesome"]


def test_page_html_dependency_names():
    assert {"requirejs", "jquery", "shiny"} <= PAGE_HTML_DEPENDENCY_NAMES


def test_resolve_dependencies_drops_page_html_names_and_duplicates():
    deps = [
        *ui.page_bootstrap().get_dependencies(),
        HTMLDependency("x", "1.0", source={"subdir": "."}),
        HTMLDependency("x", "2.0", source={"subdir": "."}),
    ]
    out = resolve_dependencies(deps, exclude=PAGE_HTML_DEPENDENCY_NAMES)
    names = [d.name for d in out]
    assert "jquery" not in names
    assert "shiny" not in names
    assert "bootstrap" in names
    assert len(names) == len(set(names))
    assert str(out[names.index("x")].version) == "2.0"
    # first-seen order
    assert names.index("bootstrap") < names.index("x")
