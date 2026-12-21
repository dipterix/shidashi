"""A template's modules: their ids, the page query, modules.yaml and the
sidebar it describes (R: load_module(), module_info(), adminlte_sidebar())."""

from __future__ import annotations

import importlib
import keyword
import math
import re
import secrets
import string
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any
from urllib.parse import parse_qs, urlencode

import yaml

_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SHARED_ID_ALPHABET = string.ascii_lowercase + string.digits
# modules.yaml keys that describe a menu item; any other key goes into its link
_ITEM_KEYS = frozenset({"order", "group", "label", "icon", "badge", "module", "hidden", "enable_comments"})
# The order of modules and groups that do not give one
_DEFAULT_ORDER = 9999.0


@dataclass(frozen=True)
class Divider:
    """A section header in the sidebar."""

    name: str


@dataclass(frozen=True)
class MenuItem:
    """A sidebar link that opens a module."""

    module_id: str
    label: str
    icon: str
    badge: str
    href: str


@dataclass(frozen=True)
class MenuGroup:
    """A sidebar group holding the links of its modules."""

    name: str
    icon: str
    badge: str
    open: bool
    items: tuple[MenuItem, ...]


def is_module_id(name: str) -> bool:
    """Whether ``name`` can be a module id: a Python identifier, not a keyword."""
    return bool(_ID.fullmatch(name)) and not keyword.iskeyword(name)


def new_shared_id() -> str:
    """A random id that groups the pages of one dashboard window."""
    return "".join(secrets.choice(_SHARED_ID_ALPHABET) for _ in range(26))


def parse_query(query: str) -> tuple[str | None, str]:
    """The module id and the shared id in a page's query string.

    The first ``module`` value is the module id (``None`` without one). The
    shared id is lowercased and keeps only letters, digits and ``_``; without
    one, a new one is made (R: load_module()).
    """
    params = parse_qs(query.lstrip("?"))
    modules = params.get("module")
    module_id = modules[0] if modules else None
    shared_id = (params.get("shared_id") or [""])[0]
    shared_id = re.sub(r"[^a-z0-9_]", "", shared_id.lower())
    return module_id, shared_id or new_shared_id()


def module_dirs(root: Path) -> list[str]:
    """The names of the module folders in ``root/modules``, sorted.

    Folders whose names start with ``.`` or ``__`` are skipped. Any other
    folder must be named like a module id, or ValueError is raised.
    """
    folder = root / "modules"
    if not folder.is_dir():
        return []
    names = sorted(
        path.name
        for path in folder.iterdir()
        if path.is_dir() and not path.name.startswith((".", "__"))
    )
    bad = [name for name in names if not is_module_id(name)]
    if bad:
        raise ValueError(
            f"Module folders in {folder} must be named like Python identifiers"
            " (letters, digits and '_', not starting with a digit, not a"
            f" keyword): {', '.join(repr(name) for name in bad)}"
        )
    return names


def import_module(root: Path, module_id: str) -> ModuleType:
    """Import a module's ``modules/<id>/module.py`` as ``modules.<id>.module``.

    The template's root must be on sys.path (App puts it first). Raises
    LookupError when the module has no module.py, and ImportError when
    ``modules`` was found somewhere else than in ``root``.
    """
    path = root / "modules" / module_id / "module.py"
    if not is_module_id(module_id) or not path.is_file():
        raise LookupError(f"Module {module_id!r} has no module.py: {path}")
    imported = importlib.import_module(f"modules.{module_id}.module")
    if Path(imported.__file__ or "").resolve() != path.resolve():
        raise ImportError(
            f"'modules.{module_id}.module' was imported from {imported.__file__},"
            f" not from {path}: another package named 'modules' is in the way"
        )
    return imported


def read_settings(root: Path) -> dict[str, Any]:
    """The template's modules.yaml; an empty dict when it is missing or empty."""
    path = root / "modules.yaml"
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _mapping(value: object) -> dict[Any, Any]:
    return value if isinstance(value, dict) else {}


def _scalar(value: object) -> str | None:
    """A single YAML value as text; None for missing, lists and mappings."""
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return str(value)
    return None


