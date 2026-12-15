"""The View class: what templates call on ``view``."""

from __future__ import annotations

import pytest

import shidashi
from _helpers import FIXTURES, canonical, load_app, make_request, skeleton
from shidashi._template import DEPS_PLACEHOLDER


def _view(app: shidashi.App, module_id: str | None = None, shared_id: str = "abc") -> shidashi.View:
    return shidashi.View(app, make_request(), module_id, shared_id)


def _r_block(fixture: str, start: str, end: str) -> str:
    """The part of an R page from ``start`` to the end of ``end``."""
    text = (FIXTURES / fixture).read_text(encoding="utf-8")
    return text[text.index(start) : text.index(end, text.index(start)) + len(end)]


def test_page_method_defaults(template_app):
    request = make_request()
    view = shidashi.View(template_app, request, None, "abc")
    assert view.app is template_app
    assert view.request is request
    assert view.module_id is None
    assert view.shared_id == "abc"
    assert view.error is None
    # the same values as the template's AppView (R: bslib-bare's R/common.R)
    assert view.page_title() == "Shiny Dashboard Template - bslib"
    assert view.page_title(False) == "ShiDashi"
    assert view.page_logo() == "shidashi/img/icon.png"
    assert view.page_loader() is None
    assert view.body_class() == ["dark-mode", "shidashi-drawer-no-overlay"]
    assert view.nav_class() == ["shidashi-header", "navbar", "navbar-expand"]
    assert view.sidebar_class() == ["dark-mode"]


def test_include_passes_context(template_app):
    html = _view(template_app).include(
        "menu-item.html",
        href="?module=x",
        active=True,
        target="_blank",
        module="x",
        text="X",
        icon="",
        badge="",
    )
    assert 'class="shidashi-nav-link active"' in html
    assert 'shiny-module="x"' in html
    assert 'href="?module=x"' in html


def test_head_content_is_the_placeholder(template_app):
    assert str(_view(template_app).head_content()) == DEPS_PLACEHOLDER


def test_bslib_dependency_adds_bootstrap_without_jquery(template_app):
    view = _view(template_app)
    assert "bootstrap" not in [dep.name for dep in view.dependencies()]
    assert view.bslib_dependency() == ""
    names = [dep.name for dep in view.dependencies()]
    assert "bootstrap" in names
    # ui.page_html() adds these itself
    assert "jquery" not in names
    assert "shiny" not in names
    assert len(names) == len(set(names))


def test_guess_body_class(template_app):
    view = _view(template_app)
    classes = ["dark-mode", "shidashi-drawer-no-overlay", "fancy-scroll-y"]
    assert view.guess_body_class(classes) == "dark-mode fancy-scroll-y"
    assert view.guess_body_class("fancy-scroll-x dark-mode dark-mode") == "fancy-scroll-x dark-mode"
    assert view.guess_body_class([]) == ""


def test_module_title(template_app):
    assert _view(template_app, "getstarted").module_title() == "Get Started"
    assert _view(template_app, "page500").module_title() == "Error 500"
    assert _view(template_app, None).module_title() == ""


def test_module_drawer_is_namespaced(template_app):
    html = str(_view(template_app, "getstarted").module_drawer())
    assert 'id="getstarted-shidashi_drawer"' in html
    expected = _r_block(
        "getstarted.html",
        '<div class="shidashi-drawer">',
        '<div class="shidashi-drawer-overlay"></div>',
    )
    assert canonical(html) == canonical(expected)
    with pytest.raises(ValueError, match="module"):
        _view(template_app, None).module_drawer()


def test_back_top_button_matches_r(template_app):
    html = str(_view(template_app, "getstarted").back_top_button("rocket"))
    expected = _r_block(
        "getstarted.html", '<div class="shidashi-back-to-top">', "</div>\n  </div>\n</div>"
    )
    assert canonical(html) == canonical(expected)
    assert 'data-shidashi-action="drawer-toggle"' in html
    without_drawer = str(_view(template_app).back_top_button(open_drawer=False, title=""))
    assert "drawer-toggle" not in without_drawer
    assert "dropdown-header" not in without_drawer
    assert "fa-chevron-up" in without_drawer


def test_sidebar_matches_r_fixture(make_template):
    yaml_text = (FIXTURES / "modules.yaml").read_text(encoding="utf-8")
    app = load_app(make_template({"modules.yaml": yaml_text}))
    sidebar = _view(app, None, "fixturesharedid").sidebar()
    expected = (FIXTURES / "sidebar.html").read_text(encoding="utf-8")
    assert skeleton(sidebar, skip_content=False) == skeleton(expected, skip_content=False)


def test_labels_are_escaped_once(make_template):
    app = load_app(
        make_template({"modules.yaml": 'modules:\n  demo:\n    label: "A & B <x>"\n'})
    )
    sidebar = _view(app).sidebar()
    assert "A &amp; B &lt;x&gt;" in sidebar
    assert "&amp;amp;" not in sidebar
    assert "<x>" not in sidebar
