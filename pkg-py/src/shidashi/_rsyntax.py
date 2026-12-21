"""The R that shidashi templates use, run in Python.

Templates are HTML with ``{{ R expression }}`` blocks, the format of R's
``htmltools::htmlTemplate()``, so the R and the Python packages run the same
files. This module splits a template into text and blocks, parses the part of
R that templates use, evaluates it, and turns the values into HTML the way
htmltools does.

Names resolve as in R's templates: names assigned in the template (innermost
``local()`` first), then the template's variables, then the page's view (so
``page_title()`` calls ``view.page_title()``, and ``shidashi::include_view()``
calls ``view.include_view()``), then the R functions in ``BUILTINS``.
"""

from __future__ import annotations

import keyword
import math
import numbers
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import NoReturn

from htmltools import HTML, HTMLDependency, Tag, TagList, html_escape

# Where ui.page_html() inserts the page's dependencies; headContent() gives it
DEPS_PLACEHOLDER = '<meta name="shiny-dependency-placeholder" content="">'

_UNSUPPORTED_HINT = "write a View method instead and call it from the template"


class TemplateSyntaxError(ValueError):
    """A template block that is not the R that templates can use."""


class TemplateError(ValueError):
    """An error while running a template block."""


def _unsupported(construct: str, line: int) -> NoReturn:
    raise TemplateSyntaxError(
        f"line {line}: `{construct}` is not supported in templates; {_UNSUPPORTED_HINT}"
    )


# ---- Splitting a template into text and blocks ----


def split_template(text: str) -> list[tuple[str, str, int]]:
    """The pieces of a template: ``("text", raw, line)`` and
    ``("code", source, line)``, where ``line`` is the line a piece starts on.

    As in htmltools' ``template_dfa()``, a block runs from ``{{`` to the next
    ``}}`` that is not inside a quoted string (``'``, ``"`` or a backtick).
    """
    pieces: list[tuple[str, str, int]] = []
    line = 1
    pos = 0
    size = len(text)
    while pos < size:
        start = text.find("{{", pos)
        if start < 0:
            break
        if start > pos:
            pieces.append(("text", text[pos:start], line))
            line += text.count("\n", pos, start)
        end = start + 2
        quote = ""
        while True:
            if end >= size:
                raise TemplateSyntaxError(f"line {line}: a {{{{ block is never closed with }}}}")
            char = text[end]
            if quote:
                if char == "\\":
                    end += 2
                    continue
                if char == quote:
                    quote = ""
            elif char in "'\"`":
                quote = char
            elif char == "}" and text.startswith("}}", end):
                break
            end += 1
        pieces.append(("code", text[start + 2 : end], line))
        line += text.count("\n", start, end + 2)
        pos = end + 2
    if pos < size:
        pieces.append(("text", text[pos:], line))
    return pieces


# ---- Tokens ----

_KEYWORDS = frozenset(
    {
        "if", "else", "repeat", "while", "function", "for", "next", "break", "in",
        "TRUE", "FALSE", "NULL", "Inf", "NaN", "NA", "NA_integer_", "NA_real_",
        "NA_character_", "NA_complex_",
    }
)  # fmt: skip

_TOKEN = re.compile(
    r"""
    (?P<space>[ \t\r\f\v]+)
  | (?P<comment>\#[^\n]*)
  | (?P<newline>\n)
  | (?P<number>0[xX][0-9a-fA-F]+[Li]?|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?[Li]?)
  | (?P<quote>["'`])
  | (?P<name>(?:[^\W\d_]|\.(?![0-9]))[\w.]*)
  | (?P<op>%[^%\n]*%|<<-|->>|:::|::|<-|->|<=|>=|==|!=|&&|\|\||\|>|\[\[|[-+*/^~?:=<>!&|$@(){}\[\],;\\])
    """,
    re.VERBOSE,
)

_ESCAPES = {
    "n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "`": "`",
    "a": "\a", "b": "\b", "f": "\f", "v": "\v", " ": " ", "\n": "\n",
}  # fmt: skip
_HEX = re.compile(r"[0-9a-fA-F]")


@dataclass(frozen=True)
class _Token:
    kind: str  # number, string, name, backtick, keyword, op, newline, end
    value: str
    line: int