def _number(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isnan(value):
        return float(value)
    return None


def module_label(settings: dict[str, Any], module_id: str | None) -> str:
    """The module's label in modules.yaml, or an empty string."""
    if module_id is None:
        return ""
    spec = _mapping(_mapping(settings.get("modules")).get(module_id))
    return _scalar(spec.get("label")) or ""


def module_info(settings: dict[str, Any], module_id: str) -> dict[str, str | None] | None:
    """A module as modules.yaml describes it: ``id``, ``group`` (``None`` for
    a group that ``groups`` does not list), ``label``, ``icon``, ``badge`` and
    ``url`` (``"/?<other keys>&module=<id>"``); ``None`` for a module that
    modules.yaml does not list (R: module_info())."""
    modules = _mapping(settings.get("modules"))
    if module_id not in modules:
        return None
    spec = _mapping(modules[module_id])
    groups = {str(name) for name in _mapping(settings.get("groups")) if str(name) != ""}
    group = spec.get("group")
    extra = [(str(key), str(value)) for key, value in spec.items() if key not in _ITEM_KEYS]
    return {
        "id": module_id,
        "group": group if isinstance(group, str) and group in groups else None,
        "label": _scalar(spec.get("label")) or "",
        "icon": _scalar(spec.get("icon")) or "",
        "badge": _scalar(spec.get("badge")) or "",
        "url": "/?" + urlencode([*extra, ("module", module_id)]),
    }


def sidebar_entries(
    settings: dict[str, Any], shared_id: str
) -> list[Divider | MenuItem | MenuGroup]:
    """The sidebar that modules.yaml describes, in display order.

    Modules sort by their order; a module in a group sorts by the group's order
    plus a ten-thousandth of its own, and the group shows where its first
    module would. A divider shows before the first module whose order is at
    least the divider's. Hidden modules are left out (R: adminlte_sidebar()).
    """
    dividers: list[tuple[str, float]] = []
    for name, spec in _mapping(settings.get("divider")).items():
        order = _number(_mapping(spec).get("order"))
        if order is not None:
            dividers.append((str(name), order))

    groups: dict[str, tuple[str, str, float, bool]] = {}
    for name, spec in _mapping(settings.get("groups")).items():
        if name is None or str(name) == "":
            continue
        spec = _mapping(spec)
        order = _number(spec.get("order"))
        groups[str(name)] = (
            _scalar(spec.get("icon")) or "",
            _scalar(spec.get("badge")) or "",
            _DEFAULT_ORDER if order is None else order,
            spec.get("open") is True,
        )

    rows: list[tuple[float, str | None, MenuItem]] = []
    for module_id, spec in _mapping(settings.get("modules")).items():
        spec = _mapping(spec)
        if spec.get("hidden") is True:
            continue
        order = _number(spec.get("order"))
        if order is None:
            order = _DEFAULT_ORDER
        group = spec.get("group")
        if isinstance(group, str) and group in groups:
            render_order = groups[group][2] + order / 10000
        else:
            group = None
            render_order = order
        extra = [(str(key), str(value)) for key, value in spec.items() if key not in _ITEM_KEYS]
        href = "?" + urlencode([*extra, ("module", str(module_id)), ("shared_id", shared_id)])
        label = _scalar(spec.get("label"))
        item = MenuItem(
            module_id=str(module_id),
            label="No Label" if label is None else label,
            icon=_scalar(spec.get("icon")) or "",
            badge=_scalar(spec.get("badge")) or "",
            href=href,
        )
        rows.append((render_order, group, item))
    rows.sort(key=lambda row: row[0])

    entries: list[Divider | MenuItem | MenuGroup] = []
    shown_groups: set[str] = set()
    last = -math.inf
    for render_order, group, item in rows:
        entries.extend(Divider(name) for name, order in dividers if last < order <= render_order)
        last = render_order
        if group is None:
            entries.append(item)
        elif group not in shown_groups:
            shown_groups.add(group)
            icon, badge, _, is_open = groups[group]
            members = tuple(member for _, g, member in rows if g == group)
            entries.append(MenuGroup(group, icon, badge, is_open, members))
    return entries
