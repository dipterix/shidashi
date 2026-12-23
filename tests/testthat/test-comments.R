# ---- Tests for Shiny-injected UI Commenting & Tagging (v2) ----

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
# Second distinct 1x1 PNG in base64 (white pixel)
WHITE_PNG_B64 <- "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR42mP8//8/AAX+Av7czFnnAAAAAElFTkSuQmCC"

test_that("enable_comments sends config, stores self-contained folder on disk, and keeps RAM light", {
  storage_dir <- withr::local_tempdir()
  old_user <- template_settings$get("username", NULL)
  on.exit(template_settings$set(username = old_user), add = TRUE)
  template_settings$set(username = "alice")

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

  # Initial config message sent with author, default digest(list()), tags & empty comments
  expect_gte(length(mock$sent$messages), 1L)
  cfg <- mock$sent$messages[[1L]]
  expect_identical(cfg$type, "shidashi.comments_config")
  expect_true(cfg$message$enabled)
  expect_identical(cfg$message$author, "alice")
  expect_identical(cfg$message$digest, digest::digest(list()))
  expect_identical(unlist(cfg$message$tags), c("bug", "question"))
  expect_length(cfg$message$comments, 0L)

  # Simulate browser submitting a comment with screenshot, figure, table, and covered Shiny elements
  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Threshold cuts off setosa points.",
    tags = list("bug", "New Tag"),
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
  expect_identical(s$author, "alice")
  expect_identical(s$module_id, "demo")
  expect_identical(s$digest, digest::digest(list()))
  expect_false(isTRUE(s$archived))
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
  expect_identical(rec$author, "alice")
  expect_identical(rec$digest, digest::digest(list()))
  # No state key: `state_content` is saved as an empty JSON object
  expect_identical(rec$state_content, structure(list(), names = character(0)))
  expect_match(
    paste(readLines(file.path(s$path, "meta.json"), warn = FALSE), collapse = "\n"),
    "\"state_content\": {}",
    fixed = TRUE
  )
  expect_identical(rec$module_id, "demo")
  expect_identical(rec$inputs$iris_threshold, 1.25)
  expect_identical(rec$inputs$refresh, 2L)
  # Passwords, exclude_inputs, internal @... and .clientdata_* must be excluded
  expect_false("secret_pw" %in% names(rec$inputs))
  expect_false("ignored_key" %in% names(rec$inputs))
  expect_false("@shidashi_event@" %in% names(rec$inputs))
  expect_false(".clientdata_pixelratio" %in% names(rec$inputs))

  # context.md includes author, digest, user comment, developer context, screenshot, figure, table, and inputs
  expect_match(rec$context_md, "\\*\\*Author:\\*\\* alice")
  expect_match(rec$context_md, digest::digest(list()), fixed = TRUE)
  expect_match(rec$context_md, "Threshold cuts off setosa points\\.")
  expect_match(rec$context_md, "Threshold now: `1\\.25`")
  expect_match(rec$context_md, "!\\[Selection screenshot\\]\\(screenshot\\.png\\)")
  expect_match(rec$context_md, "figure-01-demo-brain_viewer\\.png")
  expect_match(rec$context_md, "table-01-demo-sales_table\\.csv")
  expect_match(rec$context_md, '"iris_threshold": 1\\.25')

  # Disk-streamed screenshot HTTP handler validates IDs & serves exact PNG bytes
  res_ok <- comment_screenshot_http_handler(store, list(QUERY_STRING = paste0("?id=", s$id)))
  expect_identical(res_ok$status, 200L)
  expect_identical(res_ok$content_type, "image/png")
  expect_identical(res_ok$content, jsonlite::base64_dec(TINY_PNG_B64))

  res_bad <- comment_screenshot_http_handler(store, list(QUERY_STRING = "?id=../etc/passwd"))
  expect_identical(res_bad$status, 400L)

  res_missing <- comment_screenshot_http_handler(store, list(QUERY_STRING = "?id=comment-261221T000000-zzzz"))
  expect_identical(res_missing$status, 404L)

  # Tag catalog persisted & merged with new user-created tag
  tags <- shiny::isolate(get_comment_tags(session = mock$session))
  expect_identical(tags, c("bug", "question", "New Tag"))

  # Callback fired
  expect_length(events, 1L)
  expect_identical(events[[1L]]$action, "add")
})

