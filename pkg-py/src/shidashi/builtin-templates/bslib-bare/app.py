"""The bslib-bare dashboard. Run with `shiny run --reload app.py`."""

from pathlib import Path

from shiny import Inputs, Outputs, Session

import shidashi


class AppView(shidashi.View):
    """Page settings used by index.html and the views (R: R/common.R)."""

    def page_title(self, complete: bool = True) -> str:
        return "Shiny Dashboard Template - bslib" if complete else "ShiDashi"

    def page_logo(self, size: str = "normal") -> str | None:
        return "shidashi/img/icon.png"

    def page_loader(self) -> object:
        return None

    def body_class(self) -> list[str]:
        return ["dark-mode", "shidashi-drawer-no-overlay"]

    def nav_class(self) -> list[str]:
        return ["shidashi-header", "navbar", "navbar-expand"]

    def sidebar_class(self) -> list[str]:
        return ["dark-mode"]


def server(input: Inputs, output: Outputs, session: Session) -> None:
    # Runs the module this page shows (?module=<id>); app-wide logic goes here
    shidashi.run_module(session)


app = shidashi.App(Path(__file__).parent, view=AppView, server=server)