def _read_string(source: str, pos: int, quote: str, line: int) -> tuple[str, int, int]:
    """Decode the string that starts after ``quote`` at ``pos``; returns its
    value, the position after the closing quote, and the line it ends on."""
    out: list[str] = []
    start_line = line
    while True:
        if pos >= len(source):
            raise TemplateSyntaxError(f"line {start_line}: a string is never closed")
        char = source[pos]
        if char == quote:
            return "".join(out), pos + 1, line
        if char == "\n":
            line += 1
        if char != "\\":
            out.append(char)
            pos += 1
            continue
        pos += 1
        if pos >= len(source):
            raise TemplateSyntaxError(f"line {start_line}: a string is never closed")
        code = source[pos]
        if code in _ESCAPES:
            out.append(_ESCAPES[code])
            line += code == "\n"
            pos += 1
        elif code in "xuU":
            limit = {"x": 2, "u": 4, "U": 8}[code]
            pos += 1
            braced = code != "x" and pos < len(source) and source[pos] == "{"
            if braced:
                close = source.find("}", pos)
                digits = source[pos + 1 : close] if close > 0 else ""
                pos = close + 1
            else:
                digits = ""
                while len(digits) < limit and pos < len(source) and _HEX.match(source[pos]):
                    digits += source[pos]
                    pos += 1
            if not digits or not all(_HEX.match(d) for d in digits):
                raise TemplateSyntaxError(f"line {line}: '\\{code}' needs hexadecimal digits")
            out.append(chr(int(digits, 16)))
        elif code in "01234567":
            digits = ""
            while len(digits) < 3 and pos < len(source) and source[pos] in "01234567":
                digits += source[pos]
                pos += 1
            out.append(chr(int(digits, 8)))
        else:
            raise TemplateSyntaxError(f"line {line}: '\\{code}' is an unrecognized escape")


def _tokenize(source: str, line: int) -> list[_Token]:
    tokens: list[_Token] = []
    pos = 0
    while pos < len(source):
        match = _TOKEN.match(source, pos)
        if match is None:
            raise TemplateSyntaxError(f"line {line}: unexpected character {source[pos]!r}")
        kind = match.lastgroup or ""
        text = match.group()
        if kind == "newline":
            tokens.append(_Token("newline", text, line))
            line += 1
        elif kind == "quote":
            value, end, end_line = _read_string(source, match.end(), text, line)
            tokens.append(_Token("backtick" if text == "`" else "string", value, line))
            line = end_line
            pos = end
            continue
        elif kind == "name":
            tokens.append(_Token("keyword" if text in _KEYWORDS else "name", text, line))
        elif kind in ("number", "op"):
            tokens.append(_Token(kind, text, line))
        pos = match.end()
    tokens.append(_Token("end", "", line))
    return tokens


# ---- Syntax tree ----


@dataclass(frozen=True)
class Literal:
    value: object
    line: int


@dataclass(frozen=True)
class Name:
    name: str
    line: int


@dataclass(frozen=True)
class Namespaced:
    """``pkg::name`` or ``pkg:::name``: the package is not used in Python."""

    package: str
    name: str
    line: int


@dataclass(frozen=True)
class Dollar:
    target: Node
    name: str
    line: int


@dataclass(frozen=True)
class Argument:
    name: str | None
    value: Node


@dataclass(frozen=True)
class Call:
    function: Node
    arguments: tuple[Argument, ...]
    line: int


@dataclass(frozen=True)
class If:
    condition: Node
    then: Node
    otherwise: Node | None
    line: int


@dataclass(frozen=True)
class Statements:
    """Statements run in order (``{ }``, or a whole block); gives the last value."""

    body: tuple[Node, ...]
    line: int


@dataclass(frozen=True)
class Assign:
    name: str
    value: Node
    line: int


@dataclass(frozen=True)
class Unary:
    op: str
    operand: Node
    line: int


@dataclass(frozen=True)
class Binary:
    op: str
    left: Node
    right: Node
    line: int


Node = Literal | Name | Namespaced | Dollar | Call | If | Statements | Assign | Unary | Binary

# ---- Parser ----

