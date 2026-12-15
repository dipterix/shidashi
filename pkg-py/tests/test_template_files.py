"""The bslib-bare template's HTML: no R left, valid Jinja, and pages that see
only `view`."""

import re
from importlib import resources
from pathlib import Path

import jinja2
import jinja2.meta

from shidashi._template import make_environment

TPL = Path(str(resources.files("shidashi") / "builtin-templates" / "bslib-bare"))
FIXTURES = Path(__file__).parent / "fixtures" / "r"

# Pages rendered with only `view` in scope
PAGES = [
    "index.html",
    "views/module-ui.html",
    "views/404.html",
    "views/500.html",
    "views/header.html",
    "modules/page500/module-ui.html",
]
# R that the templates used to call; none of it may be left
R_TOKENS = re.compile(
    r"shidashi::|paste\(|ifelse\(|local\(|%in%|get0\(|headContent\(|\bFALSE\b|\bTRUE\b"
    r"|\.shared_id|\.request\$|<-"
)
EXPRESSION = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.DOTALL)


def _html_files() -> list[Path]:
    return sorted(p for p in TPL.rglob("*.html") if "www" not in p.relative_to(TPL).parts)


def _undeclared(name: str) -> set[str]:
    env = make_environment(TPL)
    return jinja2.meta.find_undeclared_variables(env.parse((TPL / name).read_text()))


def test_templates_have_no_r_calls():
    files = _html_files()
    assert files
    for path in files:
        for expr in EXPRESSION.findall(path.read_text()):
            assert not R_TOKENS.search(expr), f"{path.relative_to(TPL)}: {expr}"


def test_templates_parse_as_jinja():
    env = make_environment(TPL)
    files = _html_files()
    assert files
    for path in files:
        env.parse(path.read_text())


def test_pages_only_use_view():
    for name in PAGES:
        assert _undeclared(name) == {"view"}, name


def test_menu_views_use_their_arguments():
    assert _undeclared("views/menu-item.html") == {
        "href",
        "active",
        "target",
        "module",
        "text",
        "icon",
        "badge",
    }
    assert _undeclared("views/menu-item-dropdown.html") == {"active", "icon", "text", "sub_items"}


def test_r_fixtures_exist():
    for name in ("sidebar", "index", "getstarted", "page500", "404"):
        assert (FIXTURES / f"{name}.html").is_file(), name
    assert (FIXTURES / "modules.yaml").is_file()
    assert (FIXTURES / "sidebar.html").read_text().count("shidashi-nav-link") == 14
