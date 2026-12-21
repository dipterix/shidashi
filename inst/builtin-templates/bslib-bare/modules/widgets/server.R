library(shiny)
library(shidashi)

server <- function(input, output, session, ...) {

  shidashi::enable_comments(session = session)
  server_notification(input, output, session, ...)
  server_progress(input, output, session, ...)
  server_info_box(input, output, session, ...)
  server_flip_box(input, output, session, ...)
  server_accordion(input, output, session, ...)
  server_new_features(input, output, session, ...)

}