# Binding power of the infix operators templates can use (higher binds tighter)
_ASSIGN_EQUAL = 5
_INFIX = {
    "=": _ASSIGN_EQUAL,
    "<-": 10,
    "||": 20,
    "&&": 30,
    "==": 50,
    "!=": 50,
    "<": 50,
    ">": 50,
    "<=": 50,
    ">=": 50,
    "%in%": 60,
}
_RIGHT_ASSOCIATIVE = frozenset({"=", "<-"})
_NOT_POWER = 40
_MINUS_POWER = 70
_UNSUPPORTED_OPS = frozenset(
    {"+", "-", "*", "/", "^", ":", "~", "?", "&", "|", "|>", "->", "->>", "<<-", "@", "\\"}
)
_UNSUPPORTED_KEYWORDS = frozenset(
    {"function", "for", "while", "repeat", "next", "break", "in", "NA",
     "NA_integer_", "NA_real_", "NA_character_", "NA_complex_"}
)  # fmt: skip


class _Parser:
    def __init__(self, tokens: list[_Token]) -> None:
        self.tokens = tokens
        self.pos = 0
        # "(" where new lines do not end an expression, "{" where they do
        self.context: list[str] = []

    # -- tokens --

    def _skips_newlines(self) -> bool:
        return bool(self.context) and self.context[-1] == "("

    def peek(self) -> _Token:
        if self._skips_newlines():
            self.skip_newlines()
        return self.tokens[self.pos]

    def take(self) -> _Token:
        token = self.peek()
        if token.kind != "end":
            self.pos += 1
        return token

    def skip_newlines(self) -> None:
        while self.tokens[self.pos].kind == "newline":
            self.pos += 1

    def expect(self, value: str) -> _Token:
        token = self.take()
        if token.kind != "op" or token.value != value:
            self.unexpected(token, f"expected `{value}`")
        return token

    @staticmethod
    def unexpected(token: _Token, detail: str = "") -> NoReturn:
        what = "the end of the block" if token.kind == "end" else f"`{token.value}`"
        if token.kind == "newline":
            what = "a new line"
        if token.kind in ("string", "backtick"):
            what = f"the string {token.value!r}"
        suffix = f" ({detail})" if detail else ""
        raise TemplateSyntaxError(f"line {token.line}: unexpected {what}{suffix}")

    # -- statements --

    def statements(self, closing: str | None) -> list[Node]:
        body: list[Node] = []
        while True:
            token = self.tokens[self.pos]
            if token.kind == "newline" or (token.kind == "op" and token.value == ";"):
                self.pos += 1
                continue
            if closing is not None and token.kind == "op" and token.value == closing:
                return body
            if token.kind == "end":
                if closing is not None:
                    self.unexpected(token, f"expected `{closing}`")
                return body
            body.append(self.expression(0))
            token = self.tokens[self.pos]
            if token.kind == "newline" or (token.kind == "op" and token.value == ";"):
                continue
            if closing is not None and token.kind == "op" and token.value == closing:
                return body
            if token.kind == "end" and closing is None:
                return body
            self.unexpected(token)

    # -- expressions --

    def expression(self, power: int) -> Node:
        left = self.postfix(self.prefix())
        while True:
            token = self.peek()
            if token.kind == "op" and token.value in _UNSUPPORTED_OPS:
                _unsupported(token.value, token.line)
            if token.kind == "op" and token.value.startswith("%") and token.value != "%in%":
                _unsupported(token.value, token.line)
            bind = _INFIX.get(token.value) if token.kind == "op" else None
            if bind is None or bind <= power:
                return left
            self.take()
            self.skip_newlines()
            right_power = bind - 1 if token.value in _RIGHT_ASSOCIATIVE else bind
            right = self.expression(right_power)
            if token.value in ("<-", "="):
                left = Assign(self._target(left, token), right, token.line)
            else:
                left = Binary(token.value, left, right, token.line)

    @staticmethod
    def _target(node: Node, token: _Token) -> str:
        if isinstance(node, Name):
            return node.name
        if isinstance(node, Literal) and isinstance(node.value, str):
            return node.value
        raise TemplateSyntaxError(
            f"line {token.line}: `{token.value}` can only assign to a name in templates;"
            f" {_UNSUPPORTED_HINT}"
        )

    def prefix(self) -> Node:
        token = self.take()
        if token.kind == "number":
            return Literal(_number(token), token.line)
        if token.kind == "string":
            return Literal(token.value, token.line)
        if token.kind == "backtick":
            return Name(token.value, token.line)
        if token.kind == "name":
            follow = self.tokens[self.pos]
            if follow.kind == "op" and follow.value in ("::", ":::"):
                self.pos += 1
                target = self.take()
                if target.kind not in ("name", "backtick", "string"):
                    self.unexpected(target, f"expected a name after `{follow.value}`")
                return Namespaced(token.value, target.value, token.line)
            return Name(token.value, token.line)
        if token.kind == "keyword":
            return self.keyword(token)
        if token.kind == "op":
            if token.value == "(":
                self.context.append("(")
                inner = self.expression(0)
                self.expect(")")
                self.context.pop()
                return inner
            if token.value == "{":
                self.context.append("{")
                body = self.statements("}")
                self.context.pop()
                self.expect("}")
                return Statements(tuple(body), token.line)
            if token.value == "!":
                return Unary("!", self.expression(_NOT_POWER), token.line)
            if token.value == "-":
                return Unary("-", self.expression(_MINUS_POWER), token.line)
            if token.value in _UNSUPPORTED_OPS or token.value.startswith("%"):
                _unsupported(token.value, token.line)
        self.unexpected(token)

    def keyword(self, token: _Token) -> Node:
        constants: dict[str, object] = {
            "TRUE": True,
            "FALSE": False,
            "NULL": None,
            "Inf": math.inf,
            "NaN": math.nan,
        }
        if token.value in constants:
            return Literal(constants[token.value], token.line)
        if token.value == "if":
            return self.if_else(token)
        if token.value in _UNSUPPORTED_KEYWORDS:
            _unsupported(token.value, token.line)
        self.unexpected(token)

    def if_else(self, token: _Token) -> If:
        self.context.append("(")
        self.expect("(")
        condition = self.expression(0)
        self.expect(")")
        self.context.pop()
        self.skip_newlines()
        then = self.expression(_ASSIGN_EQUAL)
        mark = self.pos
        self.skip_newlines()
        follow = self.tokens[self.pos]
        if follow.kind == "keyword" and follow.value == "else":
            self.pos += 1
            self.skip_newlines()
            otherwise = self.expression(_ASSIGN_EQUAL)
        else:
            self.pos = mark
            otherwise = None
        return If(condition, then, otherwise, token.line)

    def postfix(self, node: Node) -> Node:
        while True:
            token = self.tokens[self.pos]
            if self._skips_newlines() and token.kind == "newline":
                self.skip_newlines()
                token = self.tokens[self.pos]
            if token.kind != "op":
                return node
            if token.value == "(":
                self.pos += 1
                node = Call(node, self.arguments(), token.line)
            elif token.value == "$":
                self.pos += 1
                target = self.take()
                if target.kind not in ("name", "backtick", "string", "keyword"):
                    self.unexpected(target, "expected a name after `$`")
                node = Dollar(node, target.value, token.line)
            elif token.value in ("[", "[[", "@", "::", ":::"):
                _unsupported(token.value, token.line)
            else:
                return node

    def arguments(self) -> tuple[Argument, ...]:
        self.context.append("(")
        arguments: list[Argument] = []
        if self.peek().kind == "op" and self.peek().value == ")":
            self.take()
            self.context.pop()
            return ()
        while True:
            first = self.peek()
            follow = self.tokens[self.pos + 1] if first.kind != "end" else first
            if (
                first.kind in ("name", "string", "backtick")
                and follow.kind == "op"
                and follow.value == "="
            ):
                self.pos += 2
                arguments.append(Argument(first.value, self.expression(_ASSIGN_EQUAL)))
            else:
                arguments.append(Argument(None, self.expression(_ASSIGN_EQUAL)))
            token = self.take()
            if token.kind == "op" and token.value == ",":
                after = self.peek()
                if after.kind == "op" and after.value in (",", ")"):
                    self.unexpected(after, "an empty argument")
                continue
            if token.kind == "op" and token.value == ")":
                self.context.pop()
                return tuple(arguments)
            self.unexpected(token, "expected `,` or `)`")


