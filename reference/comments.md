# Enable or Manage Shiny-Injected UI Comments

Enables interactive, selection-based commenting and tagging on a Shiny
session (inside a shidashi dashboard module or any standalone Shiny
app). Users can select text or pick any visible widget, table, plot, or
threeBrain WebGL2/WebGPU canvas, click the floating “Comment” button,
enter feedback, and choose or create tags.

Each comment is stored on disk as a self-contained folder under
`modules/{module_id}/comments/comment-{yymmddTHHMMSS}-{rand4}/` (or
`comments/` in standalone apps) containing `context.md`, `content.html`,
`content.md`, `screenshot.png`, visible figure attachments (`figures/`),
visible tables (`tables/`), and `meta.json`. Only lightweight summaries
are kept in memory, and users can edit and re-save comments in the UI at
any time.

## Usage

``` r
enable_comments(
  session = shiny::getDefaultReactiveDomain(),
  tags = character(),
  context = NULL,
  storage_path = NULL,
  store = NULL,
  capture_screenshot = TRUE,
  capture_images = TRUE,
  capture_tables = TRUE,
  allow_element_picker = TRUE,
  exclude_inputs = character(),
  exclude_selectors = character(),
  max_html_chars = 20000L,
  on_comment = NULL,
  inject = "auto"
)

disable_comments(session = shiny::getDefaultReactiveDomain())

get_comments(
  session = shiny::getDefaultReactiveDomain(),
  module_id = NULL,
  tags = NULL,
  status = NULL,
  store = NULL
)

read_comment(id, session = shiny::getDefaultReactiveDomain(), store = NULL)

get_comment_tags(session = shiny::getDefaultReactiveDomain(), store = NULL)

add_comment_tags(
  tags,
  session = shiny::getDefaultReactiveDomain(),
  store = NULL
)
```

## Arguments

- session:

  Shiny session (defaults to
  [`shiny::getDefaultReactiveDomain()`](https://rdrr.io/pkg/shiny/man/domains.html)).

- tags:

  character vector of preset tags shown in the tag selector. Merged with
  any tags already saved on disk.

- context:

  optional module/developer context written into `context.md`. May be a
  character string (Markdown), a named list, or a function
  `function(session)` evaluated inside
  [`shiny::isolate()`](https://rdrr.io/pkg/shiny/man/isolate.html) when
  a comment is created.

- storage_path:

  optional directory path where `comment-*/` folders are saved. Defaults
  to `modules/{module_id}/comments` inside a shidashi module, or
  `comments` in the working directory for standalone Shiny apps.

- store:

  optional
  [`comment_store()`](https://dipterix.org/shidashi/reference/comment_store.md)
  object to reuse directly.

- capture_screenshot:

  logical; capture `screenshot.png` of the selected UI region in the
  browser (including threeBrain WebGPU / WebGL2 canvases). Default
  `TRUE`.

- capture_images:

  logical; save visible figure attachments (canvases, SVGs, plot images)
  into `figures/`. Default `TRUE`.

- capture_tables:

  logical; save visible tables into `tables/*.csv` with Markdown
  previews in `context.md`. Default `TRUE`.

- allow_element_picker:

  logical; enable the element-picker button (Alt+Shift+C) for commenting
  on plots, canvases, and widgets. Default `TRUE`.

- exclude_inputs:

  character vector of Shiny input IDs to omit from recorded input
  snapshots (password inputs and internal `@...@` / `.clientdata_*`
  inputs are always excluded).

- exclude_selectors:

  character vector of CSS selectors where selection commenting is
  disabled.

- max_html_chars:

  integer; maximum HTML characters captured per selection (default
  `20000L`).

- on_comment:

  optional callback `function(record, action, session)` invoked after
  `"add"`, `"update"`, or `"delete"`.

- inject:

  `"auto"`, `TRUE`, or `FALSE`; whether to inject
  [`use_comments()`](https://dipterix.org/shidashi/reference/use_comments.md)
  into `<head>` via
  [`insertUI()`](https://rdrr.io/pkg/shiny/man/insertUI.html). `"auto"`
  injects automatically when running outside a shidashi template.

- module_id, status:

  optional filters for `get_comments()`.

- id:

  character string; comment ID for `read_comment()`.

## Value

`enable_comments` returns the active `shidashi_comment_store` invisibly.
`get_comments` returns a list of lightweight comment summaries
(reactive). `read_comment` loads the full record and file contents from
disk for a single comment ID. `get_comment_tags` returns the character
vector of available tags (reactive).
