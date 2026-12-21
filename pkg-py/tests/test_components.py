"""Components in shidashi.ui: their HTML matches R's for the same arguments
(fixtures/r/components/, from make-r-fixtures.R), ids get the module prefix,
and the renderers send what the browser's output bindings read."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable

import pytest
from htmltools import TagList
from shiny import module
from shiny.session import session_context

import shidashi
from _helpers import _ICON_CLASS, FIXTURES, canonical, load_app, make_session, render
from shidashi import ui

LINK = "https://github.com/dipterix"

# The Python calls that match make-r-fixtures.R's calls, by fixture name
CASES: dict[str, Callable[[], object]] = {
    "card": lambda: ui.card(
        "Card title",
        "Body text",
        footer="Footer text",
        tools=[ui.card_tool(widget="link", href=LINK), ui.card_tool(widget="collapse")],
        id="card_one",
        class_body="height-300",
    ),
    "card-resizable": lambda: ui.card(
        "Resizable card",
        "Body text",
        resizable=True,
        start_collapsed=True,
        class_body="height-300",
        style_header=["color: red", "padding: 4px"],
    ),
    "card2": lambda: ui.card2("Card 2", "Main body", "Side body", id="card_two"),
    "card-tabset": lambda: ui.card_tabset(
        "Tab one",
        "Tab two",
        id="tabset_one",
        title="Tabs",
        names=["First", "Second"],
        active="Second",
        tools=ui.card_tool(widget="link", href=LINK),
    ),
    "info-box": lambda: ui.info_box("Message", icon="cogs", class_icon="bg-red"),
    "info-box-no-icon": lambda: ui.info_box("No icons", icon=None),
    "flip-box": lambda: ui.flip_box(
        "Front side", "Back side", active_on="click-front", id="flip_one"
    ),
    "accordion": lambda: ui.accordion(
        ui.accordion_item("Item 1", "Body 1", collapsed=False, item_id="item_one"),
        ui.accordion_item("Item 2", "Body 2", footer="Footer 2", item_id="item_two"),
        id="accordion_one",
        style_header="background: #eee",
    ),
    "progress": lambda: ui.output_progress("progress_one", value=30, size="sm"),
    "clipboard": lambda: ui.output_clipboard("clip_one", clip_text="Copied text"),
    "clipboard-tool": lambda: ui.output_clipboard(
        "clip_two", clip_text="Copied text", as_card_tool=True
    ),
    "card-badge": lambda: ui.card_badge("New", class_="bg-success"),
    "card-recalculate-badge": lambda: ui.card_recalculate_badge(),
    "card-tool-flip": lambda: ui.card_tool(widget="flip"),
    "card-tool-refresh": lambda: ui.card_tool(id="refresh_one", widget="refresh", title="Refresh"),
    "card-tool-custom": lambda: ui.card_tool(widget="custom", icon="cogs", title="Custom"),
    "flex": lambda: ui.flex_container(
        ui.flex_item("A", size=2),
        ui.flex_item("B", align="center", class_="x", order=1),
        style="height: 100px",
    ),
}


def _html(component: object) -> str:
    return TagList(component).render()["html"]  # type: ignore[arg-type]


def _comparable(html: str) -> list[tuple[object, ...]]:
    """canonical(), with classes as sorted sets and without Font Awesome's
    classes and icon labels: R renames old icon names ("cogs" -> "fa-gears")."""
    items: list[tuple[object, ...]] = []
    for item in canonical(html):
        if item[0] != "start":
            items.append(item)
            continue
        attrs = []
        for key, value in item[2]:  # type: ignore[misc]
            if key == "aria-label" and item[1] == "i":
                continue
            if key == "class":
                value = " ".join(sorted(c for c in value.split() if not _ICON_CLASS.fullmatch(c)))
            attrs.append((key, value))
        items.append(("start", item[1], tuple(attrs)))
    return items


# Differences from R on purpose: R's clipboard card tool is also an action
# button with the output's id (BUGS.md R11)
NOT_AS_IN_R = {"clipboard-tool": (" action-button", "")}


@pytest.mark.parametrize("name", sorted(CASES))
def test_matches_r(name):
    expected = (FIXTURES / "components" / f"{name}.html").read_text(encoding="utf-8")
    if name in NOT_AS_IN_R:
        expected = expected.replace(*NOT_AS_IN_R[name])
    assert _comparable(_html(CASES[name]())) == _comparable(expected)


def test_clipboard_tool_is_not_an_input():
    # an action button with the output's id would be an input too: py-shiny's
    # dev mode (the default of shiny run) shows "Shared input/output IDs"
    html = _html(ui.output_clipboard("clip", as_card_tool=True))
    assert "action-button" not in html
    assert 'id="clip"' in html
    assert "shidashi-clipboard-output" in html


def test_every_fixture_has_a_case():
    fixtures = {path.stem for path in (FIXTURES / "components").glob("*.html")}
    assert fixtures == set(CASES)


def _with_ids() -> TagList:
    return TagList(
        ui.card("Card", "Body", id="card"),
        ui.card2("Card 2", "Main", id="card2"),
        ui.card_tool(id="tool", widget="refresh"),
        ui.card_tabset("Tab", names=["Tab"], id="tabs"),
        ui.flip_box("Front", "Back", id="flip"),
        ui.accordion(ui.accordion_item("Item", "Body", item_id="item"), id="acc"),
        ui.output_progress("prog"),
        ui.output_clipboard("clip"),
        ui.output_clipboard("cliptool", as_card_tool=True),
        # set_card_badge(id=...) adds the prefix, so the badge's id has it too
        ui.card_badge("New", id="badge"),
        ui.card_recalculate_badge(id="recalc"),
    )


PREFIXED = [
    'id="mod-card"',
    'id="mod-card2"',
    'id="mod-tool"',
    'id="mod-tabs"',
    'id="mod-tabs-1-tab"',
    'href="#mod-tabs-1"',
    'id="mod-flip"',
    'id="mod-acc"',
    'id="mod-item"',
    'data-bs-parent="#mod-acc"',
    'id="mod-prog"',
    'id="mod-clip"',
    'id="mod-cliptool"',
    'id="mod-badge"',
    'id="mod-recalc"',
]


def test_ids_get_module_prefix_in_module_ui():
    @module.ui
    def components():
        return _with_ids()

    html = _html(components("mod"))
    for text in PREFIXED:
        assert text in html


def test_ids_get_module_prefix_in_a_session(template_app):
    # server code: a toast's body or an inserted tab, made in a module session
    session, _ = make_session(template_app)
    with session_context(session.make_scope("mod")):
        html = _html(_with_ids())
    for text in PREFIXED:
        assert text in html


def test_ids_without_module_stay_as_given():
    html = _html(_with_ids())
    assert 'id="card"' in html
    assert 'data-bs-parent="#acc"' in html
    assert "mod-" not in html


CUSTOM_CARD = '<div class="my-card" data-title="{{ data_title }}">{{ body }}</div>\n'

CARD_MODULE = """\
from shiny import module

