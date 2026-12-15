# Renders R's bslib-bare pages into fixtures/r/, for the Python tests that
# compare the two templates (test_dom_parity.py, test_view.py).
#
# Run from the repository root after changing either template:
#   Rscript pkg-py/tests/fixtures/make-r-fixtures.R
# It uses the R package in pkg-r/ (pkgload::load_all), not an installed copy.

suppressMessages(pkgload::load_all("pkg-r", quiet = TRUE))

root <- normalizePath("pkg-r/inst/builtin-templates/bslib-bare")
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
  "404.html" = "?module=nope&shared_id=fixturesharedid"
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
