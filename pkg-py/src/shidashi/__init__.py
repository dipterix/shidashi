"""Dashboards made of modules for Shiny for Python, with an MCP endpoint.

A port of the `shidashi` R package. A dashboard is a template folder
(``index.html``, ``views/``, ``modules.yaml``, ``modules/<id>/``, ``www/``)
served by ``shidashi.App``. Templates are HTML with ``{{ }}`` blocks in R, the
files and the syntax of the R package, whose names resolve on the page's
``shidashi.View``; each module is a py-shiny ``module_ui``/``module_server``
pair.
"""

from . import ui
from ._app import App, effect, run_module
from ._comments import (
    CommentRecord,
    CommentStore,
    CommentSummary,
    add_comment_tags,
    comments_enabled,
    disable_comments,
    enable_comments,
    get_comment_tags,
    get_comments,
    read_comment,
    use_comments,
)
from ._events import (
    SessionEntry,
    current_module,
    fire_event,
    get_event,
    get_theme,
    register_session,
)
from ._notification import clear_notifications, show_notification
from ._ops import (
    ShinyProgress,
    accordion_operate,
    add_class,
    card2_close,
    card2_open,
    card2_toggle,
    card_operate,
    card_tabset_activate,
    card_tabset_insert,
    card_tabset_remove,
    disable_recalculate_badge,
    drawer_close,
    drawer_open,
    drawer_toggle,
    enable_recalculate_badge,
    flip,
    open_url,
    remove_class,
    reset_output,
    set_card_badge,
    shiny_progress,
)
from ._template import builtin_template
from ._view import View
from .ui._clipboard import render_clipboard
from .ui._progress import render_progress

__version__ = "0.1.0.dev0"

__all__ = (
    "App",
    "CommentRecord",
    "CommentStore",
    "CommentSummary",
    "SessionEntry",
    "ShinyProgress",
    "View",
    "accordion_operate",
    "add_class",
    "add_comment_tags",
    "builtin_template",
    "card2_close",
    "card2_open",
    "card2_toggle",
    "card_operate",
    "card_tabset_activate",
    "card_tabset_insert",
    "card_tabset_remove",
    "clear_notifications",
    "comments_enabled",
    "current_module",
    "disable_comments",
    "disable_recalculate_badge",
    "drawer_close",
    "drawer_open",
    "drawer_toggle",
    "effect",
    "enable_comments",
    "enable_recalculate_badge",
    "fire_event",
    "flip",
    "get_comment_tags",
    "get_comments",
    "get_event",
    "get_theme",
    "open_url",
    "read_comment",
    "register_session",
    "remove_class",
    "render_clipboard",
    "render_progress",
    "reset_output",
    "run_module",
    "set_card_badge",
    "shiny_progress",
    "show_notification",
    "ui",
    "use_comments",
)