from shidashi import ui


@module.ui
def module_ui():
    return ui.card("Custom", "Card body")


@module.server
def module_server(input, output, session):
    pass
"""


def test_component_uses_app_views(make_template):
    root = make_template(
        {
            "modules.yaml": "modules:\n  demo:\n    label: Demo\n",
            "modules/demo/module.py": CARD_MODULE,
            "views/card.html": CUSTOM_CARD,
        }
    )
    app = load_app(root)
    # in a page that the app renders
    page = render(app, "module=demo")
    assert '<div class="my-card" data-title="Custom">Card body</div>' in page
    # in server code of the app's sessions
    session, _ = make_session(app)
    with session_context(session):
        assert 'class="my-card"' in _html(ui.card("Custom", "Body"))
    # elsewhere: the builtin views
    assert "my-card" not in _html(ui.card("Custom", "Body"))
    assert "card-single" in _html(ui.card("Custom", "Body"))


def test_accordion_sets_parent_id():
    item = ui.accordion_item("Item", "Body", item_id="item")
    alone = _html(item)
    assert 'data-bs-parent="#accordion-' in alone
    # the same item in an accordion takes its id; the item itself is unchanged
    assert 'data-bs-parent="#acc"' in _html(ui.accordion(item, id="acc"))
    assert _html(item) == alone
    styled = _html(ui.accordion(item, id="acc", style_body="color: red"))
    assert '<div class="card-body" style="color: red">' in styled
    with pytest.raises(TypeError, match="accordion_item"):
        ui.accordion(ui.card("Not an item"), id="acc")  # type: ignore[arg-type]


def test_card_resizable_default_height():
    def body_class(class_body: str) -> str:
        html = _html(ui.card("T", "B", resizable=True, class_body=class_body))
        return html.split('class="card-body ', 1)[1].split('"', 1)[0]

    assert body_class("") == "height-400 resize-vertical flex-container no-padding"
    # a size that is a multiple of 50 replaces the default height
    assert body_class("min-height-250") == "resize-vertical flex-container no-padding min-height-250"
    assert body_class("height-333") == "height-400 resize-vertical flex-container no-padding height-333"


def test_inline_tags_are_spaced_as_in_r():
    # R writes every tag on its own line, so buttons and badges in a row have
    # a space between them in the browser; py-htmltools leaves the space out
    # around inline tags unless asked
    tools = [ui.card_tool(widget="collapse"), ui.card_tool(widget="maximize")]
    assert re.search(r"</a>\s+<a", _html(ui.card("T", "B", tools=tools)))
    badges = [ui.card_badge("New"), ui.card_recalculate_badge(), ui.as_badge("3|bg-warning")]
    assert len(re.findall(r"</span>\s+<span", _html(ui.card("T", "B", tools=badges)))) == 2
    assert re.search(r"Initializing</span>\s+<span", _html(ui.output_progress("p")))


def test_info_box_without_icon_class():
    # R's class_icon = NULL
    html = _html(ui.info_box("Calendars", icon="calendar", class_icon=None))
    assert '<span class="info-box-icon">' in html


def test_card_data_title():
    assert 'data-title="Padded"' in _html(ui.card("  Padded \n", "B"))
    assert 'data-title="Text"' in _html(ui.card(["Text", ui.card_badge("New")], "B"))
    assert 'data-title=""' in _html(ui.card(ui.card_badge("New"), "B"))


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: ui.card("T", id='a"b'), "id"),
        (lambda: ui.card_tool(widget="custom"), "icon"),
        (lambda: ui.card_tool(widget="spin"), "widget"),  # type: ignore[arg-type]
        (lambda: ui.card_tabset("A", "B", names=["A"]), "names"),
        (lambda: ui.flip_box("F", "B", active_on="manual"), "id"),
        (lambda: ui.flip_box("F", "B", active_on="hover", id="f"), "active_on"),  # type: ignore[arg-type]
        (lambda: ui.card_recalculate_badge(event_name=""), "event_name"),
        (lambda: ui.output_progress("p", size="lg"), "size"),  # type: ignore[arg-type]
        (lambda: ui.flex_item("A", align="middle"), "align"),  # type: ignore[arg-type]
        (lambda: ui.flex_container("A", direction="diagonal"), "direction"),  # type: ignore[arg-type]
    ],
)
def test_invalid_arguments_raise(make, message):
    with pytest.raises(ValueError, match=message):
        make()


def test_default_ids_are_random():
    first, second = _html(ui.card_tabset("A", names=["A"])), _html(ui.card_tabset("A", names=["A"]))
    assert 'id="tabset-' in first
    assert first != second
    assert 'id="clipboard' in _html(ui.output_clipboard())


def test_output_progress_clamps_value():
    assert 'style="width: 100%"' in _html(ui.output_progress("p", value=150))
    assert 'style="width: 0%"' in _html(ui.output_progress("p", value=-3))


def _rendered(renderer: type, value: object) -> object:
    @renderer
    def out():
        return value

    return asyncio.run(out.render())


def test_render_progress_clamps():
    assert _rendered(shidashi.render_progress, 150) == {"value": 100, "description": None}
    assert _rendered(shidashi.render_progress, -5) == {"value": 0, "description": None}
    assert _rendered(shidashi.render_progress, 42.7) == {"value": 42, "description": None}
    assert _rendered(shidashi.render_progress, {"value": 30, "description": "Almost"}) == {
        "value": 30,
        "description": "Almost",
    }
    assert _rendered(shidashi.render_progress, {"description": "Starting"}) == {
        "value": 0,
        "description": "Starting",
    }
    # R sends 0 for NULL; py-shiny would send null, which the browser's
    # binding cannot read (value.value)
    assert _rendered(shidashi.render_progress, None) == {"value": 0, "description": None}


def test_render_clipboard_text():
    assert _rendered(shidashi.render_clipboard, "Copy me") == "Copy me"
    assert _rendered(shidashi.render_clipboard, ["line 1", "line 2"]) == "line 1\nline 2"
    assert _rendered(shidashi.render_clipboard, 42) == "42"


def test_renderers_make_their_outputs():
    progress = shidashi.render_progress(lambda: 1)
    progress._set_output_metadata(output_id="prog")
    assert 'class="shidashi-progress-output progress-group" id="prog"' in str(
        progress.auto_output_ui()
    )
    clipboard = shidashi.render_clipboard(lambda: "x")
    clipboard._set_output_metadata(output_id="clip")
    assert '<div id="clip" class="shidashi-clipboard-output">' in str(clipboard.auto_output_ui())
