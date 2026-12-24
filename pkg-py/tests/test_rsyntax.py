"""The R that templates use: splitting template text into blocks, parsing,
evaluating, and how values become HTML (htmltools 0.5.9 rules, measured in R
on 2026-12-15)."""

from __future__ import annotations

from pathlib import Path

import pytest
from htmltools import HTML

from shidashi._rsyntax import (
    Env,
    TemplateError,
    TemplateSyntaxError,
    as_character,
    evaluate,
    parse,
    r_name_to_python,
    split_template,
    to_html,
)
from shidashi.ui import as_icon

R_TEMPLATES = Path(__file__).resolve().parents[2] / "inst" / "builtin-templates"

# The distinct {{ }} expressions of rave-pipelines' index.html, views/*.html and
# modules/*/module-ui.html, collected on 2026-12-15 (that repository is not here)
RAVE_PIPELINES_EXPRESSIONS = [
    ".request$QUERY_STRING",
    "badge",
    "body",
    "body_main",
    "body_side",
    "card_id",
    "class",
    "class_body",
    "class_content",
    "class_header",
    "data_title",
    "error",
    "footer",
    "frontpage()",
    "get0('data_title', ifnotfound = '')",
    "headContent()",
    "href",
    "icon",
    "id_tabset",
    "if(active){' active'}else{''}",
    "if(active){' menu-open'}else{''}",
    'if(length(icon) > 0){ icon }else{""}',
    "ifelse('dark-mode' %in% body_class(), 'shidashi-tab-bar--dark', 'shidashi-tab-bar--light')",
    "ifelse('dark-mode' %in% sidebar_class(), 'shidashi-sidebar--dark', 'shidashi-sidebar--light')",
    "ifelse(collapsed, 'false', 'true')",
    "ifelse(length(style_body), paste(style_body, collapse=';'), '')",
    "ifelse(length(style_header), paste(style_header, collapse=';'), '')",
    "ifelse(start_collapsed, 'shidashi-collapsed start-collapsed', '')",
    "itemId",
    "loader_html()",
    'local({ l = page_loader(); if(is.null(l)) {""} else {l} })',
    ("local({ logo <- page_logo('normal'); if(!is.null(logo) && nzchar(logo))"
    " HTML(paste0('<img src=\"', logo, '\" alt=\"Logo\" class=\"shidashi-brand-image rounded\""
    " style=\"opacity:.8\">')) else '' })"),
    "module",
    "module_html()",
    "module_title()",
    "module_ui_main()",
    "page_title()",
    "page_title(FALSE)",
    "parentId",
    "paste(body_class(), collapse=' ')",
    "paste(nav_class(), collapse = ' ')",
    "ravedash::ravedash_footer(ns(NULL))",
    'ravedash::ravedash_footer(ns(NULL), "Re-generate & Visualize" )',
    'ravedash::ravedash_footer(ns(NULL), label = "Create Epoch File")',
    'ravedash::ravedash_footer(ns(NULL), label = "Generate Reports")',
    ('ravedash::ravedash_footer(ns(NULL), label = "Stage & Show Electrode Table",'
    " auto_recalculation = FALSE)"),
    'ravedash::ravedash_footer(ns(NULL), label="Export Group Atlas")',
    'ravedash::ravedash_footer(ns(NULL), label="Export Report")',
    "ravedash::ravedash_footer(ns(NULL), label='Update Group Viewer')",
    'ravedash::ravedash_footer(ns(NULL), message_action = "message_button_clicked")',
    ('ravedash::ravedash_footer(ns(NULL), message_action = "message_button_clicked",'
    ' label = "Apply Filters")'),
    ('ravedash::ravedash_footer(ns(NULL), message_action = "message_button_clicked",'
    ' label = "RAVE!")'),
    "shidashi:::combine_class('card-accordion-item', class)",
    "shidashi:::combine_class('card-accordion-title', if(collapsed){'collapsed'}else{''} )",
    "shidashi:::combine_class('collapse', if(collapsed){''}else{'show'} )",
    "shidashi::adminlte_sidebar(shared_id=.shared_id)",
    "shidashi::bslib_dependency()",
    "shidashi::guess_body_class(body_class())",
    ('shidashi::include_view("500.html", .env = list(error = "Jupyter server has not been'
    ' launched yet."))'),
    'shidashi::include_view("footer.html")',
    'shidashi::include_view("header.html")',
    "shidashi::module_drawer()",
    "sub_items",
    "target",
    "text",
    "title",
    "tools",
    "x",
]


def run(source: str, variables: dict[str, object] | None = None, view: object = None) -> str:
    """The HTML that a block holding ``source`` gives."""
    html, _ = to_html(evaluate(parse(source), Env(dict(variables or {}), view)))
    return html


class StubView:
    """Records the calls a template makes on its view."""

    secret = "s"

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = []

    def page_title(self, complete: bool = True) -> str:
        return "Full" if complete else "Short"

    def paste(self, *args: object, **kwargs: object) -> str:
        return "view-paste"

    def takes(self, *args: object, **kwargs: object) -> str:
        self.calls.append(("takes", args, kwargs))
        return "ok"