def _number(token: _Token) -> object:
    text = token.value
    if text.endswith("i"):
        _unsupported(f"{text} (complex numbers)", token.line)
    integer = text.endswith("L")
    if integer:
        text = text[:-1]
    value = float(int(text, 16)) if text[:2].lower() == "0x" else float(text)
    if integer and value.is_integer():
        return int(value)
    return value


def parse(source: str, line: int = 1) -> Node:
    """Parse a block's source, which starts on ``line`` of its file.

    Raises ``TemplateSyntaxError`` naming the line for R that templates cannot
    use, and for malformed R.
    """
    parser = _Parser(_tokenize(source, line))
    body = parser.statements(None)
    return Statements(tuple(body), line)


# ---- Values ----


def _format_double(value: float) -> str:
    """A double as R's ``as.character()`` writes it: 15 significant digits,
    in fixed or scientific notation, whichever is shorter (fixed on a tie)."""
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Inf" if value > 0 else "-Inf"
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    mantissa, exponent_text = f"{abs(value):.14e}".split("e")
    digits = mantissa.replace(".", "").rstrip("0") or "0"
    exponent = int(exponent_text)
    scientific = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
    scientific += f"e{'-' if exponent < 0 else '+'}{abs(exponent):02d}"
    if exponent >= 0:
        whole = digits[: exponent + 1].ljust(exponent + 1, "0")
        fraction = digits[exponent + 1 :]
        fixed = whole + ("." + fraction if fraction else "")
    else:
        fixed = "0." + "0" * (-exponent - 1) + digits
    return sign + (fixed if len(fixed) <= len(scientific) else scientific)


