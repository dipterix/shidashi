"""The Python template's pages have the DOM of R's (fixtures/r, made by
make-r-fixtures.R): the same elements, classes, ids and data-shidashi-*
attributes. Module content and the sidebar items are compared elsewhere."""

from __future__ import annotations

import pytest

from _helpers import FIXTURES, render, skeleton


@pytest.mark.parametrize(
    ("query", "fixture", "skip_content"),
    [
        ("", "index.html", False),
        ("module=getstarted&shared_id=fixturesharedid", "getstarted.html", True),
        ("module=page500&shared_id=fixturesharedid", "page500.html", False),
        ("module=nope&shared_id=fixturesharedid", "404.html", False),
        ("module=card&shared_id=fixturesharedid", "card.html", True),
        ("module=widgets&shared_id=fixturesharedid", "widgets.html", True),
        ("module=demo&shared_id=fixturesharedid", "demo.html", True),
        ("module=session_events&shared_id=fixturesharedid", "session_events.html", True),
    ],
)
def test_page_matches_r(template_app, query, fixture, skip_content):
    expected = (FIXTURES / fixture).read_text(encoding="utf-8")
    actual = render(template_app, query)
    assert skeleton(actual, skip_content=skip_content) == skeleton(
        expected, skip_content=skip_content
    )
