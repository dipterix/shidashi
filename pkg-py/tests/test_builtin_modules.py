"""The modules of the builtin template: every page loads and every module
server starts cleanly, the example pages have R's sections, and the guides
show Python instructions."""

from __future__ import annotations

import re
from html.parser import HTMLParser

import pytest
import yaml
from shiny.module import ResolvedId
from shiny.types import ActionButtonValue

import shidashi
from _helpers import (
    BUILTIN,
    FIXTURES,
    RecordingConnection,
    custom,
    make_session,
    render,
    run_in_session,
    start_outputs,
)

MODULES = sorted(yaml.safe_load((BUILTIN / "modules.yaml").read_text(encoding="utf-8"))["modules"])
# Modules with their own frame (modules/<id>/module-ui.html)
OWN_FRAME = {path.parent.name for path in (BUILTIN / "modules").glob("*/module-ui.html")}
# Outputs that render when the page opens (Demo's analysis waits for a click)
RENDERED_AT_START = {
    "card": {"card_defaulttool_plot", "card_tool_plot", "card2_plot"},
    "widgets": {
        "prog_1",
        "infobox_progress",
        "flip_box_plot",
        "flip_card_plot",
        "flip_card_table",
        "current_module_info",
        "resize_demo_plot",
        "resize_demo_plot2",
    },
    "demo": {
        "sales_report",
        "sales_table",
        "iris_plot",
        "iris_plot_data",
        "distibution_hint",
        "summary_hint",
    },
    "session_events": {
        "session_entry_info",
        "shared_id_display",
        "local_event_log",
        "global_event_log",
    },
}


class _Elements(HTMLParser):
    """Each element's tag, id, classes and text (its own and its children's)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[dict[str, object]] = []
        self._open: list[dict[str, object]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: value or "" for key, value in attrs}
        element: dict[str, object] = {
            "tag": tag,
            "id": attr.get("id", ""),
            "classes": attr.get("class", "").split(),
            "text": "",
        }
        self.elements.append(element)
        if tag not in ("br", "hr", "img", "input", "link", "meta"):
            self._open.append(element)

    def handle_endtag(self, tag: str) -> None:
        if self._open:
            self._open.pop()

    def handle_data(self, data: str) -> None:
        for element in self._open:
            element["text"] = f"{element['text']}{data}"


def _elements(html: str) -> list[dict[str, object]]:
    parser = _Elements()
    parser.feed(html)
    parser.close()
    return parser.elements


def _titles(html: str) -> list[tuple[object, str]]:
    """The section titles: h3 elements and elements of class shidashi-anchor."""
    return [
        (e["tag"], " ".join(str(e["text"]).split()))
        for e in _elements(html)
        if e["tag"] == "h3" or "shidashi-anchor" in e["classes"]  # type: ignore[operator]
    ]


def _number(text: str) -> int | float | None:
    if not text:
        return None
    value = float(text)
    return int(value) if value.is_integer() else value


class _InputValues(HTMLParser):
    """The values that the page's inputs report when it opens, by id: as
    numbers for sliders and numeric inputs, as text for text inputs and
    selects, and 0 for buttons (which events ignore)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.values: dict[str, object] = {}
        self._select = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: value or "" for key, value in attrs}
        input_id = attr.get("id", "")
        classes = attr.get("class", "").split()
        if tag == "option" and self._select:
            if "selected" in attr or self._select not in self.values:
                self.values[self._select] = attr.get("value", "")
        elif not input_id:
            return
        elif tag == "select":
            self._select = input_id
        elif "action-button" in classes:
            self.values[input_id] = ActionButtonValue(0)
        elif tag == "input" and "js-range-slider" in classes:
            self.values[input_id] = _number(attr.get("data-from", ""))
        elif tag == "input" and attr.get("type") == "number":
            self.values[input_id] = _number(attr.get("value", ""))
        elif tag == "input" and attr.get("type") == "text":
            self.values[input_id] = attr.get("value", "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "select":
            self._select = ""


def _input_values(html: str) -> dict[str, object]:
    parser = _InputValues()
    parser.feed(html)
    parser.close()
    return parser.values


def _outputs(html: str) -> list[dict[str, object]]:
    """The outputs that Shiny binds: elements of an output class with an id
    (code blocks use the clipboard class without one)."""
    return [
        e
        for e in _elements(html)
        if e["id"]
        and any(re.fullmatch(r"(shiny|shidashi)-[\w-]*output", c) for c in e["classes"])  # type: ignore[union-attr]
    ]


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
        "Template syntax",
        "Server pattern",
        "modules.yaml",
    ]
    assert re.findall(r'<code class="([^"]+)">', html) == [
        "text",
        "python",
        "html",
        "html",
        "python",
        "yaml",
    ]
    for name in ["app.py", "index.html", "modules.yaml", "views/", "www/", "module.py"]:
        assert name in html
    assert "|-- " in html
    assert "`-- " in html
    # the frame and the syntax section are in R syntax, which the R package runs too
    assert "{{ module_ui() }}" in html
    assert "{{ view." not in html
    assert "view.page_title()" in html
    assert "@shidashi.effect" in html


@pytest.mark.parametrize("module_id", [None, *MODULES, "missing"])
def test_every_page_loads(template_app, module_id):
    html = render(template_app, "" if module_id is None else f"module={module_id}&shared_id=abc")
    if module_id == "page500":
        assert "Internal Server Error" in html
        return
    assert "500 Error Page" not in html
    if module_id is None or module_id == "missing":
        return
    if module_id not in OWN_FRAME:
        assert f'id="{module_id}-shidashi_drawer"' in html
    # outputs get the module's prefix; random clipboard ids have no server side
    for element in _outputs(html):
        output_id = str(element["id"])
        if not output_id.startswith("clipboard"):
            assert output_id.startswith(f"{module_id}-"), element


