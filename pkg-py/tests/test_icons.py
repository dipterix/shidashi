"""Font Awesome icons and badges, as R's as_icon() and as_badge() print them."""

from pathlib import Path

import pytest
from htmltools import TagList
from shiny import ui

from shidashi.ui import as_badge, as_icon, font_awesome_dependency


def test_as_icon_renders_style_name_and_extra_classes():
    html = str(as_icon("rocket", class_="nav-icon fas"))
    # R prints the same class string
    assert 'class="fas fa-rocket nav-icon"' in html
    assert 'role="presentation"' in html
    assert 'aria-label="rocket icon"' in html


def test_as_icon_keeps_a_given_style():
    assert 'class="fab fa-github"' in str(as_icon("github", class_="fab"))


def test_as_icon_attaches_font_awesome_6():
    deps = TagList(as_icon("rocket")).get_dependencies()
    assert [(d.name, str(d.version)) for d in deps] == [("font-awesome", "6.5.2")]


def test_font_awesome_files_are_shipped():
    src = Path(font_awesome_dependency().source_path_map()["source"])
    for name in (
        "css/all.min.css",
        "css/v4-shims.min.css",
        "webfonts/fa-solid-900.woff2",
        "LICENSE.txt",
    ):
        assert (src / name).is_file(), name


def test_as_icon_empty_is_empty_string():
    assert as_icon(None) == ""
    assert as_icon("") == ""


def test_as_icon_adds_classes_to_a_tag_and_drops_fa():
    tag = as_icon(ui.tags.i(class_="fa custom"), class_="nav-icon fas")
    # R: combine_class(), then remove "fa" unless it was asked for
    assert not isinstance(tag, str)
    assert tag.attrs["class"] == "custom nav-icon fas"


@pytest.mark.parametrize(
    ("badge", "html"),
    [
        ("New|bg-success", '<span class="right badge bg-success">New</span>'),
        ("3", '<span class="right badge">3</span>'),
    ],
)
def test_as_badge_matches_r(badge: str, html: str):
    assert str(as_badge(badge)) == html


def test_as_badge_empty_and_tag():
    assert as_badge(None) == ""
    assert as_badge("") == ""
    tag = as_badge(ui.span("x", class_="bg-info"))
    assert not isinstance(tag, str)
    assert tag.attrs["class"] == "bg-info right badge"
