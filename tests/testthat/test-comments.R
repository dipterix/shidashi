# ---- Tests for Shiny-injected UI Commenting & Tagging ----

make_comment_mock_session <- function(ns_id = NULL) {
  session <- shiny::MockShinySession$new()
  sent <- new.env(parent = emptyenv())
  sent$messages <- list()
  session$sendCustomMessage <- function(type, message) {
    sent$messages[[length(sent$messages) + 1L]] <- list(type = type, message = message)
    invisible()
  }
  if (length(ns_id) == 1L && nzchar(ns_id)) {
    scoped <- session$makeScope(ns_id)
    scoped$sendCustomMessage <- session$sendCustomMessage
    return(list(session = scoped, root = session, sent = sent))
  }
  list(session = session, root = session, sent = sent)
}

# 1x1 transparent PNG in base64
TINY_PNG_B64 <- "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=="

test_that("enable_comments sends config, stores self-contained folder on disk, and keeps RAM light", {
  storage_dir <- withr::local_tempdir()
  mock <- make_comment_mock_session("demo")
  mock$root$setInputs(
    `demo-iris_threshold` = 1.25,
    `demo-refresh` = 2L,
    `demo-secret_pw` = "super-secret",
    `demo-ignored_key` = "skip-me",
    `@shidashi_event@` = list(type = "theme.changed"),
    `.clientdata_pixelratio` = 2
  )

  events <- list()
  store <- shiny::withReactiveDomain(mock$session, {
    enable_comments(
      session = mock$session,
      tags = c("bug", "question"),
      context = function(session) {
        sprintf("- Threshold now: `%s`", session$input$iris_threshold)
      },
      storage_path = storage_dir,
      exclude_inputs = "ignored_key",
      on_comment = function(record, action, session) {
        events[[length(events) + 1L]] <<- list(action = action, id = record$id)
      },
      inject = FALSE
    )
  })

  # Initial config message sent with array-wrapped tags & empty comments
  expect_gte(length(mock$sent$messages), 1L)
  cfg <- mock$sent$messages[[1L]]
  expect_identical(cfg$type, "shidashi.comments_config")
  expect_true(cfg$message$enabled)
  expect_identical(unlist(cfg$message$tags), c("bug", "question"))
  expect_length(cfg$message$comments, 0L)

  # Simulate browser submitting a comment with screenshot, figure, table, and covered Shiny elements
  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Threshold cuts off setosa points.",
    tags = list("bug", "New Tag"),
    status = "open",
    selection = list(
      mode = "range",
      text = "Petal.Width threshold 1.25",
      html = "<div><label>Petal.Width threshold</label></div>",
      markdown = "Petal.Width threshold",
      css_selector = "#demo-iris_card .card-body",
      opening_tag = "<div class=\"card-body\">",
      text_quote = list(prefix = "", exact = "Petal.Width threshold", suffix = "")
    ),
    screenshot = list(mime_type = "image/png", data_base64 = TINY_PNG_B64, width = 100, height = 50),
    figures = list(
      list(name = "demo-brain_viewer", tag_name = "canvas", is_threebrain = TRUE,
           mime_type = "image/png", data_base64 = TINY_PNG_B64, width = 400, height = 300)
    ),
    tables = list(
      list(
        name = "demo-sales_table",
        source_selector = "#demo-sales_table table",
        headers = list("Month", "Sales, USD"),
        rows = list(list("Jan", "100"), list("Feb", "200")),
        total_rows = 2L,
        total_cols = 2L
      )
    ),
    shiny_elements = list(
      inputs = list(
        list(dom_id = "demo-iris_threshold", relation = "intersects",
             binding = "shiny.sliderInput", tag_name = "input",
             label = "Petal.Width threshold", css_selector = "#demo-iris_threshold",
             is_password = FALSE),
        list(dom_id = "demo-secret_pw", relation = "intersects",
             binding = "shiny.passwordInput", tag_name = "input",
             label = "Password", css_selector = "#demo-secret_pw",
             is_password = TRUE)
      ),
      outputs = list(
        list(dom_id = "demo-brain_viewer", relation = "contains",
             binding = "threeBrain.threejsBrainOutput", tag_name = "div",
             css_selector = "#demo-brain_viewer", text_preview = "",
             recalculating = FALSE, has_error = FALSE)
      )
    ),
    password_input_ids = list("demo-secret_pw"),
    ui_context = list(url_search = "?module=demo", theme = "dark", card_title = "Iris Card")
  ))
  mock$root$flushReact()

  # Reactive summaries stay lightweight (no inputs / html / base64 in memory)
  summaries <- shiny::isolate(get_comments(session = mock$session))
  expect_length(summaries, 1L)
  s <- summaries[[1L]]
  expect_match(s$id, "^comment-[0-9]{6}T[0-9]{6}-[a-z0-9]{4}$")
  expect_identical(s$comment, "Threshold cuts off setosa points.")
  expect_identical(s$tags, c("bug", "New Tag"))
  expect_true(s$has_screenshot)
  expect_identical(s$figure_count, 1L)
  expect_identical(s$table_count, 1L)
  expect_null(s$inputs)
  expect_null(s$content_html)

  # All self-contained files written to disk
  cdir <- file.path(storage_dir, s$id)
  expect_true(dir.exists(cdir))
  expect_true(file.exists(file.path(cdir, "context.md")))
  expect_true(file.exists(file.path(cdir, "content.html")))
  expect_true(file.exists(file.path(cdir, "content.md")))
  expect_true(file.exists(file.path(cdir, "screenshot.png")))
  expect_true(file.exists(file.path(cdir, "meta.json")))
  expect_true(file.exists(file.path(cdir, "figures", "figure-01-demo-brain_viewer.png")))
  expect_true(file.exists(file.path(cdir, "tables", "table-01-demo-sales_table.csv")))
  expect_true(file.exists(file.path(storage_dir, "tags.json")))

  # Verify CSV quoting and content
  csv_lines <- readLines(file.path(cdir, "tables", "table-01-demo-sales_table.csv"))
  expect_identical(csv_lines[[1L]], 'Month,"Sales, USD"')
  expect_identical(csv_lines[[2L]], "Jan,100")

  # Verify full lazy read_comment()
  rec <- read_comment(s$id, session = mock$session)
  expect_identical(rec$inputs$iris_threshold, 1.25)
  expect_identical(rec$inputs$refresh, 2L)
  # Passwords, exclude_inputs, internal @... and .clientdata_* must be excluded
  expect_false("secret_pw" %in% names(rec$inputs))
  expect_false("ignored_key" %in% names(rec$inputs))
  expect_false("@shidashi_event@" %in% names(rec$inputs))
  expect_false(".clientdata_pixelratio" %in% names(rec$inputs))

  # Covered inputs unprefixed & enriched; password redacted
  expect_identical(rec$shiny_elements$inputs[[1L]]$input_id, "iris_threshold")
  expect_identical(rec$shiny_elements$inputs[[1L]]$value, 1.25)
  expect_identical(rec$shiny_elements$inputs[[2L]]$value, "[redacted]")
  expect_identical(rec$shiny_elements$outputs[[1L]]$output_id, "brain_viewer")

  # context.md includes user comment, developer context, screenshot, figure, table, and inputs
  expect_match(rec$context_md, "Threshold cuts off setosa points\\.")
  expect_match(rec$context_md, "Threshold now: `1\\.25`")
  expect_match(rec$context_md, "!\\[Selection screenshot\\]\\(screenshot\\.png\\)")
  expect_match(rec$context_md, "figure-01-demo-brain_viewer\\.png")
  expect_match(rec$context_md, "table-01-demo-sales_table\\.csv")
  expect_match(rec$context_md, '"iris_threshold": 1\\.25')

  # Tag catalog persisted & merged with new user-created tag
  tags <- shiny::isolate(get_comment_tags(session = mock$session))
  expect_identical(tags, c("bug", "question", "New Tag"))

  # Callback fired
  expect_length(events, 1L)
  expect_identical(events[[1L]]$action, "add")
})