def _is_plain(value: object) -> bool:
    return isinstance(value, (str, numbers.Number))


def _vector(value: object) -> list[object]:
    """The elements of an R value: ``NULL`` has none, a scalar one."""
    if value is None:
        return []
    if isinstance(value, dict):
        return list(value.values())
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _simplify(values: list[object]) -> object:
    return values[0] if len(values) == 1 else values


def as_character(value: object) -> list[str]:
    """R's ``as.character()``: the value's elements as text (tags as HTML)."""
    if value is None:
        return []
    if isinstance(value, bool):
        return ["TRUE" if value else "FALSE"]
    if isinstance(value, numbers.Integral):
        return [str(int(value))]
    if isinstance(value, numbers.Real):
        return [_format_double(float(value))]
    if isinstance(value, str):
        return [value]
    if isinstance(value, HTML):
        return [str(value)]
    if isinstance(value, (list, tuple, dict)):
        return [text for item in _vector(value) for text in as_character(item)]
    if isinstance(value, Tag) or hasattr(value, "tagify"):
        return [to_html(value)[0]]
    return [str(value)]


def to_html(value: object) -> tuple[str, list[HTMLDependency]]:
    """What a block's value shows as, with the dependencies of its tags.

    The rules of htmltools 0.5.9: text is escaped (``&``, ``<`` and ``>``);
    ``HTML()`` and tags go in as they are; ``NULL`` and empty values show
    nothing; ``TRUE`` shows as ``TRUE``; numbers as R prints them; the parts of
    a list are joined by new lines; a vector of two or more values is an error.
    """
    dependencies: list[HTMLDependency] = []
    return _to_html(value, dependencies), dependencies


def _to_html(value: object, dependencies: list[HTMLDependency]) -> str:
    if value is None:
        return ""
    if isinstance(value, HTMLDependency):
        dependencies.append(value)
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if isinstance(value, numbers.Real):
        return _format_double(float(value))
    if isinstance(value, str):
        return html_escape(value)
    if isinstance(value, (Tag, TagList, HTML)) or (
        hasattr(value, "tagify") and not isinstance(value, (list, tuple, dict))
    ):
        tagified = TagList(value).tagify()  # type: ignore[arg-type]
        dependencies.extend(tagified.get_dependencies())
        return tagified.get_html_string()
    if isinstance(value, (list, tuple, dict)):
        items = _vector(value)
        if len(items) > 1 and not isinstance(value, RList) and all(map(_is_plain, items)):
            shown = ", ".join(repr(item) for item in items[:3])
            raise TemplateError(
                f"a block gives {len(items)} values ({shown}{', ...' if len(items) > 3 else ''})"
                ", but a block must give one; R's htmlTemplate() fails here too."
                " Join them with paste(..., collapse = ' ')"
            )
        parts = (_to_html(item, dependencies) for item in items)
        return "\n".join(part for part in parts if part)
    html_method = getattr(value, "__html__", None)
    if callable(html_method):
        return str(html_method())
    if callable(value):
        name = getattr(value, "__name__", "it")
        raise TemplateError(f"a block gives the function {name}: call it, as {name}()")
    raise TemplateError(
        f"a block gives a {type(value).__name__} value, which a template cannot show"
    )


