"""Module ids, page queries, modules.yaml and the sidebar model (R: load_module,
adminlte_sidebar)."""

import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

from shidashi._modules import (
    Divider,
    MenuGroup,
    MenuItem,
    import_module,
    is_module_id,
    module_dirs,
    module_label,
    parse_query,
    read_settings,
    sidebar_entries,
)

# R's bslib-bare modules.yaml, copied by hand
R_YAML = Path(__file__).parent / "fixtures" / "r" / "modules.yaml"


def _kind(entry: Divider | MenuItem | MenuGroup) -> str:
    if isinstance(entry, Divider):
        return f"divider:{entry.name}"
    if isinstance(entry, MenuItem):
        return f"item:{entry.module_id}"
    return f"group:{entry.name}[{','.join(item.module_id for item in entry.items)}]"


@pytest.mark.parametrize(
    ("query", "module"),
    [
        ("", None),
        ("module=getstarted", "getstarted"),
        ("?module=getstarted&shared_id=x", "getstarted"),
        ("module=a&module=b", "a"),
    ],
)
def test_parse_query_module(query: str, module: str | None):
    assert parse_query(query)[0] == module


def test_parse_query_cleans_shared_id():
    assert parse_query("shared_id=AbC-1_x!")[1] == "abc1_x"


def test_parse_query_makes_shared_id():
    assert re.fullmatch(r"[a-z0-9]{26}", parse_query("module=x")[1])


@pytest.mark.parametrize(
    ("name", "ok"),
    [
        ("getstarted", True),
        ("page500", True),
        ("_x", True),
        ("1abc", False),
        ("a-b", False),
        ("class", False),
        ("", False),
        ("../x", False),
        ("a.b", False),
    ],
)
def test_is_module_id(name: str, ok: bool):
    assert is_module_id(name) is ok


def test_module_dirs_rejects_bad_folder_names(tmp_path: Path):
    (tmp_path / "modules" / "bad-name").mkdir(parents=True)
    with pytest.raises(ValueError, match="bad-name"):
        module_dirs(tmp_path)


def test_module_dirs_skips_hidden_and_dunder(tmp_path: Path):
    for name in ("__pycache__", ".cache", "ok"):
        (tmp_path / "modules" / name).mkdir(parents=True)
    (tmp_path / "modules" / "__init__.py").write_text("")
    assert module_dirs(tmp_path) == ["ok"]


def test_read_settings_missing_or_empty(tmp_path: Path):
    assert read_settings(tmp_path) == {}
    (tmp_path / "modules.yaml").write_text("")
    assert read_settings(tmp_path) == {}


def test_module_label():
    settings = yaml.safe_load(R_YAML.read_text())
    assert module_label(settings, "getstarted") == "Get Started"
    assert module_label(settings, "nope") == ""
    assert module_label(settings, None) == ""


def test_sidebar_entries_follow_r_order():
    entries = sidebar_entries(yaml.safe_load(R_YAML.read_text()), "sid")
    assert [_kind(x) for x in entries] == [
        "item:getstarted",
        "divider:Components",
        "group:Cards[card,widgets]",
        "group:Widgets[output_widgets,stream_viz,session_events]",
        "divider:AI Agents",
        "group:Agents[aiagent,mcpsetup]",
        "divider:Extras",
        "item:demo",
        "item:filestructure",
        "item:page500",
    ]
    first, cards = entries[0], entries[2]
    assert isinstance(first, MenuItem)
    assert first.href == "?module=getstarted&shared_id=sid"
    assert isinstance(cards, MenuGroup)
    assert cards.open is True


def test_sidebar_href_puts_extra_keys_first():
    entries = sidebar_entries({"modules": {"m": {"label": "M", "tab": "x"}}}, "sid")
    assert entries == [MenuItem("m", "M", "", "", "?tab=x&module=m&shared_id=sid")]


def test_sidebar_tolerates_sparse_settings():
    assert sidebar_entries({}, "s") == []
    entries = sidebar_entries(
        {
            "groups": {"G": {}},
            "modules": {"a": {}, "b": {"group": "G", "order": 2}, "h": {"hidden": True}},
        },
        "s",
    )
    # a: no group, order 9999; b: group order 9999 (missing) + 2/10000
    assert [_kind(x) for x in entries] == ["item:a", "group:G[b]"]
    first = entries[0]
    assert isinstance(first, MenuItem)
    assert first.label == "No Label"


def test_import_module(make_template, tmp_path):
    root = make_template({"modules/demo/module.py": "VALUE = 1\n"})
    sys.path.insert(0, str(root))
    assert import_module(root, "demo").VALUE == 1
    with pytest.raises(LookupError, match="module.py"):
        import_module(root, "page500")
    with pytest.raises(LookupError):
        import_module(root, "../demo")
    # a second template whose `modules` package is not the one imported
    other = tmp_path / "other"
    shutil.copytree(root, other)
    with pytest.raises(ImportError, match="in the way"):
        import_module(other, "demo")
