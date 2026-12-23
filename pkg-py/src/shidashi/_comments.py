"""Shiny-injected UI Commenting & Tagging for Shiny for Python (v2).

Disk-first, self-contained per-comment folders under the app root (matching R's
``R/comments.R``):

    comments/comment-{yymmddTHHMMSS}-{rand4}/
      context.md       YAML frontmatter + author + user comment + tags
                       + developer context + covered Shiny elements
                       + all inputs + media/table links
      content.html     cleaned visible HTML of selected UI range/element
      content.md       visible Markdown conversion of selected UI content
      screenshot.png   JS visual screenshot of selection (incl. threeBrain GPU)
      figures/*.png    visible figure attachments (capture_images=True)
      tables/*.csv     visible table attachments (capture_tables=True)
      meta.json        structured snapshot for lossless UI re-editing & reload

Server RAM holds only lightweight ``CommentSummary`` entries; heavy assets live
solely on disk and are loaded lazily via ``read_comment()`` or streamed on
demand via ``session.dynamic_route()``.

Filtering & lifecycle:
  - State digest (``state_key``): comments are stamped with a deterministic
    digest of a reactive state key (default: digest of ``{}``). Keys are
    sorted before hashing, so their order does not matter. The value that
    generated the digest is saved as ``state_content`` in ``meta.json``
    (``{}`` when there is no state, ``null`` for the wildcard). Passing ``"*"``
    (or ``...`` / ``float("nan")``, or a callable returning one) acts as a
    wildcard filter matching comments with any digest (e.g. for meta-analysis /
    summary modules; mirrors R's ``state_key = NA``). Comments are filtered by
    ``digest`` only so pipeline modules sharing source data share comments
    (include ``module_id`` in ``state_key`` to isolate per module).
    Cross-module comments only allow editing the comment text and tags (never
    re-capturing screenshots or inputs).
  - UI display limit: at most ``App.max_comments`` (default ``40``; ``0`` for
    unlimited) comments are rendered in the UI at once.
  - Automatic archiving: each comment records the per-``App`` launch token.
    Comments matching the current launch token are *Open*; comments from
    previous launches are automatically *Archived*.
"""

from __future__ import annotations

import base64
import binascii
import csv
import getpass
import hashlib
import inspect
import io
import json
import logging
import math
import os
import re
import secrets
import shutil
import string
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast
from weakref import WeakKeyDictionary

import yaml
from htmltools import HTMLDependency, TagList
from shiny import Session, reactive, ui
from shiny.module import ResolvedId
from shiny.session import get_current_session
from shiny.types import SilentException
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse
from starlette.types import ASGIApp

from ._messages import send
from ._modules import module_info, parse_query, read_settings

if TYPE_CHECKING:
    from shiny.reactive._reactives import Effect_

    from ._app import App

_logger = logging.getLogger("shidashi")

_COMMENT_ID_RE = re.compile(r"^comment-[0-9]{6}T[0-9]{6}-[a-z0-9]{4}$")
_ID_ALPHABET = string.ascii_lowercase + string.digits
_ACTION_INPUT = ResolvedId("@shidashi_comment_action@")
_READY_INPUT = ResolvedId("@shidashi_comments_ready@")
_WILDCARD_DIGEST = "*"
_DEFAULT_MAX_COMMENTS = 40
_DEFAULT_COMMENT_PATH = "./comments"

ContextProvider = str | Mapping[str, Any] | Callable[..., Any] | None
StateKeyProvider = Callable[..., Any] | Mapping[str, Any] | object | None
RegisteredSpec = Mapping[str, str] | Iterable[str] | None
CommentCallback = Callable[[dict[str, Any], str, Session | None], object]


def _is_valid_comment_id(comment_id: object) -> bool:
    return isinstance(comment_id, str) and bool(_COMMENT_ID_RE.fullmatch(comment_id))


def _is_wildcard_state_key(value: object) -> bool:
    return (
        value is Ellipsis
        or value == _WILDCARD_DIGEST
        or (isinstance(value, float) and math.isnan(value))
    )


def _is_wildcard_digest(value: object) -> bool:
    return _is_wildcard_state_key(value) or value == "all"


def _default_comment_digest() -> str:
    canonical = json.dumps({}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]


