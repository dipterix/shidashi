"""The Jinja environment that renders a template's pages, and the HTML
dependencies a page needs."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from importlib import resources
from pathlib import Path
from typing import cast

import jinja2
from htmltools import HTML, HTMLDependency, Tag, TagChild, TagList
from markupsafe import Markup
from shiny import ui

# Where ui.page_html() inserts the dependencies; templates write it through
# view.head_content()
DEPS_PLACEHOLDER = '<meta name="shiny-dependency-placeholder" content="">'

# The dependencies ui.page_html() always puts on a page itself (requirejs,
# jQuery, Shiny). It does not remove duplicates, so a page must not add these.
PAGE_HTML_DEPENDENCY_NAMES: frozenset[str] = frozenset(
    dep.name for dep in ui.page_html(DEPS_PLACEHOLDER).render()["dependencies"]
)


def resolve_dependencies(
    deps: Iterable[HTMLDependency], *, exclude: Collection[str] = ()
) -> list[HTMLDependency]:
    """One dependency per name, in first-seen order, keeping the highest version.

    Names in ``exclude`` are dropped.
    """
    resolved: dict[str, HTMLDependency] = {}
    for dep in deps:
        if dep.name in exclude:
            continue
        current = resolved.get(dep.name)
        if current is None or dep.version > current.version:
            resolved[dep.name] = dep
    return list(resolved.values())


def _is_html(value: object) -> bool:
    """Whether htmltools renders ``value`` (tags, raw HTML, lists of them)."""
    return isinstance(value, (Tag, TagList, HTML, HTMLDependency, list, tuple)) or hasattr(
        value, "tagify"
    )


@jinja2.pass_context
def _finalize(context: jinja2.runtime.Context, value: object) -> object:
    """Turn what a template expression gives into text.

    htmltools objects become markup (they are not escaped again), and their
    dependencies go to the page's view; None becomes an empty string.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if _is_html(value):
        tagified = TagList(cast(TagChild, value)).tagify()
        view = context.get("view")
        if view is not None and hasattr(view, "_add_dependencies"):
            view._add_dependencies(tagified.get_dependencies())
        return Markup(tagified.get_html_string())
    return value


def make_environment(root: Path) -> jinja2.Environment:
    """The Jinja environment for the template in ``root``.

    Templates are found relative to ``root`` (``index.html``,
    ``views/header.html``, ``modules/<id>/module-ui.html``) and re-read when
    they change. Undefined names are errors, as they are in R's templates.
    """
    return jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(root)),
        autoescape=True,
        auto_reload=True,
        undefined=jinja2.StrictUndefined,
        finalize=_finalize,
    )


def builtin_template(name: str = "bslib-bare") -> Path:
    """The folder of a template that ships with shidashi."""
    path = Path(str(resources.files("shidashi") / "builtin-templates" / name))
    if not (path / "index.html").is_file():
        raise ValueError(f"shidashi has no builtin template named {name!r}")
    return path