# ---- Evaluation ----


class Env:
    """Where a block's names are looked up.

    ``variables`` are the template's variables, which assignments in the
    template change, or the names a ``local()`` assigns. ``parent`` is the
    enclosing ``Env`` of a ``local()``. ``view`` is the page's view, or
    ``None``.
    """

    __slots__ = ("parent", "variables", "view")

    def __init__(
        self,
        variables: dict[str, object],
        view: object | None = None,
        parent: Env | None = None,
    ) -> None:
        self.variables = variables
        self.view = view
        self.parent = parent


_MISSING = object()


class RList(list[object]):
    """An unnamed R ``list()``: its parts show one per line, where a vector of
    two or more values would be an error."""


def r_name_to_python(name: str) -> str:
    """The Python name of an R name: dots become underscores, and a Python
    keyword gets a trailing underscore (``.env`` -> ``_env``, ``class`` -> ``class_``)."""
    python = name.replace(".", "_")
    return python + "_" if keyword.iskeyword(python) else python


def _view_attribute(view: object | None, name: str) -> object:
    if view is None:
        return _MISSING
    python = r_name_to_python(name)
    if python.startswith("_"):
        return _MISSING
    return getattr(view, python, _MISSING)


def _lookup(env: Env, name: str, *, function: bool) -> object:
    scope: Env | None = env
    while scope is not None:
        if name in scope.variables:
            value = scope.variables[name]
            if not function or callable(value):
                return value
        scope = scope.parent
    value = _view_attribute(env.view, name)
    if value is not _MISSING and (not function or callable(value)):
        return value
    return BUILTINS.get(name, _MISSING)


def _where(env: Env) -> str:
    view = "" if env.view is None else f"a method or attribute of {type(env.view).__name__}, "
    return (
        f"it is not a template variable, {view}or an R function that templates can use"
        f" ({', '.join(sorted(BUILTINS))})"
    )


def evaluate(node: Node, env: Env) -> object:
    """The value of a parsed block (or of one of its parts) in ``env``."""
    if isinstance(node, Literal):
        return node.value
    if isinstance(node, Name):
        value = _lookup(env, node.name, function=False)
        if value is _MISSING:
            raise TemplateError(f"object '{node.name}' not found: {_where(env)}")
        return value
    if isinstance(node, Namespaced):
        value = _view_attribute(env.view, node.name)
        if value is _MISSING:
            value = BUILTINS.get(node.name, _MISSING)
        if value is _MISSING:
            raise TemplateError(
                f"{node.package}::{node.name} not found: {_where(env)}"
            )
        return value
    if isinstance(node, Statements):
        value: object = None
        for statement in node.body:
            value = evaluate(statement, env)
        return value
    if isinstance(node, Call):
        return _call(node, env)
    if isinstance(node, If):
        if _condition(evaluate(node.condition, env)):
            return evaluate(node.then, env)
        return None if node.otherwise is None else evaluate(node.otherwise, env)
    if isinstance(node, Assign):
        value = evaluate(node.value, env)
        env.variables[node.name] = value
        return value
    if isinstance(node, Dollar):
        return _dollar(evaluate(node.target, env), node.name)
    if isinstance(node, Unary):
        return _unary(node.op, evaluate(node.operand, env))
    if node.op in ("&&", "||"):
        left = _flag(evaluate(node.left, env), "x", node.op)
        if left is (node.op == "||"):
            return left
        return _flag(evaluate(node.right, env), "y", node.op)
    left = evaluate(node.left, env)
    right = evaluate(node.right, env)
    if node.op == "%in%":
        return _in(left, right)
    return _compare(node.op, left, right)