def _open_page(
    template_app: shidashi.App, module_id: str, inputs: dict[str, object] | None = None
) -> RecordingConnection:
    """Run the module's server as when the browser opens its page: every input
    has its starting value (``inputs`` overrides some, by id without the
    module prefix), and every output on the page is shown."""
    session, conn = make_session(template_app, f"module={module_id}&shared_id=abc")
    start_outputs(session)
    page = render(template_app, f"module={module_id}&shared_id=abc")
    values = _input_values(page)
    values.update({f"{module_id}-{name}": value for name, value in (inputs or {}).items()})
    for input_id, value in values.items():
        session.input[ResolvedId(input_id)]._set(value)
    # what the browser reports for the page's outputs: py-shiny runs only the
    # outputs that are shown, and render.plot waits for the plot's size
    session.input[".clientdata_pixelratio"]._set(1)
    for element in _outputs(page):
        clientdata = f".clientdata_output_{element['id']}"
        session.input[ResolvedId(f"{clientdata}_hidden")]._set(False)
        if "shiny-plot-output" in element["classes"]:  # type: ignore[operator]
            session.input[ResolvedId(f"{clientdata}_width")]._set(600)
            session.input[ResolvedId(f"{clientdata}_height")]._set(400)
    run_in_session(session, lambda: shidashi.run_module(session))
    return conn


def _values(conn: RecordingConnection) -> dict[str, object]:
    """The outputs' values; an output that waits for an input sends None."""
    return {
        name: value
        for m in conn.messages
        for name, value in m.get("values", {}).items()
        if value is not None
    }


def _errors(conn: RecordingConnection) -> dict[str, str]:
    return {name: e["message"] for m in conn.messages for name, e in m.get("errors", {}).items()}


@pytest.mark.parametrize("module_id", MODULES)
def test_every_module_server_starts_without_error_toast(template_app, module_id):
    conn = _open_page(template_app, module_id)
    toasts = custom(conn, "shidashi.show_notification")
    assert [t for t in toasts if "bg-danger" in t["class"]] == []
    assert not conn.closed
    # py-shiny shows output errors in red after "Error:" and prints their
    # tracebacks, so no page opens with one
    assert _errors(conn) == {}
    expected = {f"{module_id}-{name}" for name in RENDERED_AT_START.get(module_id, set())}
    assert expected <= set(_values(conn)), expected - set(_values(conn))


@pytest.mark.parametrize(
    ("inputs", "hint", "message"),
    [
        ({}, "distibution_hint", "Please press the refresh button on the top-right tool bar"),
        ({}, "summary_hint", "Please press the refresh button on the top-right tool bar"),
        ({"iris_threshold": 3}, "iris_plot_hint", "No data point selected"),
    ],
)
def test_demo_hints_look_like_r_validate(template_app, inputs, hint, message):
    # R's validate(need(...)) shows grey text without "Error:" (shiny's
    # validation style); py-shiny has no such errors, so the Demo shows its
    # hints as html in that style
    conn = _open_page(template_app, "demo", inputs)
    html = str(_values(conn)[f"demo-{hint}"])
    assert 'class="shiny-output-error-validation"' in html
    assert message in html
    assert _errors(conn) == {}


@pytest.mark.parametrize("module_id", ["card", "widgets", "demo", "session_events"])
def test_example_page_sections_match_r(template_app, module_id):
    html = render(template_app, f"module={module_id}&shared_id=abc")
    expected = (FIXTURES / f"{module_id}.html").read_text(encoding="utf-8")
    assert _titles(html) == _titles(expected)


def test_card_page_uses_the_card_controls_of_demo_card_r(template_app):
    # R defines ui_card_controls() twice; the page shows demo-card.R's (R10)
    html = render(template_app, "module=card&shared_id=abc")
    for text in ['data-title="Card Expand"', 'data-title="Cardset"', 'data-title="Card2"']:
        assert text in html


def test_getstarted_mentions_the_demo_extra(template_app):
    html = render(template_app, "module=getstarted&shared_id=abc")
    # quoted, as zsh would expand the brackets
    assert 'pip install "shidashi[demo]"' in html


@pytest.mark.parametrize(
    ("module_id", "table", "number"),
    [
        ("demo", "sales_table", "7.40"),
        ("demo", "iris_plot_data", r"\d\.\d\d"),
        ("widgets", "flip_card_table", r"\d\.\d\d"),
    ],
)
def test_tables_show_decimals_as_r(template_app, module_id, table, number):
    # R's renderTable() shows doubles with two decimals
    conn = _open_page(template_app, module_id)
    html = str(_values(conn)[f"{module_id}-{table}"])
    cells = re.findall(r"<td>([^<]*)</td>", html)
    assert any(re.fullmatch(number, cell) for cell in cells), cells[:12]
    assert not any(re.fullmatch(r"\d+\.\d", cell) for cell in cells), cells[:12]


def test_demo_summary_table_shows_after_the_analysis(template_app):
    # the refresh tool runs the analysis (about 2 s of progress steps)
    conn = _open_page(template_app, "demo", {"refresh": ActionButtonValue(1)})
    assert _errors(conn) == {}
    assert "<td>A</td>" in str(_values(conn)["demo-summary_table"])