test_that("editing and re-saving a comment updates meta.json & context.md while preserving snapshot", {
  storage_dir <- withr::local_tempdir()
  mock <- make_comment_mock_session("demo")
  mock$root$setInputs(`demo-x` = 42)

  shiny::withReactiveDomain(mock$session, {
    enable_comments(
      session = mock$session,
      tags = "bug",
      context = "Static developer context line",
      storage_path = storage_dir,
      inject = FALSE
    )
  })

  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Initial note",
    tags = list("bug"),
    status = "open",
    selection = list(mode = "element", text = "Hello", html = "<p>Hello</p>",
                     markdown = "Hello", css_selector = "#demo-p"),
    screenshot = list(mime_type = "image/png", data_base64 = TINY_PNG_B64),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock$root$flushReact()

  s1 <- shiny::isolate(get_comments(session = mock$session))[[1L]]
  shot_bytes_before <- readBin(file.path(storage_dir, s1$id, "screenshot.png"), "raw", n = 1000)

  # Change input later — editing the comment must preserve the original snapshot (x = 42)
  mock$root$setInputs(`demo-x` = 999)
  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "update",
    id = s1$id,
    comment = "Edited note with extra detail",
    tags = list("bug", "follow-up"),
    status = "resolved"
  ))
  mock$root$flushReact()

  s2 <- shiny::isolate(get_comments(session = mock$session))[[1L]]
  expect_identical(s2$comment, "Edited note with extra detail")
  expect_identical(s2$tags, c("bug", "follow-up"))
  expect_identical(s2$status, "resolved")

  rec <- read_comment(s1$id, session = mock$session)
  expect_equal(rec$inputs$x, 42)
  expect_identical(rec$developer_context, "Static developer context line")
  expect_match(rec$context_md, "Edited note with extra detail")
  expect_match(rec$context_md, "`follow-up`")
  expect_match(rec$context_md, "Static developer context line")
  expect_identical(
    readBin(file.path(storage_dir, s1$id, "screenshot.png"), "raw", n = 1000),
    shot_bytes_before
  )

  # Reloading a fresh comment_store from the same directory recovers edited comment & tags
  store2 <- comment_store(storage_dir)
  reloaded <- store2$list_summaries()
  expect_length(reloaded, 1L)
  expect_identical(reloaded[[1L]]$comment, "Edited note with extra detail")
  expect_identical(reloaded[[1L]]$status, "resolved")
  expect_true("follow-up" %in% store2$tags)
})