def test_split_template():
    assert split_template("a{{ '}}' }}b\n{{x}}") == [
        ("text", "a", 1),
        ("code", " '}}' ", 1),
        ("text", "b\n", 1),
        ("code", "x", 2),
    ]
    assert split_template("{{a}}{{b}}") == [("code", "a", 1), ("code", "b", 1)]
    assert split_template("no blocks") == [("text", "no blocks", 1)]
    # an escaped quote does not end the string
    assert split_template("{{ 'it\\'s }}' }}") == [("code", " 'it\\'s }}' ", 1)]
    with pytest.raises(TemplateSyntaxError, match="line 2"):
        split_template("a\n{{ x")


@pytest.mark.parametrize(
    ("source", "variables", "expected"),
    [
        ("'<b> & \"q\" \\'s'", {}, "&lt;b&gt; &amp; \"q\" 's"),
        ("TRUE", {}, "TRUE"),
        ("FALSE", {}, "FALSE"),
        ("1.5", {}, "1.5"),
        ("2L", {}, "2"),
        ("2", {}, "2"),
        ("-1", {}, "-1"),
        ("100000", {}, "1e+05"),
        ("123456", {}, "123456"),
        ("0.1", {}, "0.1"),
        ("1e-4", {}, "1e-04"),
        ("1e6", {}, "1e+06"),
        ("NULL", {}, ""),
        ("c()", {}, ""),
        ("HTML('<b>')", {}, "<b>"),
        ("{ 'a'; 'b' }", {}, "b"),
        ("a <- 1; 'b'", {}, "b"),
        # an assignment gives its value, as in R
        ("x <- 'v'", {}, "v"),
        ("if (FALSE) 'a'", {}, ""),
        ("ifelse(length(NULL), 'a', 'b')", {}, "b"),
        ("paste(ifelse(c(TRUE, FALSE), 'a', 'b'), collapse = '')", {}, "ab"),
        ("paste('a', NULL, 'b')", {}, "a  b"),
        ("paste0('x', NULL)", {}, "x"),
        ("paste(NULL, collapse = ' ')", {}, ""),
        ("paste(c('a', 'b'), collapse = '+')", {}, "a+b"),
        ("paste(1.5, TRUE, 2L, sep = '|')", {}, "1.5|TRUE|2"),
        # Review Focus 2: an R escape and the letter typed in the file
        ("'\\u00e9'", {}, "\u00e9"),
        ("'\u00e9'", {}, "\u00e9"),
        ('local({ l = NULL; if(is.null(l)) {""} else {l} })', {}, ""),
        ("get0('nope', ifnotfound = '')", {}, ""),
        ("get0('x', ifnotfound = '')", {"x": "X"}, "X"),
        ("'dark-mode' %in% c('a', 'dark-mode')", {}, "TRUE"),
        ("'a' %in% NULL", {}, "FALSE"),
        ("!is.null(x) && nzchar(x)", {"x": "a"}, "TRUE"),
        ("!is.null(x) && nzchar(x)", {"x": None}, "FALSE"),
        ("is.null(x) || x", {"x": None}, "TRUE"),
        ("shidashi:::combine_class('a b', if(TRUE){'b c'}else{''})", {}, "a b c"),
        (".request$QUERY_STRING", {".request": {"QUERY_STRING": "?a=1&b=2"}}, "?a=1&amp;b=2"),
        (".request$NOPE", {".request": {}}, ""),
        ("list(a = 'x')$a", {}, "x"),
        ("x == 'a'", {"x": "a"}, "TRUE"),
        ("x != 2", {"x": 2}, "FALSE"),
        ("length(x) > 0", {"x": ["a", "b"]}, "TRUE"),
        ("length(x) >= 1 && length(y) <= 0", {"x": "a", "y": []}, "TRUE"),
        ("list('a', HTML('<i></i>'))", {}, "a\n<i></i>"),
        ("x  # a comment", {"x": "y"}, "y"),
        ("`x`", {"x": "y"}, "y"),
        ("{\n  a = 'p'\n  b <- 'q'\n  paste0(a, b)\n}", {}, "pq"),
        ("if (x)\n'a' else\n'b'", {"x": False}, "b"),
        ("ifelse(TRUE, 'y', 'n')", {}, "y"),
        ("headContent()", {}, '<meta name="shiny-dependency-placeholder" content="">'),
    ],
)
def test_htmltools_cases(source, variables, expected):
    assert run(source, variables) == expected


def test_vectors_longer_than_one_are_errors():
    with pytest.raises(TemplateError, match="paste"):
        run("c('a', 'b')")
    with pytest.raises(TemplateError, match="paste"):
        run("x", {"x": ["dark-mode", "y"]})


@pytest.mark.parametrize(
    ("source", "construct"),
    [
        ("function(x) x", "function"),
        ("for (i in 1) i", "for"),
        ("while (TRUE) 1", "while"),
        ("repeat 1", "repeat"),
        ("x[1]", "["),
        ("x[[1]]", "[["),
        ("1 + 2", "+"),
        ("1 - 2", "-"),
        ("1 / 3", "/"),
        ("2 * 3", "*"),
        ("a:b", ":"),
        ("a & b", "&"),
        ("a | b", "|"),
        ("NA", "NA"),
        ("x <<- 1", "<<-"),
        ("1 -> x", "->"),
        ("x %% 2", "%%"),
    ],
)
def test_unsupported_constructs(source, construct):
    with pytest.raises(TemplateSyntaxError, match="View method") as info:
        parse(source)
    assert f"`{construct}`" in str(info.value)