def _compute_comment_digest(
    state_key: StateKeyProvider, session: Session | None = None
) -> tuple[str, Any]:
    """Return ``(digest, content)``.

    ``content`` is the JSON value that generated ``digest``, saved as
    ``state_content`` in ``meta.json``: ``{}`` when there is no state and
    ``None`` (JSON ``null``) for the wildcard. Keys are sorted, so the order
    of the keys changes neither the digest nor the content.
    """
    if state_key is None:
        return _default_comment_digest(), {}
    if _is_wildcard_state_key(state_key):
        return _WILDCARD_DIGEST, None
    if callable(state_key):
        params = inspect.signature(state_key).parameters
        val: object = state_key() if len(params) == 0 else state_key(session)
        if val is None:
            return _default_comment_digest(), {}
        if _is_wildcard_state_key(val):
            return _WILDCARD_DIGEST, None
    else:
        val = state_key
    canonical = json.dumps(
        _sanitize_for_json(val),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    return digest, json.loads(canonical)


def _resolve_max_comments_value(value: object) -> int:
    if value is None or isinstance(value, bool):
        return _DEFAULT_MAX_COMMENTS
    if isinstance(value, float):
        if math.isnan(value):
            return _DEFAULT_MAX_COMMENTS
        if math.isinf(value):
            return 0 if value > 0 else _DEFAULT_MAX_COMMENTS
        if value == 0:
            return 0
        if value < 0:
            return _DEFAULT_MAX_COMMENTS
        return max(1, math.floor(value))
    if isinstance(value, int):
        if value == 0:
            return 0
        if value < 0:
            return _DEFAULT_MAX_COMMENTS
        return value
    try:
        num = float(str(value).strip())
    except ValueError:
        return _DEFAULT_MAX_COMMENTS
    return _resolve_max_comments_value(num)


def _resolve_max_comments(session: Session | None) -> int:
    app = _get_shidashi_app(session) if session is not None else None
    if app is not None:
        return _resolve_max_comments_value(app.max_comments)
    return _DEFAULT_MAX_COMMENTS


def _parse_enable_flag(value: object, *, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if not cleaned:
            return default
        return cleaned not in {"false", "no", "off", "0", "f", "n"}
    return default


def _resolve_author(session: Session | None) -> str:
    app = _get_shidashi_app(session) if session is not None else None
    if app is not None and app.username and app.username.strip():
        return app.username.strip()
    try:
        user = getpass.getuser()
        if user and user.strip():
            return user.strip()
    except OSError:
        pass
    return (os.environ.get("USER") or os.environ.get("USERNAME") or "unknown").strip() or "unknown"


def _new_comment_id(comments_dir: Path, now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    stamp = now.strftime("%y%m%dT%H%M%S")
    for _ in range(32):
        suffix = "".join(secrets.choice(_ID_ALPHABET) for _ in range(4))
        candidate = f"comment-{stamp}-{suffix}"
        if not (comments_dir / candidate).exists():
            return candidate
    raise RuntimeError(f"Unable to allocate a unique comment ID in {comments_dir}")


def _format_iso_time(now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    return now.replace(microsecond=0).isoformat()


def _normalize_tags(tags: Iterable[object] | str | None) -> list[str]:
    if tags is None:
        return []
    raw_items: Iterable[object] = [tags] if isinstance(tags, str) else tags
    out: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        if item is None:
            continue
        cleaned = " ".join(str(item).split())[:64]
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(cleaned)
    return out


def _merge_tags(existing: Iterable[str], incoming: Iterable[object] | str | None) -> list[str]:
    return _normalize_tags([*existing, *_normalize_tags(incoming)])


def _normalize_registered_spec(spec: RegisteredSpec) -> dict[str, str] | None:
    if spec is None:
        return None
    if isinstance(spec, Mapping):
        return {str(k): str(v or "").strip() for k, v in spec.items() if str(k)}
    return {str(item): "" for item in spec if str(item)}


def _sanitize_file_stem(value: object, fallback: str = "item") -> str:
    text = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(value or "")).strip("_")[:48]
    return text or fallback


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{secrets.token_hex(4)}")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{secrets.token_hex(4)}")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _format_table_csv(headers: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    if headers:
        writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def _escape_md_cell(value: object) -> str:
    text = re.sub(r"\r?\n", " ", str("" if value is None else value))
    return text.replace("|", "\\|").strip()


def _format_table_md_preview(
    headers: list[str], rows: list[list[str]], max_rows: int = 20
) -> str:
    if not headers and not rows:
        return ""
    ncol = max(len(headers), max((len(r) for r in rows), default=0))
    if ncol < 1:
        return ""

    def pad(values: list[str]) -> list[str]:
        cells = [_escape_md_cell(v) for v in values]
        if len(cells) < ncol:
            cells.extend([""] * (ncol - len(cells)))
        return cells[:ncol]

    hdr = pad(headers) if headers else [f"Col{i + 1}" for i in range(ncol)]
    lines = [
        "| " + " | ".join(hdr) + " |",
        "| " + " | ".join(["---"] * ncol) + " |",
    ]
    for row in rows[:max_rows]:
        lines.append("| " + " | ".join(pad(row)) + " |")
    if len(rows) > max_rows:
        lines.append(f"\n_Showing first {max_rows} of {len(rows)} captured rows._")
    return "\n".join(lines)


def _sanitize_for_json(value: object) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return f"<bytes:{len(value)}>"
    if isinstance(value, Mapping):
        return {str(k): _sanitize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_sanitize_for_json(v) for v in value]
    tolist = getattr(value, "tolist", None)
    if callable(tolist):
        try:
            return _sanitize_for_json(tolist())
        except (TypeError, ValueError, RuntimeError):
            _logger.debug("Falling back to repr() for %r", type(value))
    return repr(value)


def _drop_none(mapping: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in mapping.items() if v is not None}


def _render_context_md(meta: Mapping[str, Any]) -> str:
    ctx = cast("dict[str, Any]", meta.get("context") or {})
    anchor = cast("dict[str, Any]", meta.get("anchor") or {})
    files = cast("dict[str, Any]", meta.get("files") or {})
    tags = _normalize_tags(meta.get("tags"))
    author = str(meta.get("author") or "unknown")
    module_id = meta.get("module_id") or ctx.get("module_id")
    session_token = meta.get("session_token") or ctx.get("session_token")
    digest = str(meta.get("digest") or _default_comment_digest())

    frontmatter = _drop_none(
        {
            "id": meta.get("id"),
            "author": author,
            "created_at": meta.get("created_at"),
            "updated_at": meta.get("updated_at"),
            "module_id": module_id,
            "module_label": ctx.get("module_label"),
            "session_token": session_token,
            "digest": digest,
            "tags": tags,
            "selection_mode": anchor.get("mode") or "range",
            "css_selector": anchor.get("css_selector") or "",
            "files": _drop_none(files),
        }
    )
    yaml_text = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()
    tags_line = ", ".join(f"`{t}`" for t in tags) if tags else "_none_"

    sections: list[str] = [
        "---",
        yaml_text,
        "---",
        "",
        "# User Comment",
        "",
        str(meta.get("comment") or ""),
        "",
        f"**Author:** {author}  ",
        f"**Tags:** {tags_line}  ",
        f"**Digest:** `{digest}`",
    ]

    dev_ctx = meta.get("developer_context")
    if isinstance(dev_ctx, str) and dev_ctx.strip():
        sections.extend(["", "## Module / Developer Context", "", dev_ctx])

    sections.extend(["", "## Selected UI Content", ""])
    if anchor.get("css_selector"):
        sections.append(f"- **Selector:** `{anchor['css_selector']}`")
    if ctx.get("card_title"):
        sections.append(f"- **Card:** {ctx['card_title']}")
    if ctx.get("active_tab"):
        sections.append(f"- **Active Tab:** {ctx['active_tab']}")
    content_links: list[str] = []
    if files.get("content_md"):
        content_links.append(f"[{files['content_md']}]({files['content_md']})")
    if files.get("content_html"):
        content_links.append(f"[{files['content_html']}]({files['content_html']})")
    if content_links:
        sections.append(f"- **Content files:** {' | '.join(content_links)}")

    preview = str(meta.get("selection_preview") or "").strip()
    if preview:
        quoted = "\n".join(f"> {line}" for line in preview.splitlines())
        sections.extend(["", quoted])

    if files.get("screenshot"):
        sections.extend(["", f"![Selection screenshot]({files['screenshot']})"])

    fig_files = files.get("figures") or []
    if fig_files:
        sections.extend(["", "### Attached Figures (Visible)", ""])
        for rel in fig_files:
            sections.append(f"- ![{Path(str(rel)).name}]({rel})")

    tbl_previews = meta.get("table_previews") or []
    if tbl_previews:
        sections.extend(["", "### Attached Tables (Visible)", ""])
        for tp in tbl_previews:
            rel = str(tp.get("file") or "")
            nrows = tp.get("total_rows", "?")
            ncols = tp.get("total_cols", "?")
            sections.append(f"- [{Path(rel).name}]({rel}) ({nrows} rows \u00d7 {ncols} cols)")
            md_prev = str(tp.get("markdown_preview") or "")
            if md_prev:
                sections.extend(["", md_prev, ""])

    shiny_els = cast("dict[str, Any]", meta.get("shiny_elements") or {})
    cov_inputs = shiny_els.get("inputs") or []
    cov_outputs = shiny_els.get("outputs") or []
    sections.extend(["", "## Covered Shiny Elements"])

    if cov_inputs:
        sections.extend(
            [
                "",
                "### Inputs",
                "",
                "| Input ID | DOM ID | Label | Binding | Value | Description |",
                "|---|---|---|---|---|---|",
            ]
        )
        for inp in cov_inputs:
            val_json = json.dumps(_sanitize_for_json(inp.get("value")), ensure_ascii=False)
            if len(val_json) > 120:
                val_json = val_json[:117] + "..."
            sections.append(
                "| `{}` | `{}` | {} | `{}` | `{}` | {} |".format(
                    _escape_md_cell(inp.get("input_id", "")),
                    _escape_md_cell(inp.get("dom_id", "")),
                    _escape_md_cell(inp.get("label", "")),
                    _escape_md_cell(inp.get("binding", "")),
                    _escape_md_cell(val_json),
                    _escape_md_cell(inp.get("description", "")),
                )
            )

    if cov_outputs:
        sections.extend(
            [
                "",
                "### Outputs",
                "",
                "| Output ID | DOM ID | Label | Binding | Relation | Status | Description |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for out in cov_outputs:
            status_str = (
                "error"
                if out.get("has_error")
                else "recalculating"
                if out.get("recalculating")
                else "ready"
            )
            sections.append(
                "| `{}` | `{}` | {} | `{}` | {} | {} | {} |".format(
                    _escape_md_cell(out.get("output_id", "")),
                    _escape_md_cell(out.get("dom_id", "")),
                    _escape_md_cell(out.get("label", "")),
                    _escape_md_cell(out.get("binding", "")),
                    _escape_md_cell(out.get("relation", "")),
                    status_str,
                    _escape_md_cell(out.get("description", "")),
                )
            )

    if not cov_inputs and not cov_outputs:
        sections.extend(
            ["", "_No registered Shiny inputs or outputs were covered by this selection._"]
        )

    sections.extend(["", "## All Shiny Inputs", ""])
    inputs_json = json.dumps(
        _sanitize_for_json(meta.get("inputs") or {}), indent=2, ensure_ascii=False
    )
    sections.extend(["```json", inputs_json, "```"])

    extra_root = meta.get("extra_root_inputs") or {}
    if extra_root:
        extra_json = json.dumps(_sanitize_for_json(extra_root), indent=2, ensure_ascii=False)
        sections.extend(["", "### Additional Page-Level Inputs", "", "```json", extra_json, "```"])

    return "\n".join(sections) + "\n"


# ---- Data structures ----


@dataclass(frozen=True)
class CommentSummary:
    """Lightweight in-memory summary of a comment stored on disk.

    Heavy assets (``content.html``, ``content.md``, ``screenshot.png``,
    ``figures/``, ``tables/``, and full ``inputs``) stay on disk and are
    loaded lazily via ``read_comment()`` or streamed on demand.
    """

    id: str
    path: Path
    author: str
    created_at: str
    updated_at: str
    module_id: str | None
    module_label: str | None
    session_token: str | None
    digest: str
    comment: str
    tags: tuple[str, ...]
    selection_preview: str
    anchor: dict[str, Any]
    covered_input_ids: tuple[str, ...]
    covered_output_ids: tuple[str, ...]
    covered_input_labels: tuple[str, ...]
    covered_output_labels: tuple[str, ...]
    has_screenshot: bool
    figure_count: int
    table_count: int
    archived: bool = False

    def to_wire(self, *, current_app_token: str | None = None) -> dict[str, Any]:
        is_archived = (
            self.archived
            if current_app_token is None
            else (self.session_token != current_app_token)
        )
        return {
            "id": self.id,
            "author": self.author,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "archived": bool(is_archived),
            "module_id": self.module_id,
            "module_label": self.module_label or self.module_id,
            "session_token": self.session_token,
            "digest": self.digest,
            "comment": self.comment,
            "tags": list(self.tags),
            "selection_preview": self.selection_preview,
            "anchor": self.anchor,
            "covered_input_labels": list(self.covered_input_labels),
            "covered_output_labels": list(self.covered_output_labels),
            "has_screenshot": self.has_screenshot,
            "figure_count": self.figure_count,
            "table_count": self.table_count,
        }


@dataclass
class CommentRecord:
    """Full on-disk comment loaded lazily by ``read_comment()``."""

    id: str
    path: Path
    author: str
    created_at: str
    updated_at: str
    module_id: str | None
    module_label: str | None
    session_token: str | None
    digest: str
    comment: str
    tags: list[str]
    developer_context: str | None
    selection_preview: str
    context: dict[str, Any]
    anchor: dict[str, Any]
    shiny_elements: dict[str, list[dict[str, Any]]]
    inputs: dict[str, Any]
    extra_root_inputs: dict[str, Any]
    files: dict[str, Any]
    context_md: str | None = None
    content_html: str | None = None
    content_md: str | None = None
    screenshot_path: Path | None = None
    figure_paths: list[Path] = field(default_factory=list)
    table_paths: list[Path] = field(default_factory=list)


def _extract_io_label(item: Mapping[str, Any], id_field: str) -> str:
    lbl = str(item.get("label") or "").strip()
    if lbl:
        return lbl
    desc = str(item.get("description") or "").strip()
    if desc:
        return desc
    return str(item.get(id_field) or item.get("dom_id") or "")


def _summary_from_meta(meta: Mapping[str, Any], comment_dir: Path) -> CommentSummary:
    shiny_els = cast("dict[str, Any]", meta.get("shiny_elements") or {})
    cov_in: list[str] = []
    cov_in_labels: list[str] = []
    for item in shiny_els.get("inputs") or []:
        if not isinstance(item, Mapping):
            continue
        cid = str(item.get("input_id") or item.get("dom_id") or "")
        if cid and cid not in cov_in:
            cov_in.append(cid)
            cov_in_labels.append(_extract_io_label(item, "input_id"))

    cov_out: list[str] = []
    cov_out_labels: list[str] = []
    for item in shiny_els.get("outputs") or []:
        if not isinstance(item, Mapping):
            continue
        cid = str(item.get("output_id") or item.get("dom_id") or "")
        if cid and cid not in cov_out:
            cov_out.append(cid)
            cov_out_labels.append(_extract_io_label(item, "output_id"))

    ctx = cast("dict[str, Any]", meta.get("context") or {})
    files = cast("dict[str, Any]", meta.get("files") or {})
    mod_id = cast("str | None", meta.get("module_id") or ctx.get("module_id"))
    mod_label = cast("str | None", ctx.get("module_label") or mod_id)
    sess_tok = cast("str | None", meta.get("session_token") or ctx.get("session_token"))
    dig = str(meta.get("digest") or "").strip() or _default_comment_digest()
    author = str(meta.get("author") or "").strip() or "unknown"

    return CommentSummary(
        id=str(meta.get("id") or comment_dir.name),
        path=comment_dir,
        author=author,
        created_at=str(meta.get("created_at") or ""),
        updated_at=str(meta.get("updated_at") or meta.get("created_at") or ""),
        module_id=mod_id,
        module_label=mod_label,
        session_token=sess_tok,
        digest=dig,
        comment=str(meta.get("comment") or ""),
        tags=tuple(_normalize_tags(meta.get("tags"))),
        selection_preview=str(meta.get("selection_preview") or ""),
        anchor=dict(cast("dict[str, Any]", meta.get("anchor") or {})),
        covered_input_ids=tuple(cov_in),
        covered_output_ids=tuple(cov_out),
        covered_input_labels=tuple(cov_in_labels),
        covered_output_labels=tuple(cov_out_labels),
        has_screenshot=bool(files.get("screenshot")),
        figure_count=len(files.get("figures") or []),
        table_count=len(files.get("tables") or []),
    )


# ---- Session inspection helpers (100% public py-shiny APIs) ----


_STANDALONE_APP_TOKENS: WeakKeyDictionary[Session, str] = WeakKeyDictionary()


def _get_shidashi_app(session: Session) -> App | None:
    app = getattr(session.app, "shidashi", None)
    return cast("App | None", app)


def _resolve_app_token(session: Session) -> str:
    app = _get_shidashi_app(session)
    if app is not None:
        return app._app_session_token
    root = session.root_scope()
    tok = _STANDALONE_APP_TOKENS.get(root)
    if tok is None:
        tok = root.id or secrets.token_hex(8)
        _STANDALONE_APP_TOKENS[root] = tok
    return tok


def _session_module_id(session: Session) -> str | None:
    ns = str(session.ns)
    if ns:
        return ns
    root = session.root_scope()
    try:
        with reactive.isolate():
            search = str(root.clientdata.url_search())
    except (RuntimeError, ValueError, SilentException):
        return None
    module_id, _ = parse_query(search)
    return module_id


def _resolve_comments_dir(
    storage_path: str | os.PathLike[str] | None, session: Session
) -> Path:
    app = _get_shidashi_app(session)
    base_dir = app.root if app is not None else Path.cwd()

    raw: str | None = None
    if storage_path is not None:
        cand = str(storage_path).strip()
        if cand:
            raw = cand
    if raw is None and app is not None and app.comment_path is not None:
        cand = str(app.comment_path).strip()
        if cand:
            raw = cand
    if raw is None:
        raw = _DEFAULT_COMMENT_PATH

    p = Path(raw).expanduser()
    if p.is_absolute():
        return p.resolve()
    return (base_dir / p).resolve()


def _snapshot_session_inputs(
    session: Session,
    exclude_inputs: Iterable[str],
    password_dom_ids: Iterable[str],
) -> tuple[dict[str, Any], dict[str, Any], str, set[str]]:
    ns_str = str(session.ns)
    ns_prefix = f"{ns_str}-" if ns_str else ""

    exclude_set: set[str] = set()
    for item in (*exclude_inputs, *password_dom_ids):
        key = str(item).strip()
        if not key:
            continue
        exclude_set.add(key)
        if ns_prefix and key.startswith(ns_prefix):
            exclude_set.add(key[len(ns_prefix) :])

    def is_excluded(raw_key: str, short_key: str) -> bool:
        return (
            raw_key.startswith(("@", ".clientdata_"))
            or short_key.startswith(("@", ".clientdata_"))
            or raw_key in exclude_set
            or short_key in exclude_set
        )

    root = session.root_scope()
    mod_inputs: dict[str, Any] = {}
    extra_root: dict[str, Any] = {}

    with reactive.isolate():
        for raw_key in dir(root.input):
            if raw_key.startswith(("@", ".clientdata_")):
                continue
            val_box = root.input[ResolvedId(raw_key)]
            if not val_box.is_set():
                continue
            try:
                val = val_box()
            except SilentException:
                continue

            if ns_prefix:
                if raw_key.startswith(ns_prefix):
                    short_key = raw_key[len(ns_prefix) :]
                    if not is_excluded(raw_key, short_key):
                        mod_inputs[short_key] = _sanitize_for_json(val)
                elif not is_excluded(raw_key, raw_key):
                    extra_root[raw_key] = _sanitize_for_json(val)
            elif not is_excluded(raw_key, raw_key):
                mod_inputs[raw_key] = _sanitize_for_json(val)

    return mod_inputs, extra_root, ns_prefix, exclude_set


def _evaluate_developer_context(context: ContextProvider, session: Session) -> str | None:
    if context is None:
        return None
    value: Any
    if callable(context):
        try:
            with reactive.isolate():
                params = inspect.signature(context).parameters
                value = context() if len(params) == 0 else context(session)
        except Exception as err:  # noqa: BLE001 (user-provided callback)
            return f"_Developer context callback failed: {err}_"
    else:
        value = context

    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    if isinstance(value, Mapping):
        lines: list[str] = []
        for k, v in value.items():
            if isinstance(v, (str, int, float, bool)):
                v_str = str(v)
            else:
                v_str = json.dumps(_sanitize_for_json(v), ensure_ascii=False)
            lines.append(f"- **{k}:** {v_str}")
        return "\n".join(lines) or None
    return str(value)


def _enrich_covered_elements(
    raw_shiny_elements: Mapping[str, Any],
    mod_inputs: Mapping[str, Any],
    extra_root: Mapping[str, Any],
    ns_prefix: str,
    exclude_set: set[str],
    registered_inputs: dict[str, str] | None = None,
    registered_outputs: dict[str, str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    def strip_ns(dom_id: str) -> str:
        if ns_prefix and dom_id.startswith(ns_prefix):
            return dom_id[len(ns_prefix) :]
        return dom_id

    has_registry = registered_inputs is not None or registered_outputs is not None

    inputs_out: list[dict[str, Any]] = []
    for item in raw_shiny_elements.get("inputs") or []:
        if not isinstance(item, Mapping):
            continue
        dom_id = str(item.get("dom_id") or "")
        input_id = strip_ns(dom_id)
        reg_desc = ""
        if has_registry:
            if registered_inputs is None or input_id not in registered_inputs:
                continue
            reg_desc = registered_inputs[input_id]

        is_pwd = bool(item.get("is_password")) or dom_id in exclude_set or input_id in exclude_set
        if is_pwd:
            val: Any = "[redacted]"
        elif input_id in mod_inputs:
            val = mod_inputs[input_id]
        elif dom_id in extra_root:
            val = extra_root[dom_id]
        else:
            val = None

        dom_lbl = str(item.get("label") or "").strip()
        lbl = dom_lbl or reg_desc or input_id
        inputs_out.append(
            _drop_none(
                {
                    "dom_id": dom_id,
                    "input_id": input_id,
                    "relation": str(item.get("relation") or "intersects"),
                    "binding": str(item.get("binding") or ""),
                    "tag_name": str(item.get("tag_name") or ""),
                    "label": lbl,
                    "css_selector": str(item.get("css_selector") or ""),
                    "value": val,
                    "description": reg_desc or None,
                }
            )
        )

    outputs_out: list[dict[str, Any]] = []
    for item in raw_shiny_elements.get("outputs") or []:
        if not isinstance(item, Mapping):
            continue
        dom_id = str(item.get("dom_id") or "")
        output_id = strip_ns(dom_id)
        reg_desc = ""
        if has_registry:
            if registered_outputs is None or output_id not in registered_outputs:
                continue
            reg_desc = registered_outputs[output_id]

        dom_lbl = str(item.get("label") or "").strip()
        lbl = reg_desc or dom_lbl or output_id
        outputs_out.append(
            _drop_none(
                {
                    "dom_id": dom_id,
                    "output_id": output_id,
                    "relation": str(item.get("relation") or "intersects"),
                    "binding": str(item.get("binding") or ""),
                    "tag_name": str(item.get("tag_name") or ""),
                    "label": lbl,
                    "css_selector": str(item.get("css_selector") or ""),
                    "text_preview": str(item.get("text_preview") or ""),
                    "recalculating": bool(item.get("recalculating")),
                    "has_error": bool(item.get("has_error")),
                    "description": reg_desc or None,
                }
            )
        )

    return {"inputs": inputs_out, "outputs": outputs_out}


def _write_capture_assets(
    comment_dir: Path,
    comment_id: str,
    payload: Mapping[str, Any],
    *,
    clean_existing: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]], str, dict[str, Any]]:
    if clean_existing:
        for fname in ("content.html", "content.md", "screenshot.png"):
            fp = comment_dir / fname
            if fp.is_file():
                fp.unlink()
        for dname in ("figures", "tables"):
            dp = comment_dir / dname
            if dp.is_dir():
                shutil.rmtree(dp)

    sel = cast("Mapping[str, Any]", payload.get("selection") or {})
    sel_text = str(sel.get("text") or "")
    sel_html = str(sel.get("html") or "")
    sel_md = str(sel.get("markdown") or "")

    files_manifest: dict[str, Any] = {"meta": "meta.json"}
    if sel_html:
        _write_text_atomic(comment_dir / "content.html", sel_html)
        files_manifest["content_html"] = "content.html"
    if sel_md:
        _write_text_atomic(comment_dir / "content.md", sel_md)
        files_manifest["content_md"] = "content.md"

    shot = payload.get("screenshot")
    if isinstance(shot, Mapping) and isinstance(shot.get("data_base64"), str) and shot["data_base64"]:
        try:
            raw_shot = base64.b64decode(shot["data_base64"])
            if raw_shot:
                _write_bytes_atomic(comment_dir / "screenshot.png", raw_shot)
                files_manifest["screenshot"] = "screenshot.png"
        except (ValueError, binascii.Error, OSError):
            _logger.warning("Invalid base64 screenshot payload for %s", comment_id)

    fig_files: list[str] = []
    for idx, fig in enumerate(payload.get("figures") or [], start=1):
        if not isinstance(fig, Mapping):
            continue
        b64 = fig.get("data_base64")
        if not isinstance(b64, str) or not b64:
            continue
        try:
            raw_bytes = base64.b64decode(b64)
        except (ValueError, binascii.Error):
            _logger.warning("Invalid base64 figure payload #%d for %s", idx, comment_id)
            continue
        if not raw_bytes:
            continue
        stem = _sanitize_file_stem(fig.get("name"), fallback=f"fig_{idx:02d}")
        rel = f"figures/figure-{len(fig_files) + 1:02d}-{stem}.png"
        _write_bytes_atomic(comment_dir / rel, raw_bytes)
        fig_files.append(rel)
    if fig_files:
        files_manifest["figures"] = fig_files

    tbl_files: list[str] = []
    tbl_previews: list[dict[str, Any]] = []
    for idx, tbl in enumerate(payload.get("tables") or [], start=1):
        if not isinstance(tbl, Mapping):
            continue
        headers = [str(h) for h in (tbl.get("headers") or [])]
        rows = [
            [str(c) for c in r]
            for r in (tbl.get("rows") or [])
            if isinstance(r, (list, tuple))
        ]
        if not headers and not rows:
            continue
        stem = _sanitize_file_stem(tbl.get("name"), fallback=f"tbl_{idx:02d}")
        rel = f"tables/table-{len(tbl_files) + 1:02d}-{stem}.csv"
        _write_text_atomic(comment_dir / rel, _format_table_csv(headers, rows))
        tbl_files.append(rel)
        tbl_previews.append(
            {
                "file": rel,
                "source_selector": str(tbl.get("source_selector") or ""),
                "total_rows": int(tbl.get("total_rows") or len(rows)),
                "total_cols": int(tbl.get("total_cols") or len(headers)),
                "markdown_preview": _format_table_md_preview(headers, rows, max_rows=20),
            }
        )
    if tbl_files:
        files_manifest["tables"] = tbl_files

    preview = " ".join(sel_text.split())
    if len(preview) > 200:
        preview = preview[:197] + "..."

    anchor = _drop_none(
        {
            "mode": str(sel.get("mode") or "range"),
            "css_selector": str(sel.get("css_selector") or ""),
            "opening_tag": str(sel.get("opening_tag") or ""),
            "text_quote": sel.get("text_quote"),
        }
    )

    return files_manifest, tbl_previews, preview, anchor


def _make_screenshot_handler(store: CommentStore) -> Callable[[Request], ASGIApp]:
    def _handler(request: Request) -> ASGIApp:
        cid = request.query_params.get("id", "")
        if not _is_valid_comment_id(cid):
            return PlainTextResponse("Invalid comment ID", status_code=400)
        fp = store.path / cid / "screenshot.png"
        if not fp.is_file():
            return PlainTextResponse("Screenshot not found", status_code=404)
        return FileResponse(
            fp,
            media_type="image/png",
            headers={"Cache-Control": "no-cache"},
        )

    return _handler


def _register_screenshot_route(session: Session, store: CommentStore) -> str | None:
    try:
        return session.dynamic_route("shidashi_comment_img", _make_screenshot_handler(store))
    except (AttributeError, RuntimeError):
        return None


# ---- Disk-backed CommentStore ----


@dataclass
class _CommentOptions:
    context: ContextProvider = None
    exclude_inputs: tuple[str, ...] = ()
    on_comment: CommentCallback | None = None
    registered_inputs: dict[str, str] | None = None
    registered_outputs: dict[str, str] | None = None


class CommentStore:
    """Disk-backed reactive store of self-contained UI comment folders.

    Parameters
    ----------
    path
        Directory holding ``comment-{yymmddTHHMMSS}-{rand4}/`` folders and
        ``tags.json``.
    tags
        Preset tags merged with tags found on disk.
    """

    def __init__(self, path: str | os.PathLike[str], tags: Iterable[str] = ()) -> None:
        self.path = Path(path).resolve()
        self._summaries: dict[str, CommentSummary] = {}
        self._tags: list[str] = _normalize_tags(tags)
        self._version: reactive.Value[int] = reactive.Value(0)
        # root session id -> _SessionCommentState
        self._sessions: dict[str, _SessionCommentState] = {}
        self.reload()

    @property
    def tags(self) -> list[str]:
        return list(self._tags)

    def _save_tags_disk(self) -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        _write_text_atomic(
            self.path / "tags.json",
            json.dumps({"tags": self._tags}, indent=2, ensure_ascii=False) + "\n",
        )

    def _load_one_summary(self, comment_dir: Path) -> CommentSummary | None:
        meta_path = comment_dir / "meta.json"
        meta: dict[str, Any] | None = None
        if meta_path.is_file():
            try:
                loaded = json.loads(meta_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    meta = loaded
            except (OSError, json.JSONDecodeError, ValueError):
                meta = None

        if meta is None:
            ctx_path = comment_dir / "context.md"
            if ctx_path.is_file():
                try:
                    lines = ctx_path.read_text(encoding="utf-8").splitlines()[:80]
                    delims = [i for i, line in enumerate(lines) if line.strip() == "---"]
                    if len(delims) >= 2:
                        fm = yaml.safe_load("\n".join(lines[delims[0] + 1 : delims[1]]))
                        if isinstance(fm, dict):
                            meta = {
                                "id": fm.get("id") or comment_dir.name,
                                "author": fm.get("author") or "unknown",
                                "created_at": fm.get("created_at") or "",
                                "updated_at": fm.get("updated_at") or fm.get("created_at") or "",
                                "module_id": fm.get("module_id"),
                                "session_token": fm.get("session_token"),
                                "digest": fm.get("digest") or _default_comment_digest(),
                                "comment": "",
                                "tags": fm.get("tags") or [],
                                "context": {"module_id": fm.get("module_id")},
                                "anchor": {
                                    "mode": fm.get("selection_mode") or "range",
                                    "css_selector": fm.get("css_selector") or "",
                                },
                                "files": fm.get("files") or {},
                            }
                except (OSError, yaml.YAMLError, ValueError):
                    meta = None

        if meta is None:
            return None
        cid = str(meta.get("id") or comment_dir.name)
        if not _is_valid_comment_id(cid):
            return None
        meta["id"] = cid
        return _summary_from_meta(meta, comment_dir)

    def reload(self) -> None:
        """Scan ``self.path`` for saved comment folders and tags (lightweight)."""
        self._summaries.clear()
        loaded_tags = list(self._tags)
        if self.path.is_dir():
            tags_path = self.path / "tags.json"
            if tags_path.is_file():
                try:
                    data = json.loads(tags_path.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and isinstance(data.get("tags"), list):
                        loaded_tags = _merge_tags(loaded_tags, data["tags"])
                except (OSError, json.JSONDecodeError, ValueError):
                    _logger.debug("Skipping unreadable tags file %s", tags_path)
            for entry in sorted(self.path.iterdir(), key=lambda p: p.name, reverse=True):
                if not entry.is_dir() or not _is_valid_comment_id(entry.name):
                    continue
                summary = self._load_one_summary(entry)
                if summary is not None:
                    self._summaries[summary.id] = summary
                    loaded_tags = _merge_tags(loaded_tags, summary.tags)
        self._tags = loaded_tags

    def list_summaries(
        self,
        *,
        module_id: str | None = None,
        tags: Iterable[str] | None = None,
        digest: str | None = None,
        archived: bool | None = None,
        current_app_token: str | None = None,
    ) -> list[CommentSummary]:
        items = sorted(
            self._summaries.values(),
            key=lambda s: (s.created_at, s.id),
            reverse=True,
        )
        if module_id and module_id != "all":
            items = [s for s in items if s.module_id == module_id]
        if digest is not None and not _is_wildcard_digest(digest) and digest:
            items = [s for s in items if s.digest == digest]
        if current_app_token is not None:
            items = [
                replace(s, archived=(s.session_token != current_app_token))
                for s in items
            ]
        if archived is not None:
            items = [s for s in items if s.archived is archived]
        if tags is not None:
            want = {t.lower() for t in _normalize_tags(tags)}
            if want:
                items = [s for s in items if any(t.lower() in want for t in s.tags)]
        return items

    def _bump(self) -> None:
        with reactive.isolate():
            current = self._version()
        self._version.set(current + 1)

    def broadcast_sync(self) -> None:
        dead: list[str] = []
        for token, state in list(self._sessions.items()):
            if not state.enabled:
                continue
            try:
                state.push_sync()
            except (RuntimeError, OSError):
                dead.append(token)
        for token in dead:
            self._sessions.pop(token, None)

    def add_tags(self, new_tags: Iterable[str] | str) -> list[str]:
        merged = _merge_tags(self._tags, new_tags)
        if merged != self._tags:
            self._tags = merged
            if self.path.is_dir():
                self._save_tags_disk()
            self._bump()
            self.broadcast_sync()
        return list(self._tags)

    def add(
        self,
        payload: Mapping[str, Any],
        session: Session,
        opts: _CommentOptions,
        *,
        digest: str | None = None,
        app_token: str | None = None,
        author: str | None = None,
        state_content: Any = None,
    ) -> CommentSummary:
        now = datetime.now().astimezone()
        now_iso = _format_iso_time(now)
        self.path.mkdir(parents=True, exist_ok=True)
        comment_id = _new_comment_id(self.path, now=now)
        comment_dir = self.path / comment_id
        comment_dir.mkdir(parents=True, exist_ok=True)

        comment_text = str(payload.get("comment") or "").strip()
        tags = _normalize_tags(payload.get("tags"))

        module_id = _session_module_id(session)
        app = _get_shidashi_app(session)
        mod_label: str | None = None
        if app is not None and module_id:
            info = module_info(read_settings(app.root), module_id)
            if info is not None:
                mod_label = info.get("label") or None

        resolved_digest = (
            _WILDCARD_DIGEST
            if _is_wildcard_digest(digest)
            else ((digest or "").strip() or _default_comment_digest())
        )
        # The content that generated the digest: null for the wildcard, {}
        # when there is no state
        resolved_content: Any
        if resolved_digest == _WILDCARD_DIGEST:
            resolved_content = None
        elif state_content is None:
            resolved_content = {}
        else:
            resolved_content = state_content
        resolved_token = app_token or _resolve_app_token(session)
        resolved_author = (author or "").strip() or _resolve_author(session)

        pwd_ids = [str(x) for x in (payload.get("password_input_ids") or []) if x]
        mod_inputs, extra_root, ns_prefix, exclude_set = _snapshot_session_inputs(
            session=session,
            exclude_inputs=opts.exclude_inputs,
            password_dom_ids=pwd_ids,
        )
        covered = _enrich_covered_elements(
            raw_shiny_elements=cast("Mapping[str, Any]", payload.get("shiny_elements") or {}),
            mod_inputs=mod_inputs,
            extra_root=extra_root,
            ns_prefix=ns_prefix,
            exclude_set=exclude_set,
            registered_inputs=opts.registered_inputs,
            registered_outputs=opts.registered_outputs,
        )
        dev_ctx = _evaluate_developer_context(opts.context, session)
        files_manifest, tbl_previews, preview, anchor = _write_capture_assets(
            comment_dir, comment_id, payload, clean_existing=False
        )

        ui_ctx = cast("Mapping[str, Any]", payload.get("ui_context") or {})
        root = session.root_scope()
        shared_id: str | None = None
        if app is not None and root.id in app._sessions:
            shared_id = app._sessions[root.id].shared_id

        meta: dict[str, Any] = {
            "id": comment_id,
            "author": resolved_author,
            "created_at": now_iso,
            "updated_at": now_iso,
            "module_id": module_id,
            "session_token": resolved_token,
            "digest": resolved_digest,
            "state_content": resolved_content,
            "comment": comment_text,
            "tags": tags,
            "developer_context": dev_ctx,
            "selection_preview": preview,
            "context": _drop_none(
                {
                    "module_id": module_id,
                    "module_label": mod_label,
                    "session_token": resolved_token,
                    "shiny_session_token": root.id,
                    "shared_id": shared_id,
                    "url_search": str(ui_ctx.get("url_search") or ""),
                    "theme": str(ui_ctx.get("theme") or ""),
                    "card_title": ui_ctx.get("card_title"),
                    "active_tab": ui_ctx.get("active_tab"),
                }
            ),
            "anchor": anchor,
            "shiny_elements": covered,
            "inputs": mod_inputs,
            "extra_root_inputs": extra_root,
            "table_previews": tbl_previews,
            "files": files_manifest,
        }

        _write_text_atomic(
            comment_dir / "meta.json",
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        )
        _write_text_atomic(comment_dir / "context.md", _render_context_md(meta))

        self._tags = _merge_tags(self._tags, tags)
        self._save_tags_disk()

        summary = _summary_from_meta(meta, comment_dir)
        self._summaries[comment_id] = summary
        self._bump()
        self.broadcast_sync()

        if opts.on_comment is not None:
            try:
                opts.on_comment(meta, "add", session)
            except Exception:
                _logger.exception("on_comment callback failed for %s", comment_id)
        return summary

    def update(
        self,
        comment_id: str,
        *,
        comment: str | None = None,
        tags: Iterable[object] | str | None = None,
        refresh_snapshot: bool = False,
        payload: Mapping[str, Any] | None = None,
        session: Session | None = None,
        app_token: str | None = None,
        opts: _CommentOptions | None = None,
    ) -> CommentSummary:
        if not _is_valid_comment_id(comment_id):
            raise ValueError(f"Invalid comment ID: {comment_id!r}")
        comment_dir = self.path / comment_id
        meta_path = comment_dir / "meta.json"
        if not meta_path.is_file():
            raise FileNotFoundError(f"Comment not found on disk: {comment_id}")

        meta = cast("dict[str, Any]", json.loads(meta_path.read_text(encoding="utf-8")))
        if comment is not None:
            meta["comment"] = str(comment).strip()

        if tags is not None:
            norm_tags = _normalize_tags(tags)
            meta["tags"] = norm_tags
            self._tags = _merge_tags(self._tags, norm_tags)
            self._save_tags_disk()

        saved_mod = meta.get("module_id") or cast(
            "dict[str, Any]", meta.get("context") or {}
        ).get("module_id")
        active_mod = _session_module_id(session) if session is not None else None
        is_same_module = (
            session is None
            or saved_mod is None
            or active_mod is None
            or saved_mod == active_mod
        )

        saved_token = meta.get("session_token") or cast(
            "dict[str, Any]", meta.get("context") or {}
        ).get("session_token")
        resolved_token = app_token or (
            _resolve_app_token(session) if session is not None else None
        )
        is_open = resolved_token is not None and saved_token == resolved_token

        if (
            refresh_snapshot
            and is_open
            and is_same_module
            and payload is not None
            and session is not None
        ):
            cur_opts = opts or _CommentOptions()
            pwd_ids = [str(x) for x in (payload.get("password_input_ids") or []) if x]
            mod_inputs, extra_root, ns_prefix, exclude_set = _snapshot_session_inputs(
                session=session,
                exclude_inputs=cur_opts.exclude_inputs,
                password_dom_ids=pwd_ids,
            )
            covered = _enrich_covered_elements(
                raw_shiny_elements=cast("Mapping[str, Any]", payload.get("shiny_elements") or {}),
                mod_inputs=mod_inputs,
                extra_root=extra_root,
                ns_prefix=ns_prefix,
                exclude_set=exclude_set,
                registered_inputs=cur_opts.registered_inputs,
                registered_outputs=cur_opts.registered_outputs,
            )
            dev_ctx = _evaluate_developer_context(cur_opts.context, session)
            files_manifest, tbl_previews, preview, anchor = _write_capture_assets(
                comment_dir, comment_id, payload, clean_existing=True
            )
            meta["developer_context"] = dev_ctx
            meta["selection_preview"] = preview
            existing_anchor = cast("dict[str, Any]", meta.get("anchor") or {})
            if not existing_anchor.get("css_selector") and anchor.get("css_selector"):
                meta["anchor"] = anchor
            meta["shiny_elements"] = covered
            meta["inputs"] = mod_inputs
            meta["extra_root_inputs"] = extra_root
            meta["table_previews"] = tbl_previews
            meta["files"] = files_manifest

        meta["updated_at"] = _format_iso_time()

        _write_text_atomic(meta_path, json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
        _write_text_atomic(comment_dir / "context.md", _render_context_md(meta))

        summary = _summary_from_meta(meta, comment_dir)
        self._summaries[comment_id] = summary
        self._bump()
        self.broadcast_sync()

        if opts is not None and opts.on_comment is not None:
            try:
                opts.on_comment(meta, "update", session)
            except Exception:
                _logger.exception("on_comment callback failed for %s", comment_id)
        return summary

    def delete(
        self,
        comment_id: str,
        *,
        session: Session | None = None,
        opts: _CommentOptions | None = None,
    ) -> bool:
        if not _is_valid_comment_id(comment_id):
            raise ValueError(f"Invalid comment ID: {comment_id!r}")
        comment_dir = self.path / comment_id
        if comment_dir.is_dir():
            shutil.rmtree(comment_dir)
        self._summaries.pop(comment_id, None)
        self._bump()
        self.broadcast_sync()

        if opts is not None and opts.on_comment is not None:
            try:
                opts.on_comment({"id": comment_id, "path": str(comment_dir)}, "delete", session)
            except Exception:
                _logger.exception("on_comment callback failed for %s", comment_id)
        return True

    def read(self, comment_id: str) -> CommentRecord | None:
        """Lazily load a full ``CommentRecord`` and its text files from disk."""
        if not _is_valid_comment_id(comment_id):
            raise ValueError(f"Invalid comment ID: {comment_id!r}")
        comment_dir = self.path / comment_id
        meta_path = comment_dir / "meta.json"
        if not meta_path.is_file():
            return None
        meta = cast("dict[str, Any]", json.loads(meta_path.read_text(encoding="utf-8")))
        files = cast("dict[str, Any]", meta.get("files") or {})
        ctx = cast("dict[str, Any]", meta.get("context") or {})

        def read_if(rel: object) -> str | None:
            if not isinstance(rel, str) or not rel:
                return None
            fp = comment_dir / rel
            return fp.read_text(encoding="utf-8") if fp.is_file() else None

        screenshot_rel = files.get("screenshot")
        screenshot_path = (
            comment_dir / screenshot_rel
            if isinstance(screenshot_rel, str) and screenshot_rel
            else None
        )
        fig_paths = [comment_dir / str(f) for f in (files.get("figures") or [])]
        tbl_paths = [comment_dir / str(t) for t in (files.get("tables") or [])]

        mod_id = cast("str | None", meta.get("module_id") or ctx.get("module_id"))
        mod_label = cast("str | None", ctx.get("module_label") or mod_id)

        return CommentRecord(
            id=str(meta.get("id") or comment_id),
            path=comment_dir,
            author=str(meta.get("author") or "unknown"),
            created_at=str(meta.get("created_at") or ""),
            updated_at=str(meta.get("updated_at") or ""),
            module_id=mod_id,
            module_label=mod_label,
            session_token=cast("str | None", meta.get("session_token") or ctx.get("session_token")),
            digest=str(meta.get("digest") or _default_comment_digest()),
            comment=str(meta.get("comment") or ""),
            tags=_normalize_tags(meta.get("tags")),
            developer_context=cast("str | None", meta.get("developer_context")),
            selection_preview=str(meta.get("selection_preview") or ""),
            context=dict(ctx),
            anchor=dict(cast("dict[str, Any]", meta.get("anchor") or {})),
            shiny_elements=dict(
                cast("dict[str, list[dict[str, Any]]]", meta.get("shiny_elements") or {})
            ),
            inputs=dict(cast("dict[str, Any]", meta.get("inputs") or {})),
            extra_root_inputs=dict(cast("dict[str, Any]", meta.get("extra_root_inputs") or {})),
            files=dict(files),
            context_md=read_if("context.md"),
            content_html=read_if(files.get("content_html")),
            content_md=read_if(files.get("content_md")),
            screenshot_path=screenshot_path,
            figure_paths=fig_paths,
            table_paths=tbl_paths,
        )


@dataclass
class _SessionCommentState:
    session: Session
    store: CommentStore
    opts: _CommentOptions
    module_id: str | None
    app_token: str
    digest: str
    state_content: Any
    digest_val: reactive.Value[str]
    config_fn: Callable[[], dict[str, object]]
    push_sync: Callable[[], None]
    screenshot_url: str | None = None
    enabled: bool = True
    action_effect: Effect_ | None = None
    ready_effect: Effect_ | None = None
    state_effect: Effect_ | None = None
    cleanup_registered: bool = False
    injected: bool = False


_SESSION_STATES: WeakKeyDictionary[Session, _SessionCommentState] = WeakKeyDictionary()


def _get_or_create_store(
    session: Session, comments_dir: Path, tags: Iterable[str]
) -> CommentStore:
    app = _get_shidashi_app(session)
    if app is not None:
        existing = app._comment_stores.get(comments_dir)
        if existing is not None:
            if tags:
                existing._tags = _merge_tags(existing._tags, tags)
            return existing
        created = CommentStore(comments_dir, tags=tags)
        app._comment_stores[comments_dir] = created
        return created
    return CommentStore(comments_dir, tags=tags)


def _session_state(session: Session | None) -> _SessionCommentState | None:
    if session is None:
        session = get_current_session()
    if session is None:
        return None
    state = _SESSION_STATES.get(session)
    if state is not None:
        return state
    return _SESSION_STATES.get(session.root_scope())


# ---- Public API ----


def use_comments() -> HTMLDependency:
    """Standalone HTMLDependency loading the commenting JS/CSS bundle.

    Not needed inside ``shidashi`` templates (which already ship the bundle in
    ``shidashi/js/index.js`` and ``shidashi/css/shidashi.css``); useful for
    plain Shiny for Python apps or automatic injection via ``enable_comments()``.
    """
    src_dir = Path(
        str(resources.files("shidashi") / "builtin-templates" / "bslib-bare" / "www" / "shidashi")
    )
    return HTMLDependency(
        name="shidashi-comments",
        version="0.2.0",
        source={"package": None, "subdir": str(src_dir)},
        script={"src": "js/comments-standalone.js"},
        stylesheet={"href": "css/comments-standalone.css"},
    )


def comments_enabled(
    *,
    session: Session | None = None,
    module_id: str | None = None,
    root: str | os.PathLike[str] | None = None,
) -> bool:
    """Whether UI commenting is enabled for the active app and module.

    Checks ``app.enable_comments`` first (defaults to ``True``), then honors
    per-module ``enable_comments: no`` overrides in ``modules.yaml`` (and
    optional ``modules/<id>/module.yaml``), defaulting to ``True`` when
    omitted (R: ``shidashi::comments_enabled()``).
    """
    if session is None:
        session = get_current_session()
    app = _get_shidashi_app(session) if session is not None else None
    if app is not None and not _parse_enable_flag(app.enable_comments, default=True):
        return False

    mod_id = module_id or (_session_module_id(session) if session is not None else None)
    if not mod_id:
        return True

    root_path = Path(root).resolve() if root is not None else (app.root if app is not None else None)
    if root_path is None or not root_path.is_dir():
        return True

    settings = read_settings(root_path)
    if "enable_comments" in settings and not _parse_enable_flag(
        settings.get("enable_comments"), default=True
    ):
        return False
    modules = settings.get("modules")
    if isinstance(modules, Mapping):
        mod_entry = modules.get(mod_id)
        if isinstance(mod_entry, Mapping) and "enable_comments" in mod_entry:
            return _parse_enable_flag(mod_entry.get("enable_comments"), default=True)

    per_mod_yaml = root_path / "modules" / mod_id / "module.yaml"
    if per_mod_yaml.is_file():
        try:
            mod_cfg = yaml.safe_load(per_mod_yaml.read_text(encoding="utf-8"))
            if isinstance(mod_cfg, Mapping) and "enable_comments" in mod_cfg:
                return _parse_enable_flag(mod_cfg.get("enable_comments"), default=True)
        except (OSError, yaml.YAMLError):
            pass

    return True


def enable_comments(
    *,
    session: Session | None = None,
    tags: Iterable[str] = (),
    state_key: StateKeyProvider = None,
    context: ContextProvider = None,
    storage_path: str | os.PathLike[str] | None = None,
    store: CommentStore | None = None,
    enabled: bool | None = None,
    registered_inputs: RegisteredSpec = None,
    registered_outputs: RegisteredSpec = None,
    capture_screenshot: bool = True,
    capture_images: bool = True,
    capture_tables: bool = True,
    allow_element_picker: bool = True,
    exclude_inputs: Iterable[str] = (),
    exclude_selectors: Iterable[str] = (),
    max_html_chars: int = 20_000,
    on_comment: CommentCallback | None = None,
    inject: bool | Literal["auto"] = "auto",
) -> CommentStore | None:
    """Enable opt-in UI selection commenting and tagging on a Shiny session.

    Works both inside ``shidashi.App`` module servers and in standalone
    ``shiny.App`` servers (auto-injecting standalone JS/CSS via
    ``ui.insert_ui`` when ``inject="auto"``). Comments are stored under
    ``App.comment_path`` (default ``"./comments"``, resolved relative to
    ``app.root`` or used as-is if absolute; ``./comments/`` standalone),
    filtered by the digest of ``state_key`` (pass ``"*"``, ``...``, or
    ``float("nan")`` for a wildcard filter matching all digests), and
    automatically archived across app restarts. Each comment's ``meta.json``
    holds the digest and, as ``state_content``, the value that generated it
    (``{}`` when there is no state, ``null`` for the wildcard). The UI displays at most
    ``App.max_comments`` (default 40) comments at a time.

    When ``enabled`` is ``None`` (default), resolves via
    ``comments_enabled(session=session)``. When ``False``, commenting is
    disabled on the session and ``None`` is returned without creating storage.
    """
    if session is None:
        session = get_current_session()
    if session is None:
        raise RuntimeError(
            "enable_comments() must be called in server code, or with session="
        )

    eff_enabled = comments_enabled(session=session) if enabled is None else _parse_enable_flag(enabled, default=True)
    if not eff_enabled:
        disable_comments(session=session)
        return None

    root = session.root_scope()
    comments_dir = store.path if store is not None else _resolve_comments_dir(storage_path, session)
    if store is not None:
        if tags:
            store._tags = _merge_tags(store._tags, tags)
        active_store = store
    else:
        active_store = _get_or_create_store(session, comments_dir, tags)

    reg_in = _normalize_registered_spec(registered_inputs)
    reg_out = _normalize_registered_spec(registered_outputs)
    has_registry = reg_in is not None or reg_out is not None
    ns_str = str(session.ns)
    ns_prefix = f"{ns_str}-" if ns_str else ""

    def _dom_reg_map(spec: dict[str, str] | None) -> dict[str, str]:
        if spec is None:
            return {}
        return {f"{ns_prefix}{k}": (v or k) for k, v in spec.items()}

    opts = _CommentOptions(
        context=context,
        exclude_inputs=tuple(str(x) for x in exclude_inputs),
        on_comment=on_comment,
        registered_inputs=reg_in,
        registered_outputs=reg_out,
    )
    excl_selectors = [str(s) for s in exclude_selectors]
    module_id = _session_module_id(session)
    app_token = _resolve_app_token(session)

    try:
        with reactive.isolate():
            initial_digest, initial_content = _compute_comment_digest(state_key, session)
    except (SilentException, RuntimeError):
        initial_digest, initial_content = _compute_comment_digest(None)

    existing_state = _SESSION_STATES.get(root)
    screenshot_url: str | None = None
    if existing_state is not None:
        for eff in (
            existing_state.action_effect,
            existing_state.ready_effect,
            existing_state.state_effect,
        ):
            if eff is not None:
                eff.destroy()
        if existing_state.store is active_store:
            screenshot_url = existing_state.screenshot_url
        else:
            existing_state.store._sessions.pop(root.id, None)

    if screenshot_url is None:
        screenshot_url = _register_screenshot_route(session, active_store)

    digest_val = (
        existing_state.digest_val
        if existing_state is not None
        else reactive.Value(initial_digest)
    )
    digest_val.set(initial_digest)

    # Placeholder callbacks rebound below once `state` is created
    def _filtered_wire_comments(cur_state: _SessionCommentState) -> list[dict[str, Any]]:
        summaries = cur_state.store.list_summaries(
            digest=cur_state.digest,
            current_app_token=cur_state.app_token,
        )
        return [s.to_wire(current_app_token=cur_state.app_token) for s in summaries]

    state = _SessionCommentState(
        session=session,
        store=active_store,
        opts=opts,
        module_id=module_id,
        app_token=app_token,
        digest=initial_digest,
        state_content=initial_content,
        digest_val=digest_val,
        config_fn=dict,
        push_sync=lambda: None,
        screenshot_url=screenshot_url,
        enabled=True,
        cleanup_registered=existing_state.cleanup_registered if existing_state else False,
        injected=existing_state.injected if existing_state else False,
    )

    def sync_payload() -> dict[str, object]:
        payload: dict[str, object] = {
            "tags": active_store.tags,
            "comments": _filtered_wire_comments(state),
            "digest": state.digest,
            "max_comments": _resolve_max_comments(session),
            "has_registry": has_registry,
            "registered_inputs": _dom_reg_map(reg_in),
            "registered_outputs": _dom_reg_map(reg_out),
        }
        if state.module_id is not None:
            payload["current_module_id"] = state.module_id
        if state.screenshot_url:
            payload["screenshot_url_base"] = state.screenshot_url
        return payload

    def config_payload() -> dict[str, object]:
        payload: dict[str, object] = {
            "enabled": True,
            "tags": active_store.tags,
            "comments": _filtered_wire_comments(state),
            "digest": state.digest,
            "author": _resolve_author(session),
            "has_registry": has_registry,
            "registered_inputs": _dom_reg_map(reg_in),
            "registered_outputs": _dom_reg_map(reg_out),
            "allow_element_picker": bool(allow_element_picker),
            "capture_screenshot": bool(capture_screenshot),
            "capture_images": bool(capture_images),
            "capture_tables": bool(capture_tables),
            "exclude_selectors": excl_selectors,
            "max_html_chars": int(max_html_chars),
            "max_comments": _resolve_max_comments(session),
        }
        if state.module_id is not None:
            payload["current_module_id"] = state.module_id
        if state.screenshot_url:
            payload["screenshot_url_base"] = state.screenshot_url
        return payload

    def push_sync() -> None:
        if state.enabled:
            send(session, "shidashi.comments_sync", sync_payload())

    state.config_fn = config_payload
    state.push_sync = push_sync

    _SESSION_STATES[root] = state
    _SESSION_STATES[session] = state
    active_store._sessions[root.id] = state

    if callable(state_key):

        @reactive.effect(session=session)
        def _on_state_key_change() -> None:
            new_digest, new_content = _compute_comment_digest(state_key, session)
            if new_digest != state.digest:
                state.digest = new_digest
                state.state_content = new_content
                state.digest_val.set(new_digest)
                state.push_sync()

        state.state_effect = _on_state_key_change

    action_input = root.input[_ACTION_INPUT]
    ready_input = root.input[_READY_INPUT]

    @reactive.effect(session=root)
    @reactive.event(action_input, ignore_none=True, ignore_init=False)
    def _on_comment_action() -> None:
        payload = action_input()
        if not isinstance(payload, Mapping):
            return
        action = payload.get("action")
        if not isinstance(action, str):
            return
        st = state.store
        cur_opts = state.opts
        try:
            if action == "add":
                st.add(
                    payload,
                    session,
                    cur_opts,
                    digest=state.digest,
                    state_content=state.state_content,
                    app_token=state.app_token,
                )
            elif action == "update":
                cid = payload.get("id")
                if isinstance(cid, str):
                    st.update(
                        cid,
                        comment=cast("str | None", payload.get("comment")),
                        tags=payload.get("tags"),
                        refresh_snapshot=bool(payload.get("refresh_snapshot")),
                        payload=payload,
                        session=session,
                        app_token=state.app_token,
                        opts=cur_opts,
                    )
            elif action == "delete":
                cid = payload.get("id")
                if isinstance(cid, str):
                    st.delete(cid, session=session, opts=cur_opts)
            elif action == "add_tag":
                st.add_tags(payload.get("tags") or payload.get("tag") or [])
        except Exception:
            _logger.exception("Failed handling shidashi comment action %r", action)

    @reactive.effect(session=root)
    @reactive.event(ready_input, ignore_none=True, ignore_init=False)
    def _on_comments_ready() -> None:
        if state.enabled:
            send(session, "shidashi.comments_config", state.config_fn())

    state.action_effect = _on_comment_action
    state.ready_effect = _on_comments_ready

    if not state.cleanup_registered:
        state.cleanup_registered = True

        def _cleanup() -> None:
            state.store._sessions.pop(root.id, None)

        root.on_ended(_cleanup)

    should_inject = inject is True or (inject == "auto" and _get_shidashi_app(session) is None)
    if should_inject and not state.injected:
        state.injected = True
        try:
            ui.insert_ui(
                TagList(use_comments()),
                selector="head",
                where="beforeEnd",
                immediate=True,
                session=root,
            )
        except Exception:
            _logger.exception("Failed injecting standalone comments dependency")

    send(session, "shidashi.comments_config", config_payload())
    return active_store


def disable_comments(*, session: Session | None = None) -> None:
    """Disable the commenting UI on ``session`` (defaults to current session)."""
    if session is None:
        session = get_current_session()
    if session is None:
        return
    state = _session_state(session)
    if state is not None:
        state.enabled = False
        if state.state_effect is not None:
            state.state_effect.destroy()
            state.state_effect = None
    send(session, "shidashi.comments_config", {"enabled": False})


def get_comments(
    *,
    session: Session | None = None,
    module_id: str | None = None,
    tags: Iterable[str] | None = None,
    digest: str | None = None,
    archived: bool | None = None,
    store: CommentStore | None = None,
) -> list[CommentSummary]:
    """Reactive read of lightweight ``CommentSummary`` entries.

    Defaults to the active session's current ``state_key`` digest across all
    modules. Pass ``module_id`` to restrict to a single module, or
    ``digest="all"`` to include all digests.
    """
    state = _session_state(session)
    st = store if store is not None else (state.store if state is not None else None)
    if st is None:
        return []
    try:
        st._version()
    except RuntimeError:
        pass
    if state is not None:
        try:
            state.digest_val()
        except RuntimeError:
            pass

    eff_module = module_id
    eff_digest = digest if digest is not None else (state.digest if state else None)
    cur_token = state.app_token if state is not None else None

    return st.list_summaries(
        module_id=eff_module,
        tags=tags,
        digest=eff_digest,
        archived=archived,
        current_app_token=cur_token,
    )


def read_comment(
    comment_id: str,
    *,
    session: Session | None = None,
    store: CommentStore | None = None,
) -> CommentRecord | None:
    """Lazily read a full ``CommentRecord`` and its on-disk content."""
    st = store
    if st is None:
        state = _session_state(session)
        st = state.store if state is not None else None
    if st is None:
        return None
    return st.read(comment_id)


def get_comment_tags(
    *,
    session: Session | None = None,
    store: CommentStore | None = None,
) -> list[str]:
    """Reactive read of the available tag catalog."""
    st = store
    if st is None:
        state = _session_state(session)
        st = state.store if state is not None else None
    if st is None:
        return []
    try:
        st._version()
    except RuntimeError:
        pass
    return st.tags


def add_comment_tags(
    tags: Iterable[str] | str,
    *,
    session: Session | None = None,
    store: CommentStore | None = None,
) -> list[str]:
    """Add tags to the store and sync them to connected browsers."""
    st = store
    if st is None:
        state = _session_state(session)
        st = state.store if state is not None else None
    if st is None:
        raise RuntimeError(
            "Comments have not been enabled for this session. Call enable_comments() first."
        )
    return st.add_tags(tags)