test_that("deleting a comment removes its folder and invalid IDs are rejected", {
  storage_dir <- withr::local_tempdir()
  mock <- make_comment_mock_session()

  store <- shiny::withReactiveDomain(mock$session, {
    enable_comments(session = mock$session, storage_path = storage_dir, inject = FALSE)
  })

  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Temp comment",
    tags = list(),
    selection = list(mode = "range", text = "Hi", html = "<b>Hi</b>", markdown = "**Hi**"),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock$root$flushReact()

  s <- shiny::isolate(get_comments(session = mock$session))[[1L]]
  expect_true(dir.exists(file.path(storage_dir, s$id)))

  # Path traversal IDs rejected
  expect_error(store$delete("../outside"), "Invalid comment ID")
  expect_error(store$update("not-a-valid-id", comment = "x"), "Invalid comment ID")
  expect_error(store$read("comment-../../etc"), "Invalid comment ID")

  # Valid delete removes directory and clears summary
  mock$root$setInputs(`@shidashi_comment_action@` = list(action = "delete", id = s$id))
  mock$root$flushReact()

  expect_false(dir.exists(file.path(storage_dir, s$id)))
  expect_length(shiny::isolate(get_comments(session = mock$session)), 0L)
})

test_that("disable_comments, add_comment_tags, ready re-sync, and use_comments work", {
  storage_dir <- withr::local_tempdir()
  mock <- make_comment_mock_session()

  shiny::withReactiveDomain(mock$session, {
    enable_comments(session = mock$session, tags = "alpha", storage_path = storage_dir, inject = FALSE)
    add_comment_tags(c("beta", "ALPHA"), session = mock$session)
  })
  expect_identical(shiny::isolate(get_comment_tags(session = mock$session)), c("alpha", "beta"))

  # Browser ready signal triggers config re-push
  n_before <- length(mock$sent$messages)
  mock$root$setInputs(`@shidashi_comments_ready@` = list(timestamp = 12345))
  mock$root$flushReact()
  expect_gt(length(mock$sent$messages), n_before)
  expect_identical(mock$sent$messages[[length(mock$sent$messages)]]$type, "shidashi.comments_config")

  # disable_comments pushes enabled = FALSE
  disable_comments(session = mock$session)
  last <- mock$sent$messages[[length(mock$sent$messages)]]
  expect_identical(last$type, "shidashi.comments_config")
  expect_false(last$message$enabled)

  # use_comments returns htmlDependency pointing to compiled standalone assets
  dep <- use_comments()
  expect_s3_class(dep, "html_dependency")
  expect_true(file.exists(file.path(dep$src$file, dep$script)))
  expect_true(file.exists(file.path(dep$src$file, dep$stylesheet)))
})