test_that("reactive state_key digest filters comments and init_app() auto-archives across launches", {
  storage_dir <- withr::local_tempdir()
  old_globals <- get_shidashi_globals()
  on.exit(set_shidashi_globals(old_globals), add = TRUE)

  # Launch 1
  env1 <- new.env(parent = emptyenv())
  init_app(env = env1)
  tok1 <- globals_get_app_session_token()
  expect_true(is.character(tok1) && nzchar(tok1))

  mock1 <- make_comment_mock_session("demo")
  mock1$root$setInputs(`demo-subject` = "sub-01", `demo-x` = 10)

  shiny::withReactiveDomain(mock1$session, {
    subject_key <- shiny::reactive(list(subject = mock1$session$input$subject))
    enable_comments(
      session = mock1$session,
      state_key = subject_key,
      storage_path = storage_dir,
      inject = FALSE
    )
  })
  mock1$root$flushReact()

  # Add comment1 under sub-01
  mock1$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Observation on sub-01",
    tags = list("sub01"),
    selection = list(mode = "element", text = "Plot A", html = "<div>Plot A</div>",
                     markdown = "Plot A", css_selector = "#demo-plot"),
    screenshot = list(mime_type = "image/png", data_base64 = TINY_PNG_B64),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock1$root$flushReact()

  d1 <- digest::digest(list(subject = "sub-01"))
  d2 <- digest::digest(list(subject = "sub-02"))

  c_sub1 <- shiny::isolate(get_comments(session = mock1$session))
  expect_length(c_sub1, 1L)
  expect_identical(c_sub1[[1L]]$digest, d1)
  expect_false(isTRUE(c_sub1[[1L]]$archived))
  c1_id <- c_sub1[[1L]]$id

  # The content that generated the digest is saved next to it in meta.json
  expect_identical(
    read_comment(c1_id, session = mock1$session)$state_content,
    list(subject = "sub-01")
  )

  # The order of names (nested lists included) does not change the digest or
  # the saved content; keys that are already sorted keep the plain digest
  key_ab <- compute_comment_digest(list(a = 1, b = list(d = "x", c = 2)))
  key_ba <- compute_comment_digest(list(b = list(c = 2, d = "x"), a = 1))
  expect_identical(key_ab$digest, key_ba$digest)
  expect_identical(key_ab$digest, digest::digest(list(a = 1, b = list(c = 2, d = "x"))))
  expect_identical(key_ba$content, list(a = 1, b = list(c = 2, d = "x")))
  expect_false(identical(
    compute_comment_digest(list(a = 1, b = 2))$digest,
    compute_comment_digest(list(a = 2, b = 1))$digest
  ))
  # Unnamed lists keep their order: position is content
  expect_false(identical(
    compute_comment_digest(list(1, 2))$digest,
    compute_comment_digest(list(2, 1))$digest
  ))
  # A state key that is not a list is saved as it is
  expect_identical(compute_comment_digest("sub-01")$digest, digest::digest("sub-01"))
  expect_identical(compute_comment_digest("sub-01")$content, "sub-01")

  # Switch reactive input to sub-02 -> comment1 must disappear immediately
  mock1$root$setInputs(`demo-subject` = "sub-02", `demo-x` = 20)
  mock1$root$flushReact()
  expect_length(shiny::isolate(get_comments(session = mock1$session)), 0L)
  last_sync <- mock1$sent$messages[[length(mock1$sent$messages)]]
  expect_identical(last_sync$type, "shidashi.comments_sync")
  expect_identical(last_sync$message$digest, d2)
  expect_length(last_sync$message$comments, 0L)

  # Add comment2 under sub-02
  mock1$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Observation on sub-02",
    tags = list("sub02"),
    selection = list(mode = "element", text = "Plot A", html = "<div>Plot A</div>",
                     markdown = "Plot A", css_selector = "#demo-plot"),
    screenshot = list(mime_type = "image/png", data_base64 = TINY_PNG_B64),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock1$root$flushReact()
  expect_length(shiny::isolate(get_comments(session = mock1$session)), 1L)
  expect_identical(shiny::isolate(get_comments(session = mock1$session))[[1L]]$comment, "Observation on sub-02")

  # Switch back to sub-01 -> comment1 returns, comment2 hidden
  mock1$root$setInputs(`demo-subject` = "sub-01")
  mock1$root$flushReact()
  back <- shiny::isolate(get_comments(session = mock1$session))
  expect_length(back, 1L)
  expect_identical(back[[1L]]$id, c1_id)

  # Another module ("other") with same digest DOES see demo's comment (pipeline sharing),
  # and cross-module edits update comment text & tags only (preserving original snapshot)
  mock_other <- make_comment_mock_session("other")
  mock_other$root$setInputs(`other-subject` = "sub-01", `other-x` = 777)
  shiny::withReactiveDomain(mock_other$session, {
    enable_comments(
      session = mock_other$session,
      state_key = shiny::reactive(list(subject = mock_other$session$input$subject)),
      storage_path = storage_dir,
      inject = FALSE
    )
  })
  mock_other$root$flushReact()
  other_seen <- shiny::isolate(get_comments(session = mock_other$session))
  expect_length(other_seen, 1L)
  expect_identical(other_seen[[1L]]$id, c1_id)
  expect_identical(other_seen[[1L]]$module_id, "demo")

  shot_before_cross <- readBin(file.path(storage_dir, c1_id, "screenshot.png"), "raw", n = 1000)
  mock_other$root$setInputs(`@shidashi_comment_action@` = list(
    action = "update",
    id = c1_id,
    comment = "Cross-module edit",
    tags = list("sub01", "cross-module"),
    refresh_snapshot = TRUE,
    screenshot = list(mime_type = "image/png", data_base64 = WHITE_PNG_B64),
    selection = list(mode = "element", text = "Other", html = "<div>Other</div>", markdown = "Other"),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock_other$root$flushReact()
  rec_cross <- read_comment(c1_id, session = mock_other$session)
  expect_identical(rec_cross$comment, "Cross-module edit")
  expect_identical(unlist(rec_cross$tags), c("sub01", "cross-module"))
  expect_equal(rec_cross$inputs$x, 10)
  expect_identical(
    readBin(file.path(storage_dir, c1_id, "screenshot.png"), "raw", n = 1000),
    shot_before_cross
  )

  # Launch 2: fresh init_app() -> new app_session_token; run 1 comments become Archived!
  env2 <- new.env(parent = emptyenv())
  init_app(env = env2)
  tok2 <- globals_get_app_session_token()
  expect_false(identical(tok1, tok2))

  mock2 <- make_comment_mock_session("demo")
  mock2$root$setInputs(`demo-subject` = "sub-01", `demo-x` = 999)
  shiny::withReactiveDomain(mock2$session, {
    enable_comments(
      session = mock2$session,
      state_key = shiny::reactive(list(subject = mock2$session$input$subject)),
      storage_path = storage_dir,
      inject = FALSE
    )
  })
  mock2$root$flushReact()

  # For sub-01: comment1 is visible and Archived; comment2 (sub-02) is hidden regardless!
  run2_all <- shiny::isolate(get_comments(session = mock2$session))
  expect_length(run2_all, 1L)
  expect_identical(run2_all[[1L]]$id, c1_id)
  expect_true(isTRUE(run2_all[[1L]]$archived))
  expect_length(shiny::isolate(get_comments(session = mock2$session, archived = FALSE)), 0L)
  expect_length(shiny::isolate(get_comments(session = mock2$session, archived = TRUE)), 1L)
  expect_length(shiny::isolate(get_comments(session = mock2$session, digest = "all")), 2L)

  # Editing an Archived comment MUST NOT overwrite its screenshot or inputs even if refresh_snapshot=TRUE
  shot_before <- readBin(file.path(storage_dir, c1_id, "screenshot.png"), "raw", n = 1000)
  mock2$root$setInputs(`@shidashi_comment_action@` = list(
    action = "update",
    id = c1_id,
    comment = "Updated archived interpretation",
    tags = list("sub01", "reviewed"),
    refresh_snapshot = TRUE,
    screenshot = list(mime_type = "image/png", data_base64 = WHITE_PNG_B64),
    selection = list(mode = "element", text = "Changed", html = "<div>Changed</div>", markdown = "Changed"),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock2$root$flushReact()

  rec_arch <- read_comment(c1_id, session = mock2$session)
  expect_identical(rec_arch$comment, "Updated archived interpretation")
  expect_identical(unlist(rec_arch$tags), c("sub01", "reviewed"))
  expect_equal(rec_arch$inputs$x, 10)
  expect_identical(
    readBin(file.path(storage_dir, c1_id, "screenshot.png"), "raw", n = 1000),
    shot_before
  )
})

test_that("editing an Open comment preserves snapshot by default and refreshes when refresh_snapshot = TRUE", {
  storage_dir <- withr::local_tempdir()
  old_globals <- get_shidashi_globals()
  on.exit(set_shidashi_globals(old_globals), add = TRUE)
  app_env <- new.env(parent = emptyenv())
  init_app(env = app_env)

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
    selection = list(mode = "element", text = "Hello", html = "<p>Hello</p>",
                     markdown = "Hello", css_selector = "#demo-p"),
    screenshot = list(mime_type = "image/png", data_base64 = TINY_PNG_B64),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock$root$flushReact()

  s1 <- shiny::isolate(get_comments(session = mock$session))[[1L]]
  shot_tiny <- readBin(file.path(storage_dir, s1$id, "screenshot.png"), "raw", n = 1000)

  # 1. Default edit (refresh_snapshot = FALSE): preserves original snapshot (x = 42, TINY_PNG)
  mock$root$setInputs(`demo-x` = 999)
  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "update",
    id = s1$id,
    comment = "Edited note without refresh",
    tags = list("bug", "follow-up"),
    refresh_snapshot = FALSE
  ))
  mock$root$flushReact()

  rec1 <- read_comment(s1$id, session = mock$session)
  expect_identical(rec1$comment, "Edited note without refresh")
  expect_equal(rec1$inputs$x, 42)
  expect_identical(readBin(file.path(storage_dir, s1$id, "screenshot.png"), "raw", n = 1000), shot_tiny)

  # 2. Open edit with refresh_snapshot = TRUE: updates screenshot & inputs while keeping id & anchor
  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "update",
    id = s1$id,
    comment = "Edited note with refresh",
    tags = list("bug", "refreshed"),
    refresh_snapshot = TRUE,
    selection = list(mode = "element", text = "Updated", html = "<p>Updated</p>",
                     markdown = "Updated", css_selector = "#demo-p"),
    screenshot = list(mime_type = "image/png", data_base64 = WHITE_PNG_B64),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock$root$flushReact()

  rec2 <- read_comment(s1$id, session = mock$session)
  expect_identical(rec2$comment, "Edited note with refresh")
  expect_equal(rec2$inputs$x, 999)
  expect_identical(rec2$anchor$css_selector, "#demo-p")
  expect_identical(
    readBin(file.path(storage_dir, s1$id, "screenshot.png"), "raw", n = 1000),
    jsonlite::base64_dec(WHITE_PNG_B64)
  )

  # Reloading a fresh comment_store from disk recovers edited comment & tags
  store2 <- comment_store(storage_dir)
  reloaded <- store2$list_summaries()
  expect_length(reloaded, 1L)
  expect_identical(reloaded[[1L]]$comment, "Edited note with refresh")
  expect_true("refreshed" %in% store2$tags)
})

test_that("registered-only filtering keeps registered I/O with labels while All Shiny Inputs keeps all non-internal inputs", {
  storage_dir <- withr::local_tempdir()
  old_globals <- get_shidashi_globals()
  on.exit(set_shidashi_globals(old_globals), add = TRUE)
  app_env <- new.env(parent = emptyenv())
  init_app(env = app_env)

  # Register one input and one output in module "demo"
  in_specs <- globals_get_module_input_specs("demo")
  out_specs <- globals_get_module_output_specs("demo")
  in_specs$set("iris_threshold", data.frame(
    inputId = "iris_threshold",
    description = "Threshold Petal.Width for scatter plot. Extra details.",
    type = "sliderInput",
    update = "shiny::updateSliderInput",
    writable = TRUE,
    hint = "no_hint",
    stringsAsFactors = FALSE
  ))
  out_specs$set("iris_plot", data.frame(
    outputId = "iris_plot",
    description = "Scatter plot of iris flowers. Shows species clusters.",
    type = "renderPlot",
    stringsAsFactors = FALSE
  ))

  mock <- make_comment_mock_session("demo")
  mock$root$setInputs(`demo-iris_threshold` = 1.5, `demo-unregistered_slider` = 77)

  shiny::withReactiveDomain(mock$session, {
    enable_comments(session = mock$session, storage_path = storage_dir, inject = FALSE)
  })

  # Config advertises has_registry = TRUE and DOM-ID -> tooltip maps
  cfg <- mock$sent$messages[[1L]]$message
  expect_true(isTRUE(cfg$has_registry))
  expect_true("demo-iris_threshold" %in% names(cfg$registered_inputs))
  expect_true("demo-iris_plot" %in% names(cfg$registered_outputs))

  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Check registered elements only",
    tags = list(),
    selection = list(mode = "element", text = "Card", html = "<div>Card</div>", markdown = "Card"),
    shiny_elements = list(
      inputs = list(
        list(dom_id = "demo-iris_threshold", label = "Threshold by Petal.Width",
             binding = "shiny.sliderInput", tag_name = "input"),
        list(dom_id = "demo-unregistered_slider", label = "Internal Slider",
             binding = "shiny.sliderInput", tag_name = "input")
      ),
      outputs = list(
        list(dom_id = "demo-iris_plot", binding = "shiny.plotOutput", tag_name = "div"),
        list(dom_id = "demo-unregistered_table", binding = "shiny.tableOutput", tag_name = "div")
      )
    )
  ))
  mock$root$flushReact()

  s <- shiny::isolate(get_comments(session = mock$session))[[1L]]
  expect_identical(s$covered_input_ids, "iris_threshold")
  expect_identical(s$covered_input_labels, "Threshold by Petal.Width")
  expect_identical(s$covered_output_ids, "iris_plot")
  expect_identical(s$covered_output_labels, "Scatter plot of iris flowers.")

  # Wire payload sends labels (not raw IDs)
  last_sync <- mock$sent$messages[[length(mock$sent$messages)]]$message
  wire_item <- last_sync$comments[[1L]]
  expect_identical(unlist(wire_item$covered_input_labels), "Threshold by Petal.Width")
  expect_identical(unlist(wire_item$covered_output_labels), "Scatter plot of iris flowers.")

  # Full record: Covered Shiny Elements only has registered I/O, while All Shiny Inputs retains unregistered_slider
  rec <- read_comment(s$id, session = mock$session)
  expect_length(rec$shiny_elements$inputs, 1L)
  expect_identical(rec$shiny_elements$inputs[[1L]]$input_id, "iris_threshold")
  expect_length(rec$shiny_elements$outputs, 1L)
  expect_identical(rec$shiny_elements$outputs[[1L]]$output_id, "iris_plot")
  expect_equal(rec$inputs$iris_threshold, 1.5)
  expect_equal(rec$inputs$unregistered_slider, 77)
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
  new_types <- vapply(
    mock$sent$messages[seq.int(n_before + 1L, length(mock$sent$messages))],
    `[[`, "", "type"
  )
  expect_true("shidashi.comments_config" %in% new_types)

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

test_that("comments_enabled() honors template_settings and modules.yaml, and enable_comments() respects enabled", {
  root <- withr::local_tempdir()
  dir.create(file.path(root, "modules", "alpha"), recursive = TRUE)
  dir.create(file.path(root, "modules", "beta"), recursive = TRUE)
  dir.create(file.path(root, "modules", "gamma"), recursive = TRUE)
  writeLines(
    c(
      "modules:",
      "  alpha:",
      "    label: Alpha",
      "  beta:",
      "    label: Beta",
      "    enable_comments: no",
      "  gamma:",
      "    label: Gamma"
    ),
    file.path(root, "modules.yaml")
  )
  for (m in c("alpha", "beta", "gamma")) {
    writeLines(sprintf("<div>%s</div>", m), file.path(root, "modules", m, "module-ui.html"))
  }
  # alpha and beta call enable_comments(); gamma does not
  writeLines(
    "server <- function(input, output, session, ...) { shidashi::enable_comments(session = session) }",
    file.path(root, "modules", "alpha", "server.R")
  )
  writeLines(
    "server <- function(input, output, session, ...) { shidashi::enable_comments(session = session) }",
    file.path(root, "modules", "beta", "server.R")
  )
  writeLines(
    "server <- function(input, output, session, ...) { invisible() }",
    file.path(root, "modules", "gamma", "server.R")
  )
  writeLines("server <- function(input, output, session) {}", file.path(root, "server.R"))

  old_root <- template_settings$get("root_path", NULL)
  old_ec <- template_settings$get("enable_comments", NULL)
  old_globals <- get_shidashi_globals()
  on.exit({
    template_settings$set(root_path = old_root, enable_comments = old_ec)
    set_shidashi_globals(old_globals)
  }, add = TRUE)

  app_env <- new.env(parent = emptyenv())
  init_app(env = app_env)
  template_settings$set(root_path = root, enable_comments = NULL)

  # render() does not accept enable_comments
  expect_false("enable_comments" %in% names(formals(render)))

  # modules.yaml enable_comments key does not leak into module URLs
  mi <- module_info(root_path = root)
  expect_false(grepl("enable_comments", mi$url[mi$id == "beta"], fixed = TRUE))

  # Default: enabled unless disabled in modules.yaml
  expect_true(comments_enabled(module_id = "alpha", root_path = root))
  expect_false(comments_enabled(module_id = "beta", root_path = root))
  expect_true(comments_enabled(module_id = "gamma", root_path = root))

  # gamma does not call enable_comments() -> load_module() does NOT auto-enable
  res_gamma <- load_module(root_path = root, request = list(QUERY_STRING = "?module=gamma"))
  mock_gamma <- make_comment_mock_session("gamma")
  shiny::withReactiveDomain(mock_gamma$session, {
    res_gamma$module$server(mock_gamma$session$input, mock_gamma$session$output, mock_gamma$session)
  })
  msg_types_gamma <- vapply(mock_gamma$sent$messages, `[[`, "", "type")
  expect_false("shidashi.comments_config" %in% msg_types_gamma)
  expect_null(get_session_comment_store(mock_gamma$session))

  # alpha calls enable_comments() -> enabled in <root>/comments
  res_alpha <- load_module(root_path = root, request = list(QUERY_STRING = "?module=alpha"))
  mock_alpha <- make_comment_mock_session("alpha")
  shiny::withReactiveDomain(mock_alpha$session, {
    res_alpha$module$server(mock_alpha$session$input, mock_alpha$session$output, mock_alpha$session)
  })
  cfg_alpha <- Filter(function(m) identical(m$type, "shidashi.comments_config"), mock_alpha$sent$messages)
  expect_gte(length(cfg_alpha), 1L)
  expect_true(isTRUE(cfg_alpha[[length(cfg_alpha)]]$message$enabled))
  st <- get_session_comment_store(mock_alpha$session)
  expect_identical(
    normalizePath(st$path, winslash = "/", mustWork = FALSE),
    file.path(normalizePath(root, winslash = "/", mustWork = TRUE), "comments")
  )

  # beta has enable_comments: no in modules.yaml -> enable_comments() disables automatically
  res_beta <- load_module(root_path = root, request = list(QUERY_STRING = "?module=beta"))
  mock_beta <- make_comment_mock_session("beta")
  shiny::withReactiveDomain(mock_beta$session, {
    res_beta$module$server(mock_beta$session$input, mock_beta$session$output, mock_beta$session)
  })
  cfg_beta <- Filter(function(m) identical(m$type, "shidashi.comments_config"), mock_beta$sent$messages)
  expect_gte(length(cfg_beta), 1L)
  expect_false(isTRUE(cfg_beta[[length(cfg_beta)]]$message$enabled))
  expect_null(get_session_comment_store(mock_beta$session))

  # App-level template_settings$set(enable_comments = FALSE) disables all modules
  template_settings$set(enable_comments = FALSE)
  expect_false(comments_enabled(module_id = "alpha", root_path = root))
  mock_alpha_off <- make_comment_mock_session("alpha")
  shiny::withReactiveDomain(mock_alpha_off$session, {
    res_alpha$module$server(mock_alpha_off$session$input, mock_alpha_off$session$output, mock_alpha_off$session)
  })
  cfg_alpha_off <- Filter(function(m) identical(m$type, "shidashi.comments_config"), mock_alpha_off$sent$messages)
  expect_gte(length(cfg_alpha_off), 1L)
  expect_false(isTRUE(cfg_alpha_off[[length(cfg_alpha_off)]]$message$enabled))
  expect_null(get_session_comment_store(mock_alpha_off$session))
})

test_that("wildcard state_key = NA matches comments across all digests and max_comments honors template_settings", {
  storage_dir <- withr::local_tempdir()
  old_globals <- get_shidashi_globals()
  old_max <- template_settings$get("max_comments", NULL)
  on.exit({
    set_shidashi_globals(old_globals)
    template_settings$set(max_comments = old_max)
  }, add = TRUE)

  app_env <- new.env(parent = emptyenv())
  init_app(env = app_env)
  template_settings$set(max_comments = NULL)

  # Module A creates comments under two distinct digests (sub-01, sub-02)
  mock_a <- make_comment_mock_session("mod_a")
  mock_a$root$setInputs(`mod_a-subject` = "sub-01")
  shiny::withReactiveDomain(mock_a$session, {
    enable_comments(
      session = mock_a$session,
      state_key = shiny::reactive(list(subject = mock_a$session$input$subject)),
      storage_path = storage_dir,
      inject = FALSE
    )
  })
  mock_a$root$flushReact()

  # Default max_comments is 40L
  cfg_a <- mock_a$sent$messages[[1L]]$message
  expect_identical(cfg_a$max_comments, 40L)

  mock_a$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Sub-01 note",
    tags = list("sub01"),
    selection = list(mode = "element", text = "A1", html = "<div>A1</div>", markdown = "A1"),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock_a$root$flushReact()

  mock_a$root$setInputs(`mod_a-subject` = "sub-02")
  mock_a$root$flushReact()
  mock_a$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Sub-02 note",
    tags = list("sub02"),
    selection = list(mode = "element", text = "A2", html = "<div>A2</div>", markdown = "A2"),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock_a$root$flushReact()

  # Single-digest module only sees sub-02 right now
  expect_length(shiny::isolate(get_comments(session = mock_a$session)), 1L)
  # Explicit digest = NA wildcard on get_comments() sees both
  expect_length(shiny::isolate(get_comments(session = mock_a$session, digest = NA)), 2L)

  # Summary / meta-analysis module with static state_key = NA sees ALL digests
  template_settings$set(max_comments = 15)
  mock_meta <- make_comment_mock_session("summary_mod")
  shiny::withReactiveDomain(mock_meta$session, {
    enable_comments(
      session = mock_meta$session,
      state_key = NA,
      storage_path = storage_dir,
      inject = FALSE
    )
  })
  mock_meta$root$flushReact()

  cfg_meta <- mock_meta$sent$messages[[1L]]$message
  expect_identical(cfg_meta$digest, "*")
  expect_identical(cfg_meta$max_comments, 15L)
  expect_length(cfg_meta$comments, 2L)
  expect_length(shiny::isolate(get_comments(session = mock_meta$session)), 2L)

  # Comment created inside wildcard module is stored with digest "*" and shown in summary,
  # without leaking into single-digest module A
  mock_meta$root$setInputs(`@shidashi_comment_action@` = list(
    action = "add",
    comment = "Meta-analysis summary note",
    tags = list("meta"),
    selection = list(mode = "element", text = "Meta", html = "<div>Meta</div>", markdown = "Meta"),
    shiny_elements = list(inputs = list(), outputs = list())
  ))
  mock_meta$root$flushReact()

  meta_all <- shiny::isolate(get_comments(session = mock_meta$session))
  expect_length(meta_all, 3L)
  meta_own <- Filter(function(x) identical(x$module_id, "summary_mod"), meta_all)
  expect_length(meta_own, 1L)
  expect_identical(meta_own[[1L]]$digest, "*")
  # Wildcard: `state_content` is saved as JSON null
  rec_own <- read_comment(meta_own[[1L]]$id, session = mock_meta$session)
  expect_true("state_content" %in% names(rec_own))
  expect_null(rec_own$state_content)
  expect_match(
    paste(readLines(file.path(meta_own[[1L]]$path, "meta.json"), warn = FALSE), collapse = "\n"),
    "\"state_content\": null",
    fixed = TRUE
  )
  expect_length(shiny::isolate(get_comments(session = mock_a$session)), 1L)

  # Dynamic reactive state_key can switch between specific digest and NA wildcard
  mock_dyn <- make_comment_mock_session("dyn_mod")
  mock_dyn$root$setInputs(`dyn_mod-mode` = "single", `dyn_mod-subject` = "sub-01")
  shiny::withReactiveDomain(mock_dyn$session, {
    enable_comments(
      session = mock_dyn$session,
      state_key = shiny::reactive({
        if (identical(mock_dyn$session$input$mode, "all")) {
          NA
        } else {
          list(subject = mock_dyn$session$input$subject)
        }
      }),
      storage_path = storage_dir,
      inject = FALSE
    )
  })
  mock_dyn$root$flushReact()
  expect_length(shiny::isolate(get_comments(session = mock_dyn$session)), 1L)

  mock_dyn$root$setInputs(`dyn_mod-mode` = "all")
  mock_dyn$root$flushReact()
  expect_length(shiny::isolate(get_comments(session = mock_dyn$session)), 3L)

  # template_settings$set(max_comments = Inf) resolves to 0L (unlimited); invalid falls back to 40L
  template_settings$set(max_comments = Inf)
  expect_identical(resolve_max_comments(), 0L)
  template_settings$set(max_comments = -5)
  expect_identical(resolve_max_comments(), 40L)
  template_settings$set(max_comments = NA)
  expect_identical(resolve_max_comments(), 40L)
})

test_that("comment_path resolves relative to app root or directly when absolute", {
  parent_dir <- withr::local_tempdir()
  app_root <- file.path(parent_dir, "my_app")
  dir.create(app_root, recursive = TRUE)
  abs_dir <- file.path(parent_dir, "external_comments")

  old_globals <- get_shidashi_globals()
  old_root <- template_settings$get("root_path", NULL)
  old_cpath <- template_settings$get("comment_path", NULL)
  on.exit({
    set_shidashi_globals(old_globals)
    template_settings$set(root_path = old_root, comment_path = old_cpath)
  }, add = TRUE)

  app_env <- new.env(parent = emptyenv())
  init_app(env = app_env)
  template_settings$set(root_path = app_root, comment_path = NULL)

  norm_root <- normalizePath(app_root, winslash = "/", mustWork = TRUE)
  norm_parent <- normalizePath(parent_dir, winslash = "/", mustWork = TRUE)

  # Default "./comments" resolves under app_root (not getwd())
  expect_identical(
    resolve_comments_dir(),
    file.path(norm_root, "comments")
  )

  # Nested relative comment_path resolves under app_root
  template_settings$set(comment_path = "data/review_comments")
  expect_identical(
    resolve_comments_dir(),
    file.path(norm_root, "data/review_comments")
  )

  # Parent-relative comment_path resolves cleanly at app_root
  template_settings$set(comment_path = "../shared_comments")
  expect_identical(
    resolve_comments_dir(),
    file.path(norm_parent, "shared_comments")
  )

  # Absolute comment_path is used directly
  template_settings$set(comment_path = abs_dir)
  expect_identical(
    resolve_comments_dir(),
    file.path(norm_parent, "external_comments")
  )

  # Explicit relative storage_path also resolves at app_root, overriding comment_path
  expect_identical(
    resolve_comments_dir(storage_path = "./override_notes"),
    file.path(norm_root, "override_notes")
  )

  # End-to-end enable_comments() writes to resolved comment_path
  template_settings$set(comment_path = "./custom_comments")
  mock <- make_comment_mock_session("demo")
  shiny::withReactiveDomain(mock$session, {
    st <- enable_comments(session = mock$session, inject = FALSE)
  })
  expect_identical(st$path, file.path(norm_root, "custom_comments"))
})

test_that("auto_tags are added to new comments only, after the tags the person chose", {
  add_comment <- function(mock, comment, tags = list()) {
    mock$root$setInputs(`@shidashi_comment_action@` = list(
      action = "add",
      comment = comment,
      tags = tags,
      selection = list(mode = "element", text = "Hello", html = "<p>Hello</p>",
                       markdown = "Hello", css_selector = "#demo-p"),
      screenshot = list(mime_type = "image/png", data_base64 = TINY_PNG_B64),
      shiny_elements = list(inputs = list(), outputs = list())
    ))
    mock$root$flushReact()
  }
  find_comment <- function(mock, comment) {
    items <- shiny::isolate(get_comments(session = mock$session))
    items <- Filter(function(x) identical(x$comment, comment), items)
    expect_length(items, 1L)
    items[[1L]]
  }

  # 1. Function form: called with the session each time a comment is created
  storage_dir <- withr::local_tempdir()
  mock <- make_comment_mock_session("demo")
  mock$root$setInputs(`demo-subject` = "YAB")
  shiny::withReactiveDomain(mock$session, {
    enable_comments(
      session = mock$session,
      storage_path = storage_dir,
      auto_tags = function(session) {
        c(sprintf("sub-%s", session$input$subject), "proj-demo")
      },
      inject = FALSE
    )
  })

  # Chosen tags come first; an auto tag the person already chose (in any
  # letter case) is not repeated
  add_comment(mock, "First", tags = list("bug", "SUB-yab"))
  s1 <- find_comment(mock, "First")
  expect_identical(s1$tags, c("bug", "SUB-yab", "proj-demo"))
  expect_identical(
    unlist(read_comment(s1$id, session = mock$session)$tags),
    c("bug", "SUB-yab", "proj-demo")
  )
  # Saved once: a new comment is not marked as edited
  expect_identical(s1$updated_at, s1$created_at)
  # The auto tags join the tag catalog, so they are offered as filters
  expect_identical(
    shiny::isolate(get_comment_tags(session = mock$session)),
    c("bug", "SUB-yab", "proj-demo")
  )

  # The function sees the state at the time the comment is created
  mock$root$setInputs(`demo-subject` = "YCD")
  add_comment(mock, "Second")
  s2 <- find_comment(mock, "Second")
  expect_identical(s2$tags, c("sub-YCD", "proj-demo"))
  by_tag <- shiny::isolate(get_comments(session = mock$session, tags = "sub-ycd"))
  expect_length(by_tag, 1L)
  expect_identical(by_tag[[1L]]$id, s2$id)

  # Editing a comment never adds an auto tag back
  mock$root$setInputs(`@shidashi_comment_action@` = list(
    action = "update",
    id = s2$id,
    comment = "Second, edited",
    tags = list("proj-demo"),
    refresh_snapshot = FALSE
  ))
  mock$root$flushReact()
  expect_identical(
    unlist(read_comment(s2$id, session = mock$session)$tags),
    "proj-demo"
  )

  # 2. Character form: normalized like any other tag
  storage_chr <- withr::local_tempdir()
  mock_chr <- make_comment_mock_session("demo")
  shiny::withReactiveDomain(mock_chr$session, {
    enable_comments(
      session = mock_chr$session,
      storage_path = storage_chr,
      auto_tags = c(" fixed   tag ", NA, ""),
      inject = FALSE
    )
  })
  add_comment(mock_chr, "Third")
  expect_identical(find_comment(mock_chr, "Third")$tags, "fixed tag")

  # 3. A failing function adds no tag, and the comment is still saved
  storage_err <- withr::local_tempdir()
  mock_err <- make_comment_mock_session("demo")
  shiny::withReactiveDomain(mock_err$session, {
    enable_comments(
      session = mock_err$session,
      storage_path = storage_err,
      auto_tags = function() stop("no subject loaded"),
      inject = FALSE
    )
  })
  expect_warning(
    add_comment(mock_err, "Fourth", tags = list("bug")),
    "auto_tags callback failed: no subject loaded"
  )
  expect_identical(find_comment(mock_err, "Fourth")$tags, "bug")
})
