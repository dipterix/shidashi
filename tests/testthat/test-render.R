test_that("include_view() renders a view without touching the global environment", {
  root <- tempfile("views-")
  dir.create(file.path(root, "views"), recursive = TRUE)
  on.exit(unlink(root, recursive = TRUE), add = TRUE)
  writeLines("<p>{{ greeting }}</p>", file.path(root, "views", "hello.html"))
  had_env <- exists(".env", envir = globalenv(), inherits = FALSE)

  greeting <- "hi there"
  html <- as.character(include_view("hello.html", .root_path = root))
  expect_match(html, "<p>hi there</p>", fixed = TRUE)
  if (!had_env) {
    expect_false(exists(".env", envir = globalenv(), inherits = FALSE))
  }

  expect_error(include_view("nothing.html", .root_path = root),
               "Cannot find views/nothing.html", fixed = TRUE)
})

test_that("format_template_settings_call() serializes settings and excludes ephemeral keys", {
  settings <- list(
    root_path = "/stale/path",
    enable_comments = FALSE,
    comment_path = "./custom_comments",
    max_comments = Inf,
    max_int = 25L,
    "dev.debug" = TRUE,
    "custom-key" = c("a", "b"),
    nested = list(x = 1, y = NULL, z = NA_character_),
    null_opt = NULL,
    quoted_str = "line1\n\"quoted\"",
    sym = quote(my_symbol),
    mcp_app_id = "ephemeral-id",
    mcp_app_started = "2026-01-01T00:00:00Z",
    mcp_app_url = "http://127.0.0.1:1234"
  )

  lines <- format_template_settings_call("/new/root", settings = settings)
  exprs <- parse(text = lines)
  expect_length(exprs, 1L)

  # Evaluate the generated call against a fake template_settings$set to verify round-trip
  captured <- NULL
  eval_env <- new.env(parent = baseenv())
  eval_env$capture_set <- function(...) {
    captured <<- list(...)
  }
  code_text <- sub(
    "shidashi::template_settings$set",
    "capture_set",
    paste(lines, collapse = "\n"),
    fixed = TRUE
  )
  eval(parse(text = code_text), envir = eval_env)

  expect_identical(captured$root_path, "/new/root")
  expect_identical(captured$enable_comments, FALSE)
  expect_identical(captured$comment_path, "./custom_comments")
  expect_identical(captured$max_comments, Inf)
  expect_identical(captured$max_int, 25L)
  expect_identical(captured[["dev.debug"]], TRUE)
  expect_identical(captured[["custom-key"]], c("a", "b"))
  expect_identical(captured$nested, list(x = 1, y = NULL, z = NA_character_))
  expect_true("null_opt" %in% names(captured))
  expect_null(captured$null_opt)
  expect_identical(captured$quoted_str, "line1\n\"quoted\"")
  expect_identical(captured$sym, quote(my_symbol))

  expect_false("mcp_app_id" %in% names(captured))
  expect_false("mcp_app_started" %in% names(captured))
  expect_false("mcp_app_url" %in% names(captured))
})

test_that("format_template_settings_call() warns and skips non-deparsable values", {
  settings <- list(
    enable_comments = FALSE,
    bad_env = new.env(parent = emptyenv()),
    bad_nested = list(a = 1, e = new.env(parent = emptyenv())),
    empty_sym = quote(expr = )
  )

  warnings <- character(0)
  lines <- withCallingHandlers(
    format_template_settings_call("/app/root", settings = settings),
    warning = function(w) {
      warnings <<- c(warnings, conditionMessage(w))
      invokeRestart("muffleWarning")
    }
  )

  expect_length(warnings, 3L)
  expect_true(any(grepl("bad_env", warnings, fixed = TRUE)))
  expect_true(any(grepl("bad_nested", warnings, fixed = TRUE)))
  expect_true(any(grepl("empty_sym", warnings, fixed = TRUE)))

  exprs <- parse(text = lines)
  expect_length(exprs, 1L)
  joined <- paste(lines, collapse = "\n")
  expect_match(joined, '"root_path" = "/app/root"', fixed = TRUE)
  expect_match(joined, '"enable_comments" = FALSE', fixed = TRUE)
  expect_false(grepl("bad_env", joined, fixed = TRUE))
  expect_false(grepl("bad_nested", joined, fixed = TRUE))
})