@pytest.mark.parametrize("source", ["f(a", "'abc", "(", "a b", "f(a,)", "if (a) b else"])
def test_syntax_errors_name_the_line(source):
    with pytest.raises(TemplateSyntaxError, match="line 7"):
        parse("\n" + source, line=6)


@pytest.mark.parametrize(
    ("source", "variables", "message"),
    [
        ("if (NULL) 1", {}, "argument is of length zero"),
        ("if (c(TRUE, FALSE)) 1", {}, "the condition has length > 1"),
        ("if ('maybe') 1", {}, "not interpretable as logical"),
        ("NULL && TRUE", {}, "invalid 'x' type"),
        ("TRUE && c(TRUE, FALSE)", {}, "'length = 2' in coercion to 'logical(1)'"),
        ("nope", {}, "object 'nope' not found"),
        ("nope()", {}, 'could not find function "nope"'),
        ("-'a'", {}, "invalid argument to unary operator"),
        ("x$a", {"x": 1.5}, "$ operator is invalid"),
        ("list(a = 1, 2)", {}, "names"),
    ],
)
def test_evaluation_errors(source, variables, message):
    with pytest.raises(TemplateError) as info:
        run(source, variables)
    assert message in str(info.value)


def test_lookup_order():
    view = StubView()
    # template variables, then the view, then R's functions
    assert run("page_title", {"page_title": "var"}, view) == "var"
    assert run("page_title(FALSE)", {}, view) == "Short"
    assert run("shidashi::page_title()", {}, view) == "Full"
    assert run("paste('a')", {}, view) == "view-paste"
    assert run("paste('a')", {}, None) == "a"
    # in a call, a binding that is not a function is skipped (R's rule)
    assert run("paste('a')", {"paste": "not a function"}) == "a"
    # pkg:: looks at the view and R's functions only
    assert run("shidashi::paste('a')", {"paste": "x"}, None) == "a"
    # the view's attributes, but none that start with "_"
    assert run("secret", {}, view) == "s"
    with pytest.raises(TemplateError, match="not found"):
        run(".secret", {}, view)
    with pytest.raises(TemplateError, match="a method or attribute of StubView,"):
        run("nope()", {}, view)


def test_named_arguments_get_python_names():
    view = StubView()
    run("takes('f', class = 'x', .env = list(a = 'b'), shared_id = .shared_id)",
        {".shared_id": "sid"}, view)
    assert view.calls == [
        ("takes", ("f",), {"class_": "x", "_env": {"a": "b"}, "shared_id": "sid"})
    ]


def test_r_name_to_python():
    assert r_name_to_python("class") == "class_"
    assert r_name_to_python(".env") == "_env"
    assert r_name_to_python("is.null") == "is_null"
    assert r_name_to_python("shared_id") == "shared_id"


def test_a_function_value_is_an_error():
    with pytest.raises(TemplateError, match="function"):
        run("page_title", {}, StubView())


def test_assignment_is_shared_across_blocks_but_not_out_of_local():
    env = Env({})
    evaluate(parse("x <- 'a'"), env)
    assert to_html(evaluate(parse("x"), env))[0] == "a"
    evaluate(parse("local({ y <- 1 })"), env)
    with pytest.raises(TemplateError, match="'y' not found"):
        evaluate(parse("y"), env)
    assert env.variables == {"x": "a"}


def test_to_html_collects_dependencies():
    html, deps = to_html(as_icon("rocket"))
    assert "fa-rocket" in html
    assert [dep.name for dep in deps] == ["font-awesome"]
    html, deps = to_html([HTML("<b>"), as_icon("rocket"), None])
    assert html.startswith("<b>\n<i ")
    assert [dep.name for dep in deps] == ["font-awesome"]


def test_as_character():
    assert as_character(None) == []
    assert as_character(True) == ["TRUE"]
    assert as_character(2) == ["2"]
    assert as_character(1e5) == ["1e+05"]
    assert as_character(1 / 3) == ["0.333333333333333"]
    assert as_character(["a", 1.5, [False]]) == ["a", "1.5", "FALSE"]


def test_r_templates_parse():
    if not R_TEMPLATES.is_dir():
        pytest.skip("inst/builtin-templates is not present")
    skipped = {"www", "node_modules"}
    files = [p for p in R_TEMPLATES.rglob("*.html") if skipped.isdisjoint(p.relative_to(R_TEMPLATES).parts)]
    assert len(files) > 20
    for path in files:
        for kind, source, line in split_template(path.read_text(encoding="utf-8")):
            if kind == "code":
                parse(source, line)


@pytest.mark.parametrize("source", RAVE_PIPELINES_EXPRESSIONS)
def test_rave_pipelines_expressions_parse(source):
    parse(source)
