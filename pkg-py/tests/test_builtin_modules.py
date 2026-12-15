"""The modules of the builtin template: their pages show Python instructions."""

from __future__ import annotations

import re

from _helpers import render


def _anchors(html: str) -> list[str]:
    """The titles of the page's sections (the back-to-top menu lists them)."""
    return re.findall(r'<h2 class="shidashi-anchor">(.*?)</h2>', html)


def test_getstarted_shows_python_commands(template_app):
    html = render(template_app, "module=getstarted&shared_id=abc")
    assert _anchors(html) == [
        "Pre-requisite for this tutorial",
        "Start with a default template",
        "Run the dashboard",
    ]
    for command in [
        "pip install shidashi",
        "shidashi create mydashboard",
        "shiny run --reload app.py",
        "python -m shidashi run mydashboard",
    ]:
        assert command in html
    assert 'id="getstarted-shidashi_drawer"' in html


def test_filestructure_sections(template_app):
    html = render(template_app, "module=filestructure&shared_id=abc")
    assert _anchors(html) == [
        "Application structure",
        "Module structure",
        "Module frame",
        "Server pattern",
        "modules.yaml",
    ]
    assert re.findall(r'<code class="([^"]+)">', html) == ["text", "python", "html", "python", "yaml"]
    for name in ["app.py", "index.html", "modules.yaml", "views/", "www/", "module.py"]:
        assert name in html
    assert "|-- " in html
    assert "`-- " in html