def _call(node: Call, env: Env) -> object:
    target = node.function
    if isinstance(target, Name):
        function = _lookup(env, target.name, function=True)
        if function is _MISSING:
            raise TemplateError(f'could not find function "{target.name}": {_where(env)}')
    else:
        function = evaluate(target, env)
    special = next((form for form in _SPECIAL_FORMS if form is function), None)
    if special is not None:
        return special(node.arguments, env)
    if not callable(function):
        raise TemplateError("attempt to apply non-function")
    positional: list[object] = []
    named: dict[str, object] = {}
    for argument in node.arguments:
        value = evaluate(argument.value, env)
        if argument.name is None:
            positional.append(value)
        else:
            named[r_name_to_python(argument.name)] = value
    return function(*positional, **named)


def _dollar(target: object, name: str) -> object:
    if target is None:
        return None
    if isinstance(target, dict):
        return target.get(name)
    if _is_plain(target) or (isinstance(target, (list, tuple)) and not isinstance(target, TagList)):
        raise TemplateError("$ operator is invalid for atomic vectors")
    python = r_name_to_python(name)
    return None if python.startswith("_") else getattr(target, python, None)


_TRUE_TEXT = frozenset({"TRUE", "true", "True", "T"})
_FALSE_TEXT = frozenset({"FALSE", "false", "False", "F"})


def _logical(value: object) -> bool | None:
    """One element as R's logical; ``None`` when it cannot be one."""
    if isinstance(value, bool):
        return value
    if isinstance(value, numbers.Real):
        return None if math.isnan(float(value)) else value != 0
    if isinstance(value, str):
        return True if value in _TRUE_TEXT else False if value in _FALSE_TEXT else None
    return None


def _condition(value: object) -> bool:
    items = _vector(value)
    if not items:
        raise TemplateError("argument is of length zero")
    if len(items) > 1:
        raise TemplateError("the condition has length > 1")
    flag = _logical(items[0])
    if flag is None:
        raise TemplateError("argument is not interpretable as logical")
    return flag


def _flag(value: object, side: str, op: str) -> bool:
    if value is None:
        raise TemplateError(f"invalid '{side}' type in 'x {op} y'")
    items = _vector(value)
    if len(items) != 1:
        raise TemplateError(f"'length = {len(items)}' in coercion to 'logical(1)'")
    flag = _logical(items[0])
    if flag is None:
        raise TemplateError(f"invalid '{side}' type in 'x {op} y'")
    return flag


def _unary(op: str, value: object) -> object:
    out: list[object] = []
    for item in _vector(value):
        if op == "!":
            flag = None if isinstance(item, str) else _logical(item)
            if flag is None:
                raise TemplateError("invalid argument type")
            out.append(not flag)
        elif isinstance(item, numbers.Real):
            out.append(-int(item) if isinstance(item, bool) else -item)
        else:
            raise TemplateError("invalid argument to unary operator")
    return _simplify(out)


def _compare_one(op: str, left: object, right: object) -> bool:
    if isinstance(left, str) or isinstance(right, str):
        a: object = as_character(left)[0]
        b: object = as_character(right)[0]
    elif isinstance(left, numbers.Real) and isinstance(right, numbers.Real):
        a, b = float(left), float(right)
    else:
        raise TemplateError("comparison is possible only for atomic types")
    operations: dict[str, Callable[[object, object], bool]] = {
        "==": lambda x, y: x == y,
        "!=": lambda x, y: x != y,
        "<": lambda x, y: x < y,  # type: ignore[operator]
        ">": lambda x, y: x > y,  # type: ignore[operator]
        "<=": lambda x, y: x <= y,  # type: ignore[operator]
        ">=": lambda x, y: x >= y,  # type: ignore[operator]
    }
    return operations[op](a, b)


def _compare(op: str, left: object, right: object) -> object:
    a, b = _vector(left), _vector(right)
    if not a or not b:
        return []
    size = max(len(a), len(b))
    return _simplify([_compare_one(op, a[i % len(a)], b[i % len(b)]) for i in range(size)])


def _in(left: object, right: object) -> object:
    items, table = _vector(left), _vector(right)
    if any(isinstance(x, str) for x in [*items, *table]):
        keys = {text for item in table for text in as_character(item)}
        return _simplify([as_character(item)[0] in keys for item in items])
    return _simplify([item in table for item in items])


