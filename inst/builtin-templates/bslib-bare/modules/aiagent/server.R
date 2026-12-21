library(shiny)
library(shidashi)

server <- function(input, output, session, ...) {
  shidashi::enable_comments(session = session)
  server_aiagent(input, output, session, ...)
}
