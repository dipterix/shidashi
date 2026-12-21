"""html_highlight_code(): code blocks that copy on click (R: html_highlight_code())."""

from __future__ import annotations

from html.parser import HTMLParser

from shidashi.ui import html_highlight_code


class _Code(HTMLParser):
    """The attributes of the pre and the code tags, and the code's text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pre: dict[str, str | None] = {}
        self.code: dict[str, str | None] = {}
        self.text = ""
        self._in_code = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "pre":
            self.pre = dict(attrs)
        elif tag == "code":
            self.code = dict(attrs)
            self._in_code = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "code":
            self._in_code = False

    def handle_data(self, data: str) -> None:
        if self._in_code:
            self.text += data


def _parse(html: str) -> _Code:
    parser = _Code()
    parser.feed(html)
    parser.close()
    return parser


def test_code_is_escaped_and_copyable():
    html = str(html_highlight_code("a < b and 'x'"))
    parsed = _parse(html)
    assert parsed.text == "a < b and 'x'"
    assert parsed.pre["data-clipboard-text"] == "a < b and 'x'"
    assert str(parsed.pre["class"]).split() == [
        "pre-compact",
        "no-padding",
        "bg-gray-90",
        "overflow-visible-on-hover",
        "clipboard-btn",
        "shidashi-clipboard-output",
    ]
    assert parsed.pre["role"] == "button"
    assert parsed.pre["title"] == "Click to copy!"
    assert parsed.code["class"] == "python"
    assert "a < b" not in html


def test_code_without_copy():
    html = str(
        html_highlight_code(
            "x: 1", copy_on_click=False, class_="extra", language="yaml", hover="overflow-auto"
        )
    )
    assert "clipboard-btn" not in html
    assert "data-clipboard-text" not in html
    parsed = _parse(html)
    assert str(parsed.pre["class"]).split() == [
        "pre-compact",
        "no-padding",
        "bg-gray-90",
        "overflow-auto",
        "extra",
    ]
    assert parsed.code["class"] == "yaml"
    assert parsed.text == "x: 1"


def test_code_is_dedented():
    parsed = _parse(str(html_highlight_code("\n    x = 1\n    if x:\n        y = 2\n")))
    assert parsed.text == "x = 1\nif x:\n    y = 2"
    assert parsed.pre["data-clipboard-text"] == "x = 1\nif x:\n    y = 2"