# ---- R functions that templates can use ----


def _paste(*args: object, sep: str = " ", collapse: str | None = None) -> object:
    vectors = [as_character(arg) for arg in args]
    if all(not vector for vector in vectors):
        joined: list[str] = []
    else:
        size = max(len(vector) for vector in vectors)
        vectors = [vector or [""] for vector in vectors]
        joined = [sep.join(v[i % len(v)] for v in vectors) for i in range(size)]
    if collapse is not None:
        return collapse.join(joined)
    return _simplify(list(joined))


def _paste0(*args: object, collapse: str | None = None) -> object:
    return _paste(*args, sep="", collapse=collapse)


def _ifelse(test: object, yes: object, no: object) -> object:
    tests = _vector(test)
    yes_values, no_values = _vector(yes), _vector(no)
    out: list[object] = []
    for index, item in enumerate(tests):
        flag = _logical(item)
        if flag is None:
            raise TemplateError("ifelse(): the test is not interpretable as logical")
        source = yes_values if flag else no_values
        if not source:
            raise TemplateError("replacement has length zero")
        out.append(source[index % len(source)])
    return _simplify(out)


def _is_null(x: object) -> bool:
    return x is None


def _nzchar(x: object) -> object:
    return _simplify([not isinstance(item, str) or item != "" for item in _vector(x)])


def _length(x: object) -> int:
    if x is None:
        return 0
    if isinstance(x, (list, tuple, dict)):
        return len(x)
    return 1


def _html(*args: object, _noWS: object = None) -> HTML:
    return HTML("".join(text for arg in args for text in as_character(arg)))


def _c(*args: object, **named: object) -> object:
    out: list[object] = []
    for item in [*args, *named.values()]:
        out.extend(_vector(item))
    if not out:
        return None
    return _simplify(out)


def _combine_class(*args: object) -> str:
    texts = " ".join(text for arg in args for text in as_character(arg))
    return " ".join(dict.fromkeys(token for token in texts.split(" ") if token))


def _head_content() -> HTML:
    return HTML(DEPS_PLACEHOLDER)


def _evaluate_arguments(
    arguments: Sequence[Argument], env: Env
) -> tuple[list[object], dict[str, object]]:
    positional: list[object] = []
    named: dict[str, object] = {}
    for argument in arguments:
        value = evaluate(argument.value, env)
        if argument.name is None:
            positional.append(value)
        else:
            named[argument.name] = value
    return positional, named


def _local(arguments: Sequence[Argument], env: Env) -> object:
    if len(arguments) != 1 or arguments[0].name not in (None, "expr"):
        raise TemplateError("local() takes one expression in templates")
    return evaluate(arguments[0].value, Env({}, env.view, env))


def _get0(arguments: Sequence[Argument], env: Env) -> object:
    positional, named = _evaluate_arguments(arguments, env)
    names = ["x", "envir", "mode", "inherits", "ifnotfound"]
    values = dict(zip(names, positional, strict=False)) | named
    texts = as_character(values.get("x"))
    if len(texts) != 1:
        raise TemplateError("get0(): `x` must be one name")
    found = _lookup(env, texts[0], function=values.get("mode") == "function")
    return values.get("ifnotfound") if found is _MISSING else found


def _list(arguments: Sequence[Argument], env: Env) -> object:
    positional, named = _evaluate_arguments(arguments, env)
    if positional and named:
        raise TemplateError(
            "list() with names on some elements only is not supported in templates:"
            " name all of them or none"
        )
    if named:
        return named
    return RList(positional)


# Functions that see their arguments unevaluated, or the Env
_SPECIAL_FORMS: tuple[Callable[[Sequence[Argument], Env], object], ...] = (_local, _get0, _list)

BUILTINS: Mapping[str, object] = MappingProxyType(
    {
        "paste": _paste,
        "paste0": _paste0,
        "ifelse": _ifelse,
        "is.null": _is_null,
        "nzchar": _nzchar,
        "length": _length,
        "HTML": _html,
        "get0": _get0,
        "local": _local,
        "c": _c,
        "list": _list,
        "combine_class": _combine_class,
        "headContent": _head_content,
    }
)
