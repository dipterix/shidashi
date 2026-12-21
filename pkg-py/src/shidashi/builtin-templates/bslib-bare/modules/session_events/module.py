"""Session Events: the session registry, and events within a page and
across the pages of a dashboard window (R: modules/session_events/)."""

from htmltools import TagList
from shiny import Inputs, Outputs, Session, module

import shidashi

from .session_events import (
    server_session_events,
    ui_global_events,
    ui_local_events,
    ui_session_info,
)


@module.ui
def module_ui() -> TagList:
    return TagList(ui_session_info(), ui_local_events(), ui_global_events())


@module.server
def module_server(input: Inputs, output: Outputs, session: Session) -> None:
    shidashi.enable_comments(session=session)
    server_session_events(input, output, session)