test_that("render(as_job = TRUE) preserves template_settings in _rs_job.R before prelaunch", {
  skip_if_not_installed("rstudioapi")

  root <- tempfile("render-job-")
  dir.create(root, recursive = TRUE)
  on.exit(unlink(root, recursive = TRUE), add = TRUE)
  norm_root <- normalizePath(root, mustWork = TRUE, winslash = "/")

  # Save and restore template_settings around the test
  old_keys <- names(template_settings$list())
  old_vals <- template_settings$list()
  test_keys <- c(
    "root_path", "enable_comments", "comment_path", "max_comments",
    "username", "mcp_app_id", "prelaunch_saw_comment_path"
  )
  on.exit({
    # Remove any keys we added that weren't previously set, and restore old ones
    env_map <- environment(template_settings$get)$map
    for (k in setdiff(test_keys, old_keys)) {
      env_map$remove(k)
    }
    if (length(old_vals)) {
      do.call(template_settings$set, old_vals)
    }
  }, add = TRUE)

  template_settings$set(
    root_path = "/different/root",
    enable_comments = FALSE,
    comment_path = "review_comments",
    max_comments = 15L,
    username = "parent_user",
    mcp_app_id = "stale-app-id"
  )

  job_call <- NULL
  local_mocked_bindings(
    isAvailable = function(...) TRUE,
    jobRunScript = function(path, workingDir, name, ...) {
      job_call <<- list(path = path, workingDir = workingDir, name = name)
      "mock-job-id"
    },
    .package = "rstudioapi"
  )
  local_mocked_bindings(
    setup_mcp_proxy = function(...) invisible()
  )

  res <- render(
    root_path = root,
    port = 8765L,
    as_job = TRUE,
    prelaunch = {
      shidashi::template_settings$set(
        prelaunch_saw_comment_path = shidashi::template_settings$get("comment_path"),
        username = "prelaunch_user"
      )
    }
  )
  expect_identical(res, "mock-job-id")
  expect_identical(job_call$path, file.path(norm_root, "_rs_job.R"))
  expect_true(file.exists(job_call$path))

  # Parse generated script and verify the settings + prelaunch expressions run cleanly
  exprs <- parse(file = job_call$path)
  expect_true(length(exprs) >= 5L)

  # Locate template_settings$set and prelaunch statements and verify order & round-trip
  env_map <- environment(template_settings$get)$map
  for (k in test_keys) {
    env_map$remove(k)
  }

  # Expressions 3 and 4 are template_settings$set(...) and prelaunch
  # Evaluate all expressions before `app <- ...` (skipping crayon options)
  set_idx <- which(vapply(exprs, function(e) {
    grepl("template_settings$set", paste(deparse(e), collapse = ""), fixed = TRUE)
  }, FALSE))
  app_idx <- which(vapply(exprs, function(e) {
    grepl("register_mcp_route", paste(deparse(e), collapse = ""), fixed = TRUE)
  }, FALSE))
  expect_true(length(set_idx) >= 2L)
  expect_length(app_idx, 1L)
  expect_true(set_idx[[1]] < set_idx[[2]])
  expect_true(set_idx[[2]] < app_idx)

  # Evaluate the restored settings call and prelaunch in a fresh environment
  for (i in seq(set_idx[[1]], app_idx - 1L)) {
    eval(exprs[[i]], envir = new.env(parent = globalenv()))
  }

  expect_identical(template_settings$get("root_path"), norm_root)
  expect_identical(template_settings$get("enable_comments"), FALSE)
  expect_identical(template_settings$get("comment_path"), "review_comments")
  expect_identical(template_settings$get("max_comments"), 15L)
  expect_identical(template_settings$get("prelaunch_saw_comment_path"), "review_comments")
  expect_identical(template_settings$get("username"), "prelaunch_user")
  expect_null(template_settings$get("mcp_app_id"))
})
