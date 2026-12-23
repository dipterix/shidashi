# Enable or Manage Shiny-Injected UI Comments

Enables interactive, selection-based commenting and tagging on a Shiny
session (inside a shidashi dashboard module or any standalone Shiny
app). Users can select text or pick any visible widget, table, plot, or
threeBrain WebGL2/WebGPU canvas, click the floating “Comment” button,
enter feedback, and choose or create tags.

Each comment is stored on disk as a self-contained folder under
`comments/comment-{yymmddTHHMMSS}-{rand4}/` at the application root
containing `context.md`, `content.html`, `content.md`, `screenshot.png`,
visible figure attachments (`figures/`), visible tables (`tables/`), and
`meta.json`. Only lightweight summaries are kept in memory, and
screenshots are streamed directly from disk on demand.

Comments are filtered automatically by the
[`digest()`](https://eddelbuettel.github.io/digest/man/digest.html) hash
of `state_key` (defaulting to `digest::digest(list())`), sharing
comments across modules that produce the same state digest (include
`module_id` in `state_key` to isolate per module). The names of named
lists are sorted before hashing, so `list(a = 1, b = 2)` and
`list(b = 2, a = 1)` give the same digest. The value that generated the
digest is saved next to it in `meta.json` as `state_content`: an empty
object when there is no state, and `null` for the wildcard. Passing
`state_key = NA` (or a reactive returning `NA`) acts as a wildcard
filter that shows comments from all digests (useful for summary or
meta-analysis modules). Cross-module comments only allow editing the
comment text and tags (never re-capturing screenshots or inputs).
Comments created during the current application launch (matching the
token created by
[`init_app()`](https://dipterix.org/shidashi/reference/init_app.md))
appear as *Open*; comments from previous launches automatically appear
as *Archived*. To prevent overcrowded UIs, the comments panel and page
overlays show at most `template_settings$get("max_comments", 40L)`
comments by default (set `template_settings$set(max_comments = ...)` to
change, or `Inf` for unlimited).

## Usage

``` r
comments_enabled(
  session = shiny::getDefaultReactiveDomain(),
  module_id = NULL,
  root_path = NULL
)

enable_comments(
  session = shiny::getDefaultReactiveDomain(),
  tags = character(),
  state_key = NULL,
  context = NULL,
  storage_path = NULL,
  store = NULL,
  enabled = comments_enabled(session = session),
  capture_screenshot = TRUE,
  capture_images = TRUE,
  capture_tables = TRUE,
  allow_element_picker = TRUE,
  exclude_inputs = character(),
  exclude_selectors = character(),
  max_html_chars = 20000L,
  on_comment = NULL,
  inject = "auto",
  auto_tags = NULL
)

disable_comments(session = shiny::getDefaultReactiveDomain())

get_comments(
  session = shiny::getDefaultReactiveDomain(),
  module_id = NULL,
  tags = NULL,
  digest = NULL,
  archived = NULL,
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

- module_id:

  optional module ID filter for `get_comments()` or target module for
  `comments_enabled()`. In `get_comments()`, `NULL` (default) or `"all"`
  includes comments from all modules.

- root_path:

  optional project root path for `comments_enabled()`.

- tags:

  character vector of preset tags shown in the tag selector. Merged with
  any tags already saved on disk.

- state_key:

  optional Shiny
  [`reactive()`](https://rdrr.io/pkg/shiny/man/reactive.html) expression
  or function `function()` / `function(session)` returning a state
  object (for example `list(subject = input$subject)`), or `NA`. Its
  value is hashed via
  [`digest()`](https://eddelbuettel.github.io/digest/man/digest.html) to
  scope visible comments to matching application states; the names of
  named lists are sorted first (nested lists included), so the order of
  the names does not matter. Defaults to `NULL`, which uses
  `digest::digest(list())`. Pass `NA` (or return `NA` from a reactive)
  as a wildcard filter that matches comments with any digest.

- context:

  optional module/developer context written into `context.md`. May be a
  character string (Markdown), a named list, or a function
  `function(session)` evaluated inside
  [`shiny::isolate()`](https://rdrr.io/pkg/shiny/man/isolate.html) when
  a comment is created.

- storage_path:

  optional directory path where `comment-*/` folders are saved. When
  `NULL` (default), reads
  `template_settings$get("comment_path", "./comments")`. Relative paths
  are resolved against the shidashi application root (or the working
  directory for standalone Shiny apps); absolute paths are used
  directly.

- store:

  optional
  [`comment_store()`](https://dipterix.org/shidashi/reference/comment_store.md)
  object to reuse directly.

- enabled:

  logical; whether comments are enabled for this session. Defaults to
  `comments_enabled(session = session)`, which honors
  `template_settings$get("enable_comments", TRUE)` and per-module
  `enable_comments: no` overrides in `modules.yaml`. When `FALSE`,
  commenting is disabled on the session without initializing storage or
  observers.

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

- auto_tags:

  optional tags added to every new comment, on top of the ones the
  person chose (for example the subject or project the comment is about,
  so that comments can be filtered by it). A character vector, or a
  function `function()` / `function(session)` returning one, evaluated
  inside
  [`shiny::isolate()`](https://rdrr.io/pkg/shiny/man/isolate.html) when
  a comment is created. Editing a comment never adds them back, so a
  person may remove them.

- digest:

  optional state digest filter for `get_comments()`; defaults to the
  active session's current state digest, or pass `NA` / `"all"` to
  include all digests.

- archived:

  optional logical filter for `get_comments()` (`FALSE` for Open
  comments only, `TRUE` for Archived only, `NULL` for both).

- id:

  character string; comment ID for `read_comment()`.

## Value

`comments_enabled` returns `TRUE` or `FALSE`. `enable_comments` returns
the active `shidashi_comment_store` invisibly (or `NULL` invisibly when
`enabled` is `FALSE`). `get_comments` returns a list of lightweight
comment summaries (reactive). `read_comment` loads the full record and
file contents from disk for a single comment ID. `get_comment_tags`
returns the character vector of available tags (reactive).