test_that("render(..., enable_comments = TRUE/FALSE) configures and auto-enables comments on modules", {
  root <- withr::local_tempdir()
  dir.create(file.path(root, "modules", "alpha"), recursive = TRUE)
  writeLines(
    c("modules:", "  alpha:", "    label: Alpha"),
    file.path(root, "modules.yaml")
  )
  writeLines("<div>Alpha</div>", file.path(root, "modules", "alpha", "module-ui.html"))
  writeLines(
    "server <- function(input, output, session, ...) { invisible() }",
    file.path(root, "modules", "alpha", "server.R")
  )
  writeLines("server <- function(input, output, session) {}", file.path(root, "server.R"))

  old_root <- template_settings$get("root_path", NULL)
  old_ec <- template_settings$get("enable_comments", FALSE)
  old_globals <- get_shidashi_globals()
  on.exit({
    template_settings$set(root_path = old_root, enable_comments = old_ec)
    set_shidashi_globals(old_globals)
  }, add = TRUE)

  app_env <- new.env(parent = emptyenv())
  init_app(env = app_env)

  # Mock shiny::runApp / register_mcp_route / setup_mcp_proxy so render() does not start a server
  local_mocked_bindings(
    setup_mcp_proxy = function(...) invisible(NULL),
    register_mcp_route = function(app, ...) app
  )
  testthat::local_mocked_bindings(
    shinyAppDir = function(appDir, ...) list(appDir = appDir),
    runApp = function(...) invisible(NULL),
    .package = "shiny"
  )

  # 1. render(..., enable_comments = FALSE) — default does not auto-enable
  render(root_path = root, as_job = FALSE, launch_browser = FALSE, enable_comments = FALSE)
  expect_false(isTRUE(template_settings$get("enable_comments", FALSE)))
  ui_lines_off <- readLines(file.path(root, "ui.R"))
  expect_match(paste(ui_lines_off, collapse = "\n"), '"enable_comments" = FALSE', fixed = TRUE)

  res_off <- load_module(root_path = root, request = list(QUERY_STRING = "?module=alpha"))
  mock_off <- make_comment_mock_session("alpha")
  shiny::withReactiveDomain(mock_off$session, {
    res_off$module$server(mock_off$session$input, mock_off$session$output, mock_off$session)
  })
  msg_types_off <- vapply(mock_off$sent$messages, `[[`, "", "type")
  expect_false("shidashi.comments_config" %in% msg_types_off)

  # 2. render(..., enable_comments = TRUE) — writes ui.R & auto-enables comments in modules
  render(root_path = root, as_job = FALSE, launch_browser = FALSE, enable_comments = TRUE)
  expect_true(isTRUE(template_settings$get("enable_comments", FALSE)))
  ui_lines_on <- readLines(file.path(root, "ui.R"))
  expect_match(paste(ui_lines_on, collapse = "\n"), '"enable_comments" = TRUE', fixed = TRUE)

  res_on <- load_module(root_path = root, request = list(QUERY_STRING = "?module=alpha"))
  mock_on <- make_comment_mock_session("alpha")
  shiny::withReactiveDomain(mock_on$session, {
    res_on$module$server(mock_on$session$input, mock_on$session$output, mock_on$session)
  })
  cfg_msgs <- Filter(function(m) identical(m$type, "shidashi.comments_config"), mock_on$sent$messages)
  expect_gte(length(cfg_msgs), 1L)
  expect_true(isTRUE(cfg_msgs[[length(cfg_msgs)]]$message$enabled))

  # Default storage path resolves inside modules/alpha/comments
  st <- get_session_comment_store(mock_on$session)
  expect_identical(
    normalizePath(st$path, winslash = "/", mustWork = FALSE),
    file.path(normalizePath(root, winslash = "/", mustWork = TRUE), "modules", "alpha", "comments")
  )
})
