library(shiny)
library(shidashi)

server <- function(input, output, session, ...) {
  shidashi::enable_comments(session = session)
  server_mcpsetup(input, output, session, ...)
}
