# Renders R's bslib-bare pages into fixtures/r/, for the Python tests that
# compare the two templates (test_dom_parity.py, test_view.py), and R's
# components into fixtures/r/components/ (test_components.py makes the same
# calls in Python).
#
# Run from the repository root after changing either template:
#   Rscript pkg-py/tests/fixtures/make-r-fixtures.R
# It uses the R package at the repository root (pkgload::load_all), not an installed copy.

suppressMessages(pkgload::load_all(".", quiet = TRUE))

root <- normalizePath("inst/builtin-templates/bslib-bare")
out <- "pkg-py/tests/fixtures/r"
dir.create(out, recursive = TRUE, showWarnings = FALSE)

template_settings$set(root_path = root)
# Module pages need the registry that a running dashboard has
init_app(env = globalenv())
# The index page has no shared_id in its query; use a fixed one
options(shidashi.shared_id = "fixturesharedid")

# Non-ASCII characters become numeric character references, so the fixtures
# stay ASCII and parse back to the same text
to_ascii <- function(x) {
  cp <- utf8ToInt(enc2utf8(x))
  chars <- ifelse(cp < 128L, intToUtf8(cp, multiple = TRUE), sprintf("&#%d;", cp))
  paste(chars, collapse = "")
}

write_fixture <- function(html, name) {
  html <- to_ascii(paste(html, collapse = "\n"))
  writeLines(html, file.path(out, name), useBytes = TRUE)
}

ui <- adminlte_ui(root)
pages <- c(
  "index.html" = "/",
  "getstarted.html" = "?module=getstarted&shared_id=fixturesharedid",
  "page500.html" = "?module=page500&shared_id=fixturesharedid",
  "404.html" = "?module=nope&shared_id=fixturesharedid",
  "card.html" = "?module=card&shared_id=fixturesharedid",
  "widgets.html" = "?module=widgets&shared_id=fixturesharedid",
  "demo.html" = "?module=demo&shared_id=fixturesharedid",
  "session_events.html" = "?module=session_events&shared_id=fixturesharedid"
)
for (name in names(pages)) {
  page <- ui(list(QUERY_STRING = pages[[name]]))
  html <- htmltools::renderDocument(page, processDep = shiny::createWebDependency)
  write_fixture(as.character(html), name)
}

sidebar <- adminlte_sidebar(root, shared_id = "fixturesharedid")
write_fixture(htmltools::renderTags(sidebar)$html, "sidebar.html")

invisible(file.copy(file.path(root, "modules.yaml"), file.path(out, "modules.yaml"),
                    overwrite = TRUE))

# Components, with fixed ids (py-shiny ids take letters, digits and "_" only)
components <- list(
  "card" = card(
    title = "Card title", "Body text",
    footer = "Footer text",
    tools = list(
      card_tool(widget = "link", href = "https://github.com/dipterix"),
      card_tool(widget = "collapse")
    ),
    inputId = "card_one",
    class_body = "height-300"
  ),
  "card-resizable" = card(
    title = "Resizable card", "Body text",
    resizable = TRUE, start_collapsed = TRUE,
    class_body = "height-300",
    style_header = c("color: red", "padding: 4px")
  ),
  "card2" = card2(
    title = "Card 2", body_main = "Main body", body_side = "Side body",
    inputId = "card_two"
  ),
  "card-tabset" = card_tabset(
    inputId = "tabset_one", title = "Tabs", names = c("First", "Second"),
    "Tab one", "Tab two", active = "Second",
    tools = card_tool(widget = "link", href = "https://github.com/dipterix")
  ),
  "info-box" = info_box("Message", icon = "cogs", class_icon = "bg-red"),
  "info-box-no-icon" = info_box("No icons", icon = NULL),
  "flip-box" = flip_box(
    front = "Front side", back = "Back side",
    active_on = "click-front", inputId = "flip_one"
  ),
  "accordion" = accordion(
    id = "accordion_one", style_header = "background: #eee",
    accordion_item("Item 1", "Body 1", collapsed = FALSE, itemId = "item_one"),
    accordion_item("Item 2", "Body 2", footer = "Footer 2", itemId = "item_two")
  ),
  "progress" = progressOutput("progress_one", value = 30, size = "sm"),
  "clipboard" = clipboardOutput("clip_one", clip_text = "Copied text"),
  "clipboard-tool" = clipboardOutput(
    "clip_two", clip_text = "Copied text", as_card_tool = TRUE
  ),
  "card-badge" = card_badge("New", class = "bg-success"),
  "card-recalculate-badge" = card_recalculate_badge(),
  "card-tool-flip" = card_tool(widget = "flip"),
  "card-tool-refresh" = card_tool(
    inputId = "refresh_one", widget = "refresh", title = "Refresh"
  ),
  "card-tool-custom" = card_tool(widget = "custom", icon = "cogs", title = "Custom"),
  "flex" = flex_container(
    style = "height: 100px",
    flex_item("A", size = 2),
    flex_item("B", align = "center", class = "x", order = 1)
  )
)
dir.create(file.path(out, "components"), showWarnings = FALSE)
for (name in names(components)) {
  html <- htmltools::renderTags(components[[name]])$html
  write_fixture(html, file.path("components", paste0(name, ".html")))
}
