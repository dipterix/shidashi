"""Dashboards made of modules for Shiny for Python, with an MCP endpoint.

A port of the `shidashi` R package. A dashboard is a template folder
(``index.html``, ``views/``, ``modules.yaml``, ``modules/<id>/``, ``www/``)
served by ``shidashi.App``; templates are Jinja HTML that see one ``view``
object, and each module is a py-shiny ``module_ui``/``module_server`` pair.
"""

from . import ui
from ._app import App, run_module
from ._template import builtin_template
from ._view import View

__version__ = "0.1.0.dev0"

__all__ = ("App", "View", "builtin_template", "run_module", "ui")
