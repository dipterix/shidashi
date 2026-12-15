"""The Jinja environment: how values render, and which dependencies a page gets."""

from pathlib import Path

import jinja2
import pytest
from htmltools import HTML, HTMLDependency
from shiny import ui

from shidashi._template import (
    PAGE_HTML_DEPENDENCY_NAMES,
    make_environment,
    resolve_dependencies,
)
from shidashi.ui import as_icon


class StubView:
    """Collects dependencies the way View does."""

    def __init__(self) -> None:
        self.deps: list[HTMLDependency] = []

    def _add_dependencies(self, deps: list[HTMLDependency]) -> None:
        self.deps += deps


@pytest.fixture
def env(tmp_path: Path) -> jinja2.Environment:
    return make_environment(tmp_path)


def test_tags_render_without_escaping(env: jinja2.Environment):
    assert env.from_string("{{ x }}").render(x=ui.div("a<b")) == "<div>a&lt;b</div>"


def test_none_renders_empty(env: jinja2.Environment):
    assert env.from_string("[{{ x }}]").render(x=None) == "[]"


def test_plain_strings_are_escaped(env: jinja2.Environment):
    assert env.from_string("{{ x }}").render(x="<b>") == "&lt;b&gt;"


def test_htmltools_html_stays_raw(env: jinja2.Environment):
    assert env.from_string("{{ x }}").render(x=HTML("<b>x</b>")) == "<b>x</b>"


def test_lists_render_as_taglists(env: jinja2.Environment):
    assert env.from_string("{{ x }}").render(x=[ui.span("a"), "b"]) == "<span>a</span>b"


def test_dependencies_go_to_the_view(env: jinja2.Environment):
    view = StubView()
    env.from_string("{{ x }}").render(x=as_icon("rocket"), view=view)
    assert [d.name for d in view.deps] == ["font-awesome"]


def test_undefined_names_raise(env: jinja2.Environment):
    with pytest.raises(jinja2.UndefinedError):
        env.from_string("{{ nope }}").render()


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
