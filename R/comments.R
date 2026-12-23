# ---- Shiny-injected UI Commenting & Tagging ----
#
# Disk-first, self-contained per-comment folders under the app root:
#   comments/comment-{yymmddTHHMMSS}-{rand4}/
#     context.md       YAML frontmatter + author + user comment + tags
#                      + developer context + covered registered Shiny elements
#                      + all inputs + media/table links
#     content.html     cleaned visible HTML of selected UI range/element
#     content.md       visible Markdown conversion of selected UI content
#     screenshot.png   JS visual screenshot of selection (incl. threeBrain GPU)
#     figures/*.png    visible figure attachments (capture_images = TRUE)
#     tables/*.csv     visible table attachments (capture_tables = TRUE)
#     meta.json        structured snapshot for lossless UI re-editing & reload
#
# Server RAM holds only lightweight CommentSummary entries; heavy assets live
# solely on disk and are loaded lazily via `read_comment()` or streamed via a
# session-scoped screenshot endpoint.
#
# Filtering & lifecycle:
#   - State digest (`state_key`): comments are stamped with `digest::digest()`
#     of a reactive state key (default `digest::digest(list())`). Names of
#     named lists are sorted first, so list(a = 1, b = 2) and
#     list(b = 2, a = 1) share a digest. The value that generated the digest
#     is saved as `state_content` in meta.json (`{}` when there is no state,
#     `null` for the wildcard). Passing `NA`
#     (or a reactive returning `NA`) acts as a wildcard filter matching all
#     comments regardless of digest (e.g. for meta-analysis / summary modules).
#     Comments are filtered by `digest` only so pipeline modules sharing source
#     data share comments (include `module_id` in `state_key` to isolate per
#     module). Cross-module comments only allow editing the comment text and
#     tags (never refreshing the screenshot/snapshot).
#   - UI display limit: at most `template_settings$get("max_comments", 40L)`
#     comments are displayed in the UI by default to avoid overcrowding.
#   - Automatic archiving: each comment stores the app launch `session_token`
#     created by `init_app()`. Comments whose token matches the current app
#     launch are Open; comments from earlier app launches are Archived.

COMMENT_ID_PATTERN <- "^comment-[0-9]{6}T[0-9]{6}-[a-z0-9]{4}$"
WILDCARD_COMMENT_DIGEST <- "*"
DEFAULT_MAX_COMMENTS <- 40L
DEFAULT_COMMENT_PATH <- "./comments"

is_valid_comment_id <- function(id) {
  is.character(id) &&
    length(id) == 1L &&
    !is.na(id) &&
    grepl(COMMENT_ID_PATTERN, id)
}

default_comment_digest <- function() {
  digest::digest(list())
}

is_wildcard_state_key <- function(x) {
  !is.null(x) && is.atomic(x) && length(x) == 1L && is.na(x)
}

is_wildcard_digest <- function(x) {
  is_wildcard_state_key(x) ||
    identical(x, "all") ||
    identical(x, WILDCARD_COMMENT_DIGEST)
}

# Returns `list(digest = , content = )`. `content` is the JSON-ready value
# that generated `digest`, saved as `state_content` in meta.json: a named
# empty list (`{}`) when there is no state, `NULL` (`null`) for the wildcard
compute_comment_digest <- function(state_key = NULL, session = NULL) {
  no_state <- list(
    digest = default_comment_digest(),
    content = structure(list(), names = character(0))
  )
  wildcard <- list(digest = NA_character_, content = NULL)
  if (is.null(state_key)) {
    return(no_state)
  }
  if (is_wildcard_state_key(state_key)) {
    return(wildcard)
  }
  val <- if (is.function(state_key)) {
    fmls <- names(formals(state_key))
    if (length(fmls) == 0L) {
      state_key()
    } else {
      state_key(session)
    }
  } else {
    state_key
  }
  if (is.null(val)) {
    return(no_state)
  }
  if (is_wildcard_state_key(val)) {
    return(wildcard)
  }
  # Sort the names of fully named lists (recursively, in C-locale order) so
  # list(a = 1, b = 2) and list(b = 2, a = 1) give the same digest on any
  # machine; unnamed or partly named lists keep their order
  sort_names <- function(x) {
    if (!is.list(x)) {
      return(x)
    }
    nms <- names(x)
    if (length(nms) && !anyNA(nms) && all(nzchar(nms))) {
      ord <- order(nms, method = "radix")
      # `[]<-` keeps the class and other attributes
      x[] <- x[ord]
      names(x) <- nms[ord]
    }
    x[] <- lapply(x, sort_names)
    x
  }
  val <- sort_names(val)
  content <- sanitize_for_json(val)
  if (is.list(content) && !length(content)) {
    content <- no_state$content
  }
  list(digest = digest::digest(val), content = content)
}

resolve_max_comments <- function(value = NULL) {
  val <- if (is.null(value)) {
    template_settings$get("max_comments", default = DEFAULT_MAX_COMMENTS)
  } else {
    value
  }
  if (is.null(val) || !length(val) || is.logical(val)) {
    return(DEFAULT_MAX_COMMENTS)
  }
  v <- suppressWarnings(as.numeric(val[[1L]]))
  if (is.na(v)) {
    return(DEFAULT_MAX_COMMENTS)
  }
  if (is.infinite(v)) {
    return(if (v > 0) 0L else DEFAULT_MAX_COMMENTS)
  }
  if (v == 0) {
    return(0L)
  }
  if (v < 0) {
    return(DEFAULT_MAX_COMMENTS)
  }
  max(1L, as.integer(floor(v)))
}

resolve_comment_author <- function() {
  user <- template_settings$get("username", unname(Sys.info()[["user"]]))
  if (is.null(user) || !length(user)) {
    user <- unname(Sys.info()[["user"]])
  }
  user <- trimws(paste(as.character(user), collapse = ""))
  if (!nzchar(user)) "unknown" else user
}

parse_enable_flag <- function(value, default = TRUE) {
  if (is.null(value) || !length(value)) {
    return(isTRUE(default))
  }
  v <- value[[1L]]
  if (is.logical(v)) {
    return(!is.na(v) && isTRUE(v))
  }
  if (is.numeric(v)) {
    return(!is.na(v) && v != 0)
  }
  if (is.character(v)) {
    s <- tolower(trimws(v))
    if (!nzchar(s)) return(isTRUE(default))
    return(!(s %in% c("false", "no", "off", "0", "f", "n")))
  }
  isTRUE(default)
}

new_comment_id <- function(comments_dir, time = Sys.time()) {
  stamp <- format(time, "%y%m%dT%H%M%S")
  alphabet <- c(letters, as.character(0:9))
  for (attempt in seq_len(32L)) {
    suffix <- paste(sample(alphabet, 4L, replace = TRUE), collapse = "")
    id <- sprintf("comment-%s-%s", stamp, suffix)
    if (!dir.exists(file.path(comments_dir, id))) {
      return(id)
    }
  }
  stop("Unable to allocate a unique comment ID in ", comments_dir, call. = FALSE)
}

format_iso_time <- function(time = Sys.time()) {
  # ISO-8601 with colon in timezone offset (e.g. 2026-12-20T15:39:34-05:00)
  s <- format(time, "%Y-%m-%dT%H:%M:%S%z")
  sub("([+-][0-9]{2})([0-9]{2})$", "\\1:\\2", s)
}

normalize_comment_tags <- function(tags) {
  if (!length(tags)) {
    return(character(0))
  }
  vals <- as.character(unlist(tags, use.names = FALSE))
  vals <- trimws(gsub("[[:space:]]+", " ", vals))
  vals <- vals[!is.na(vals) & nzchar(vals)]
  vals <- substr(vals, 1L, 64L)
  if (!length(vals)) {
    return(character(0))
  }
  # Case-insensitive dedup preserving first-seen casing
  keep <- !duplicated(tolower(vals))
  vals[keep]
}

merge_comment_tags <- function(existing, incoming) {
  normalize_comment_tags(c(existing, incoming))
}

sanitize_file_stem <- function(x, fallback = "item") {
  s <- paste(as.character(x %||% ""), collapse = "")
  s <- gsub("[^a-zA-Z0-9_-]+", "_", s)
  s <- gsub("^_+|_+$", "", s)
  s <- substr(s, 1L, 48L)
  if (!nzchar(s)) fallback else s
}

write_text_atomic <- function(path, text) {
  dir.create(dirname(path), recursive = TRUE, showWarnings = FALSE)
  tmp <- paste0(path, ".tmp.", rand_string(6L))
  con <- file(tmp, open = "wb")
  ok <- FALSE
  on.exit({
    try(close(con), silent = TRUE)
    if (!ok && file.exists(tmp)) unlink(tmp)
  }, add = TRUE)
  writeBin(charToRaw(enc2utf8(paste(text, collapse = "\n"))), con)
  close(con)
  ok <- file.rename(tmp, path)
  if (!ok) {
    file.copy(tmp, path, overwrite = TRUE)
    unlink(tmp)
    ok <- TRUE
  }
  invisible(path)
}

write_bytes_atomic <- function(path, raw_bytes) {
  dir.create(dirname(path), recursive = TRUE, showWarnings = FALSE)
  tmp <- paste0(path, ".tmp.", rand_string(6L))
  con <- file(tmp, open = "wb")
  ok <- FALSE
  on.exit({
    try(close(con), silent = TRUE)
    if (!ok && file.exists(tmp)) unlink(tmp)
  }, add = TRUE)
  writeBin(raw_bytes, con)
  close(con)
  ok <- file.rename(tmp, path)
  if (!ok) {
    file.copy(tmp, path, overwrite = TRUE)
    unlink(tmp)
    ok <- TRUE
  }
  invisible(path)
}

# RFC 4180 CSV encoder matching Python's csv.writer output
format_csv_field <- function(val) {
  s <- enc2utf8(as.character(val %||% ""))
  if (length(s) != 1L || is.na(s)) s <- ""
  if (grepl('[,"\r\n]', s)) {
    paste0('"', gsub('"', '""', s, fixed = TRUE), '"')
  } else {
    s
  }
}

format_table_csv <- function(headers, rows) {
  lines <- character(0)
  if (length(headers)) {
    lines <- c(lines, paste(vapply(headers, format_csv_field, ""), collapse = ","))
  }
  if (length(rows)) {
    row_lines <- vapply(rows, function(r) {
      paste(vapply(as.list(r), format_csv_field, ""), collapse = ",")
    }, "")
    lines <- c(lines, row_lines)
  }
  paste0(paste(lines, collapse = "\n"), "\n")
}

escape_md_cell <- function(val) {
  s <- paste(as.character(val %||% ""), collapse = " ")
  s <- gsub("\r?\n", " ", s)
  s <- gsub("|", "\\|", s, fixed = TRUE)
  trimws(s)
}

format_table_md_preview <- function(headers, rows, max_rows = 20L) {
  if (!length(headers) && !length(rows)) {
    return("")
  }
  ncol <- max(
    length(headers),
    if (length(rows)) max(vapply(rows, length, 0L)) else 0L
  )
  if (ncol < 1L) return("")
  pad <- function(vec) {
    vals <- vapply(as.list(vec), escape_md_cell, "")
    if (length(vals) < ncol) {
      vals <- c(vals, rep("", ncol - length(vals)))
    }
    vals[seq_len(ncol)]
  }
  hdr <- if (length(headers)) pad(headers) else paste0("Col", seq_len(ncol))
  sep <- rep("---", ncol)
  shown_rows <- rows[seq_len(min(length(rows), max_rows))]
  body <- vapply(shown_rows, function(r) {
    paste0("| ", paste(pad(r), collapse = " | "), " |")
  }, "")
  lines <- c(
    paste0("| ", paste(hdr, collapse = " | "), " |"),
    paste0("| ", paste(sep, collapse = " | "), " |"),
    body
  )
  if (length(rows) > max_rows) {
    lines <- c(lines, sprintf("\n_Showing first %d of %d captured rows._", max_rows, length(rows)))
  }
  paste(lines, collapse = "\n")
}

# ---- Safe JSON normalization for arbitrary R Shiny input values ----

sanitize_for_json <- function(x) {
  if (is.null(x)) return(NULL)
  if (is.atomic(x)) {
    if (inherits(x, c("POSIXt", "Date"))) {
      return(as.character(x))
    }
    if (is.factor(x)) {
      return(as.character(x))
    }
    return(x)
  }
  if (is.data.frame(x)) {
    return(lapply(x, sanitize_for_json))
  }
  if (is.list(x)) {
    return(lapply(x, sanitize_for_json))
  }
  paste(utils::capture.output(utils::str(x, max.level = 1L)), collapse = "\n")
}

# ---- Context.md renderer ----

render_comment_context_md <- function(meta) {
  # YAML frontmatter (compact & machine-parseable)
  fm <- list(
    id = meta$id,
    author = meta$author %||% "unknown",
    created_at = meta$created_at,
    updated_at = meta$updated_at,
    module_id = meta$module_id %||% meta$context$module_id %||% NULL,
    module_label = meta$context$module_label %||% NULL,
    session_token = meta$session_token %||% meta$context$session_token %||% NULL,
    digest = meta$digest %||% default_comment_digest(),
    tags = as.list(unname(normalize_comment_tags(meta$tags))),
    selection_mode = meta$anchor$mode %||% "range",
    css_selector = meta$anchor$css_selector %||% "",
    files = drop_null(meta$files)
  )
  fm <- drop_null(fm)
  yaml_text <- trimws(yaml::as.yaml(fm))

  tags <- normalize_comment_tags(meta$tags)
  tags_line <- if (length(tags)) {
    paste(sprintf("`%s`", tags), collapse = ", ")
  } else {
    "_none_"
  }

  sections <- c(
    "---",
    yaml_text,
    "---",
    "",
    "# User Comment",
    "",
    meta$comment %||% "",
    "",
    sprintf("**Author:** %s  ", meta$author %||% "unknown"),
    sprintf("**Tags:** %s  ", tags_line),
    sprintf("**Digest:** `%s`", meta$digest %||% default_comment_digest())
  )

  # Developer context
  dev_ctx <- meta$developer_context
  if (is.character(dev_ctx) && length(dev_ctx) && any(nzchar(trimws(dev_ctx)))) {
    sections <- c(
      sections,
      "",
      "## Module / Developer Context",
      "",
      paste(dev_ctx, collapse = "\n")
    )
  }

  # Selected UI Content
  sections <- c(sections, "", "## Selected UI Content", "")
  if (nzchar(meta$anchor$css_selector %||% "")) {
    sections <- c(sections, sprintf("- **Selector:** `%s`", meta$anchor$css_selector))
  }
  if (nzchar(meta$context$card_title %||% "")) {
    sections <- c(sections, sprintf("- **Card:** %s", meta$context$card_title))
  }
  if (nzchar(meta$context$active_tab %||% "")) {
    sections <- c(sections, sprintf("- **Active Tab:** %s", meta$context$active_tab))
  }
  file_links <- character(0)
  if (nzchar(meta$files$content_md %||% "")) {
    file_links <- c(file_links, sprintf("[%s](%s)", meta$files$content_md, meta$files$content_md))
  }
  if (nzchar(meta$files$content_html %||% "")) {
    file_links <- c(file_links, sprintf("[%s](%s)", meta$files$content_html, meta$files$content_html))
  }
  if (length(file_links)) {
    sections <- c(sections, sprintf("- **Content files:** %s", paste(file_links, collapse = " | ")))
  }

  preview <- trimws(meta$selection_preview %||% "")
  if (nzchar(preview)) {
    quoted <- paste0("> ", gsub("\r?\n", "\n> ", preview))
    sections <- c(sections, "", quoted)
  }

  if (nzchar(meta$files$screenshot %||% "")) {
    sections <- c(
      sections,
      "",
      sprintf("![Selection screenshot](%s)", meta$files$screenshot)
    )
  }

  # Attached figures
  fig_files <- as.character(unlist(meta$files$figures %||% list()))
  if (length(fig_files)) {
    sections <- c(sections, "", "### Attached Figures (Visible)", "")
    for (f in fig_files) {
      sections <- c(sections, sprintf("- ![%s](%s)", basename(f), f))
    }
  }

  # Attached tables
  tbl_previews <- meta$table_previews %||% list()
  if (length(tbl_previews)) {
    sections <- c(sections, "", "### Attached Tables (Visible)", "")
    for (tp in tbl_previews) {
      sections <- c(
        sections,
        sprintf(
          "- [%s](%s) (%s rows \u00d7 %s cols)",
          basename(tp$file), tp$file,
          as.character(tp$total_rows %||% "?"),
          as.character(tp$total_cols %||% "?")
        )
      )
      if (nzchar(tp$markdown_preview %||% "")) {
        sections <- c(sections, "", tp$markdown_preview, "")
      }
    }
  }

  # Covered Shiny Elements (registered only in shidashi modules)
  cov_inputs <- meta$shiny_elements$inputs %||% list()
  cov_outputs <- meta$shiny_elements$outputs %||% list()
  sections <- c(sections, "", "## Covered Shiny Elements")

  if (length(cov_inputs)) {
    sections <- c(
      sections,
      "",
      "### Inputs",
      "",
      "| Input ID | DOM ID | Label | Binding | Value | Description |",
      "|---|---|---|---|---|---|"
    )
    for (inp in cov_inputs) {
      val_json <- tryCatch(
        as.character(jsonlite::toJSON(inp$value, auto_unbox = TRUE, null = "null", force = TRUE)),
        error = function(e) ""
      )
      if (nchar(val_json) > 120L) {
        val_json <- paste0(substr(val_json, 1L, 117L), "...")
      }
      sections <- c(sections, sprintf(
        "| `%s` | `%s` | %s | `%s` | `%s` | %s |",
        escape_md_cell(inp$input_id %||% ""),
        escape_md_cell(inp$dom_id %||% ""),
        escape_md_cell(inp$label %||% ""),
        escape_md_cell(inp$binding %||% ""),
        escape_md_cell(val_json),
        escape_md_cell(inp$description %||% "")
      ))
    }
  }

  if (length(cov_outputs)) {
    sections <- c(
      sections,
      "",
      "### Outputs",
      "",
      "| Output ID | DOM ID | Label | Binding | Relation | Status | Description |",
      "|---|---|---|---|---|---|---|"
    )
    for (out in cov_outputs) {
      st <- if (isTRUE(out$has_error)) {
        "error"
      } else if (isTRUE(out$recalculating)) {
        "recalculating"
      } else {
        "ready"
      }
      sections <- c(sections, sprintf(
        "| `%s` | `%s` | %s | `%s` | %s | %s | %s |",
        escape_md_cell(out$output_id %||% ""),
        escape_md_cell(out$dom_id %||% ""),
        escape_md_cell(out$label %||% ""),
        escape_md_cell(out$binding %||% ""),
        escape_md_cell(out$relation %||% ""),
        st,
        escape_md_cell(out$description %||% "")
      ))
    }
  }

  if (!length(cov_inputs) && !length(cov_outputs)) {
    sections <- c(sections, "", "_No registered Shiny inputs or outputs were covered by this selection._")
  }

  # All Shiny Inputs snapshot (preserves all non-internal inputs)
  sections <- c(sections, "", "## All Shiny Inputs", "")
  all_inputs <- meta$inputs %||% structure(list(), names = character(0))
  inputs_json <- tryCatch(
    as.character(jsonlite::toJSON(all_inputs, auto_unbox = TRUE, null = "null",
                                  pretty = TRUE, force = TRUE)),
    error = function(e) "{}"
  )
  sections <- c(sections, "```json", inputs_json, "```")

  if (length(meta$extra_root_inputs)) {
    extra_json <- tryCatch(
      as.character(jsonlite::toJSON(meta$extra_root_inputs, auto_unbox = TRUE,
                                    null = "null", pretty = TRUE, force = TRUE)),
      error = function(e) "{}"
    )
    sections <- c(
      sections,
      "",
      "### Additional Page-Level Inputs",
      "",
      "```json",
      extra_json,
      "```"
    )
  }

  paste0(paste(sections, collapse = "\n"), "\n")
}

# ---- Lightweight summary builder (kept in memory & synced to browser) ----

extract_io_label <- function(item, id_field) {
  lbl <- trimws(as.character(item$label %||% ""))
  if (nzchar(lbl)) return(lbl)
  desc <- as_tooltip(as.character(item$description %||% ""))
  if (nzchar(desc)) return(desc)
  as.character(item[[id_field]] %||% item$dom_id %||% "")
}

make_comment_summary <- function(meta, comment_dir) {
  raw_in <- meta$shiny_elements$inputs %||% list()
  raw_out <- meta$shiny_elements$outputs %||% list()

  cov_in <- vapply(
    raw_in,
    function(x) as.character(x$input_id %||% x$dom_id %||% ""),
    ""
  )
  cov_in_labels <- vapply(raw_in, extract_io_label, "", id_field = "input_id")
  keep_in <- nzchar(cov_in) & !duplicated(cov_in)
  cov_in <- unname(cov_in[keep_in])
  cov_in_labels <- unname(cov_in_labels[keep_in])

  cov_out <- vapply(
    raw_out,
    function(x) as.character(x$output_id %||% x$dom_id %||% ""),
    ""
  )
  cov_out_labels <- vapply(raw_out, extract_io_label, "", id_field = "output_id")
  keep_out <- nzchar(cov_out) & !duplicated(cov_out)
  cov_out <- unname(cov_out[keep_out])
  cov_out_labels <- unname(cov_out_labels[keep_out])

  fig_files <- as.character(unlist(meta$files$figures %||% list()))
  tbl_files <- as.character(unlist(meta$files$tables %||% list()))

  mod_id <- meta$module_id %||% meta$context$module_id %||% NULL
  mod_label <- meta$context$module_label %||% mod_id
  sess_tok <- meta$session_token %||% meta$context$session_token %||% NULL
  dig <- as.character(meta$digest %||% "")
  if (length(dig) != 1L || is.na(dig) || !nzchar(dig)) {
    dig <- default_comment_digest()
  }
  author <- as.character(meta$author %||% "unknown")
  if (length(author) != 1L || is.na(author) || !nzchar(trimws(author))) {
    author <- "unknown"
  }

  list(
    id = meta$id,
    path = comment_dir,
    author = author,
    created_at = meta$created_at,
    updated_at = meta$updated_at,
    module_id = mod_id,
    module_label = mod_label,
    session_token = sess_tok,
    digest = dig,
    comment = meta$comment %||% "",
    tags = normalize_comment_tags(meta$tags),
    selection_preview = meta$selection_preview %||% "",
    anchor = meta$anchor %||% list(),
    covered_input_ids = cov_in,
    covered_output_ids = cov_out,
    covered_input_labels = cov_in_labels,
    covered_output_labels = cov_out_labels,
    has_screenshot = isTRUE(nzchar(meta$files$screenshot %||% "")),
    figure_count = length(fig_files),
    table_count = length(tbl_files)
  )
}

summary_to_wire <- function(s, current_app_token = NULL) {
  is_archived <- is.null(current_app_token) ||
    !identical(s$session_token, current_app_token)
  list(
    id = s$id,
    author = s$author %||% "unknown",
    created_at = s$created_at,
    updated_at = s$updated_at,
    archived = isTRUE(is_archived),
    module_id = s$module_id,
    module_label = s$module_label %||% s$module_id,
    session_token = s$session_token,
    digest = s$digest,
    comment = s$comment %||% "",
    tags = as.list(unname(normalize_comment_tags(s$tags))),
    selection_preview = s$selection_preview %||% "",
    anchor = s$anchor %||% list(),
    covered_input_labels = as.list(unname(as.character(s$covered_input_labels %||% character(0)))),
    covered_output_labels = as.list(unname(as.character(s$covered_output_labels %||% character(0)))),
    has_screenshot = isTRUE(s$has_screenshot),
    figure_count = as.integer(s$figure_count %||% 0L),
    table_count = as.integer(s$table_count %||% 0L)
  )
}

# ---- Session / input inspection helpers ----

resolve_session_module_id <- function(session) {
  if (is.null(session)) return(NULL)
  ns_val <- tryCatch(session$ns(NULL), error = function(e) NULL)
  if (is.character(ns_val) && length(ns_val) == 1L && nzchar(ns_val)) {
    return(ns_val)
  }
  query_str <- tryCatch(
    shiny::isolate(session$clientData$url_search),
    error = function(e) NULL
  )
  if (is.character(query_str) && length(query_str) == 1L && nzchar(query_str)) {
    parsed <- shiny::parseQueryString(query_str)
    if (is.character(parsed$module) && length(parsed$module) == 1L && nzchar(parsed$module)) {
      return(parsed$module)
    }
  }
  NULL
}

is_absolute_path <- function(path) {
  p <- gsub("\\\\", "/", path.expand(path))
  grepl("^(/|[A-Za-z]:/)", p)
}

normalize_comment_path <- function(path) {
  p <- path.expand(path)
  if (!is_absolute_path(p)) {
    p <- file.path(getwd(), p)
  }
  if (dir.exists(p) || file.exists(p)) {
    return(normalizePath(p, winslash = "/", mustWork = TRUE))
  }
  p <- gsub("\\\\", "/", p)
  is_unc <- startsWith(p, "//")
  drive_match <- regexpr("^[A-Za-z]:/", p)
  prefix <- if (is_unc) {
    "//"
  } else if (drive_match == 1L) {
    substr(p, 1L, 3L)
  } else if (startsWith(p, "/")) {
    "/"
  } else {
    ""
  }
  rest <- substring(p, nchar(prefix) + 1L)
  parts <- strsplit(rest, "/", fixed = TRUE)[[1L]]
  stack <- character(0)
  for (seg in parts) {
    if (!nzchar(seg) || identical(seg, ".")) next
    if (identical(seg, "..")) {
      if (length(stack) > 0L && !identical(stack[length(stack)], "..")) {
        stack <- stack[-length(stack)]
      } else if (!nzchar(prefix)) {
        stack <- c(stack, "..")
      }
    } else {
      stack <- c(stack, seg)
    }
  }
  n <- length(stack)
  if (n > 0L) {
    for (k in seq(n, 0L, by = -1L)) {
      cand <- if (k == 0L) {
        if (nzchar(prefix) && !identical(prefix, "//")) prefix else ""
      } else {
        paste0(prefix, paste(stack[seq_len(k)], collapse = "/"))
      }
      if (nzchar(cand) && (dir.exists(cand) || file.exists(cand))) {
        base_norm <- normalizePath(cand, winslash = "/", mustWork = TRUE)
        if (k == n) return(base_norm)
        base_clean <- if (identical(base_norm, "/")) "" else sub("/+$", "", base_norm)
        return(paste(c(base_clean, stack[(k + 1L):n]), collapse = "/"))
      }
    }
  }
  paste0(prefix, paste(stack, collapse = "/"))
}

resolve_comment_base_dir <- function(session = NULL) {
  root <- template_settings$get("root_path", default = NULL)
  if (is.character(root) && length(root) == 1L && !is.na(root) &&
      nzchar(trimws(root)) && dir.exists(root)) {
    return(normalizePath(root, winslash = "/", mustWork = TRUE))
  }
  if (!is.null(get_shidashi_globals())) {
    root <- tryCatch(template_root(), error = function(e) NULL)
    if (is.character(root) && length(root) == 1L && !is.na(root) &&
        nzchar(root) && dir.exists(root)) {
      return(normalizePath(root, winslash = "/", mustWork = TRUE))
    }
  }
  normalizePath(getwd(), winslash = "/", mustWork = TRUE)
}

resolve_comments_dir <- function(storage_path = NULL, session = NULL) {
  raw_path <- NULL
  if (is.character(storage_path) && length(storage_path) == 1L &&
      !is.na(storage_path) && nzchar(trimws(storage_path))) {
    raw_path <- trimws(storage_path)
  } else {
    cfg_path <- template_settings$get("comment_path", default = DEFAULT_COMMENT_PATH)
    if (is.character(cfg_path) && length(cfg_path) == 1L &&
        !is.na(cfg_path) && nzchar(trimws(cfg_path))) {
      raw_path <- trimws(cfg_path)
    } else {
      raw_path <- DEFAULT_COMMENT_PATH
    }
  }

  if (is_absolute_path(raw_path)) {
    return(normalize_comment_path(raw_path))
  }
  base_dir <- resolve_comment_base_dir(session = session)
  normalize_comment_path(file.path(base_dir, raw_path))
}

snapshot_session_inputs <- function(session, exclude_inputs = character(),
                                    password_dom_ids = character()) {
  ns_name <- tryCatch(session$ns(NULL), error = function(e) "")
  ns_prefix <- if (is.character(ns_name) && length(ns_name) == 1L && nzchar(ns_name)) {
    paste0(ns_name, "-")
  } else {
    ""
  }

  exclude_set <- unique(c(
    as.character(exclude_inputs),
    as.character(password_dom_ids),
    if (nzchar(ns_prefix)) sub(paste0("^", ns_prefix), "", as.character(password_dom_ids))
  ))
  exclude_set <- exclude_set[!is.na(exclude_set) & nzchar(exclude_set)]

  is_excluded <- function(nm) {
    startsWith(nm, "@") ||
      startsWith(nm, ".clientdata_") ||
      nm %in% exclude_set ||
      (nzchar(ns_prefix) && paste0(ns_prefix, nm) %in% exclude_set)
  }

  mod_inputs <- tryCatch(
    shiny::isolate(shiny::reactiveValuesToList(session$input)),
    error = function(e) list()
  )
  if (length(mod_inputs)) {
    nms <- names(mod_inputs)
    keep <- !vapply(nms, is_excluded, FALSE)
    mod_inputs <- lapply(mod_inputs[keep], sanitize_for_json)
  } else {
    mod_inputs <- structure(list(), names = character(0))
  }

  # Also capture any root-scope inputs outside this module namespace
  extra_root <- list()
  root_session <- tryCatch(session$rootScope(), error = function(e) session)
  if (!is.null(root_session) && !identical(root_session, session)) {
    root_all <- tryCatch(
      shiny::isolate(shiny::reactiveValuesToList(root_session$input)),
      error = function(e) list()
    )
    if (length(root_all)) {
      rnms <- names(root_all)
      already_in_mod <- if (nzchar(ns_prefix)) startsWith(rnms, ns_prefix) else rep(TRUE, length(rnms))
      keep_root <- !already_in_mod & !vapply(rnms, is_excluded, FALSE)
      if (any(keep_root)) {
        extra_root <- lapply(root_all[keep_root], sanitize_for_json)
      }
    }
  }

  list(
    inputs = mod_inputs,
    extra_root_inputs = extra_root,
    ns_prefix = ns_prefix,
    exclude_set = exclude_set
  )
}

evaluate_developer_context <- function(context_opt, session) {
  if (is.null(context_opt)) return(NULL)
  val <- if (is.function(context_opt)) {
    tryCatch(
      shiny::isolate({
        fmls <- names(formals(context_opt))
        if (length(fmls) == 0L) {
          context_opt()
        } else {
          context_opt(session)
        }
      }),
      error = function(e) {
        sprintf("_Developer context callback failed: %s_", conditionMessage(e))
      }
    )
  } else {
    context_opt
  }
  if (is.null(val)) return(NULL)
  if (is.character(val)) {
    txt <- trimws(paste(val, collapse = "\n"))
    return(if (nzchar(txt)) txt else NULL)
  }
  if (is.list(val)) {
    lines <- vapply(names(val) %||% seq_along(val), function(k) {
      v <- val[[k]]
      v_str <- if (is.atomic(v)) paste(as.character(v), collapse = ", ") else
        as.character(jsonlite::toJSON(sanitize_for_json(v), auto_unbox = TRUE, force = TRUE))
      sprintf("- **%s:** %s", k, v_str)
    }, "")
    return(paste(lines, collapse = "\n"))
  }
  as.character(val)[1L]
}

# Tags added to every new comment (`auto_tags` of `enable_comments()`): a
# character vector, or a function called inside `shiny::isolate()` with no
# argument or with the session. A failing function adds no tag, so the comment
# is still saved
evaluate_auto_tags <- function(auto_tags, session) {
  if (is.null(auto_tags)) return(character(0))
  val <- if (is.function(auto_tags)) {
    tryCatch(
      shiny::isolate({
        fmls <- names(formals(auto_tags))
        if (inherits(auto_tags, "reactiveVal") || length(fmls) == 0L) {
          auto_tags()
        } else {
          auto_tags(session)
        }
      }),
      error = function(e) {
        warning("[shidashi] auto_tags callback failed: ", conditionMessage(e), call. = FALSE)
        NULL
      }
    )
  } else {
    auto_tags
  }
  normalize_comment_tags(val)
}

# Build DOM-ID -> label map of registered inputs & outputs for a module so the
# browser composer can filter to registered elements before saving.
get_registered_io_map <- function(session, module_id) {
  if (!length(module_id) || !nzchar(module_id) || is.null(get_shidashi_globals())) {
    return(list(
      has_registry = FALSE,
      inputs = structure(list(), names = character(0)),
      outputs = structure(list(), names = character(0))
    ))
  }
  input_specs <- tryCatch(globals_get_module_input_specs(module_id), error = function(e) NULL)
  output_specs <- tryCatch(globals_get_module_output_specs(module_id), error = function(e) NULL)
  if (is.null(input_specs) || is.null(output_specs)) {
    return(list(
      has_registry = FALSE,
      inputs = structure(list(), names = character(0)),
      outputs = structure(list(), names = character(0))
    ))
  }

  ns_fn <- tryCatch(session$ns, error = function(e) NULL)
  to_dom <- function(id) {
    if (is.function(ns_fn)) ns_fn(id) else paste0(module_id, "-", id)
  }

  in_map <- structure(list(), names = character(0))
  for (id in input_specs$keys()) {
    spec <- as.list(input_specs$get(id))
    lbl <- as_tooltip(as.character(spec$description %||% ""))
    if (!nzchar(lbl)) lbl <- id
    in_map[[to_dom(id)]] <- lbl
  }

  out_map <- structure(list(), names = character(0))
  for (id in output_specs$keys()) {
    spec <- as.list(output_specs$get(id))
    lbl <- as_tooltip(as.character(spec$description %||% ""))
    if (!nzchar(lbl)) lbl <- id
    out_map[[to_dom(id)]] <- lbl
  }

  list(has_registry = TRUE, inputs = in_map, outputs = out_map)
}

enrich_covered_elements <- function(raw_shiny_elements, input_snap, module_id) {
  ns_prefix <- input_snap$ns_prefix
  strip_ns <- function(dom_id) {
    dom_id <- as.character(dom_id %||% "")
    if (nzchar(ns_prefix) && startsWith(dom_id, ns_prefix)) {
      substr(dom_id, nchar(ns_prefix) + 1L, nchar(dom_id))
    } else {
      dom_id
    }
  }

  # Inside a shidashi module, strictly keep only registered inputs/outputs.
  input_specs <- NULL
  output_specs <- NULL
  has_registry <- FALSE
  if (length(module_id) == 1L && nzchar(module_id) && !is.null(get_shidashi_globals())) {
    input_specs <- tryCatch(globals_get_module_input_specs(module_id), error = function(e) NULL)
    output_specs <- tryCatch(globals_get_module_output_specs(module_id), error = function(e) NULL)
    has_registry <- !is.null(input_specs) && !is.null(output_specs)
  }

  raw_inputs <- raw_shiny_elements$inputs %||% list()
  if (is.data.frame(raw_inputs)) {
    raw_inputs <- lapply(seq_len(nrow(raw_inputs)), function(i) as.list(raw_inputs[i, , drop = FALSE]))
  }
  inputs_out <- list()
  for (item in raw_inputs) {
    dom_id <- as.character(item$dom_id %||% "")
    input_id <- strip_ns(dom_id)

    spec <- NULL
    if (has_registry) {
      if (!nzchar(input_id) || !input_specs$has(input_id)) {
        next
      }
      spec <- as.list(input_specs$get(input_id))
    }

    is_pwd <- isTRUE(item$is_password) ||
      dom_id %in% input_snap$exclude_set ||
      input_id %in% input_snap$exclude_set

    val <- if (is_pwd) {
      "[redacted]"
    } else if (input_id %in% names(input_snap$inputs)) {
      input_snap$inputs[[input_id]]
    } else if (dom_id %in% names(input_snap$extra_root_inputs)) {
      input_snap$extra_root_inputs[[dom_id]]
    } else {
      NULL
    }

    desc <- if (!is.null(spec)) as.character(spec$description %||% "") else ""
    dom_lbl <- trimws(as.character(item$label %||% ""))
    lbl <- if (nzchar(dom_lbl)) {
      dom_lbl
    } else if (nzchar(as_tooltip(desc))) {
      as_tooltip(desc)
    } else {
      input_id
    }

    inputs_out[[length(inputs_out) + 1L]] <- drop_null(list(
      dom_id = dom_id,
      input_id = input_id,
      relation = as.character(item$relation %||% "intersects"),
      binding = as.character(item$binding %||% ""),
      tag_name = as.character(item$tag_name %||% ""),
      label = lbl,
      css_selector = as.character(item$css_selector %||% ""),
      value = val,
      description = if (nzchar(desc)) desc else NULL,
      hint = if (!is.null(spec)) as.character(spec$hint %||% "") else NULL
    ))
  }

  raw_outputs <- raw_shiny_elements$outputs %||% list()
  if (is.data.frame(raw_outputs)) {
    raw_outputs <- lapply(seq_len(nrow(raw_outputs)), function(i) as.list(raw_outputs[i, , drop = FALSE]))
  }
  outputs_out <- list()
  for (item in raw_outputs) {
    dom_id <- as.character(item$dom_id %||% "")
    output_id <- strip_ns(dom_id)

    spec <- NULL
    if (has_registry) {
      if (!nzchar(output_id) || !output_specs$has(output_id)) {
        next
      }
      spec <- as.list(output_specs$get(output_id))
    }

    desc <- if (!is.null(spec)) as.character(spec$description %||% "") else ""
    dom_lbl <- trimws(as.character(item$label %||% ""))
    lbl <- if (nzchar(as_tooltip(desc))) {
      as_tooltip(desc)
    } else if (nzchar(dom_lbl)) {
      dom_lbl
    } else {
      output_id
    }

    outputs_out[[length(outputs_out) + 1L]] <- drop_null(list(
      dom_id = dom_id,
      output_id = output_id,
      relation = as.character(item$relation %||% "intersects"),
      binding = as.character(item$binding %||% ""),
      tag_name = as.character(item$tag_name %||% ""),
      label = lbl,
      css_selector = as.character(item$css_selector %||% ""),
      text_preview = as.character(item$text_preview %||% ""),
      recalculating = isTRUE(item$recalculating),
      has_error = isTRUE(item$has_error),
      description = if (nzchar(desc)) desc else NULL
    ))
  }

  list(inputs = inputs_out, outputs = outputs_out)
}

# Write capture assets (content.html, content.md, screenshot.png, figures/,
# tables/) into `comment_dir` and return updated manifest/previews.
write_comment_capture_assets <- function(comment_dir, payload, clean_existing = FALSE) {
  if (isTRUE(clean_existing)) {
    for (old_file in c("content.html", "content.md", "screenshot.png")) {
      fp <- file.path(comment_dir, old_file)
      if (file.exists(fp)) unlink(fp)
    }
    for (old_dir in c("figures", "tables")) {
      dp <- file.path(comment_dir, old_dir)
      if (dir.exists(dp)) unlink(dp, recursive = TRUE)
    }
  }

  sel <- payload$selection %||% list()
  sel_text <- as.character(sel$text %||% "")
  sel_html <- as.character(sel$html %||% "")
  sel_md <- as.character(sel$markdown %||% "")

  files_manifest <- list(meta = "meta.json")

  if (nzchar(sel_html)) {
    write_text_atomic(file.path(comment_dir, "content.html"), sel_html)
    files_manifest$content_html <- "content.html"
  }
  if (nzchar(sel_md)) {
    write_text_atomic(file.path(comment_dir, "content.md"), sel_md)
    files_manifest$content_md <- "content.md"
  }

  # Write selection screenshot.png
  shot <- payload$screenshot
  if (is.list(shot) && is.character(shot$data_base64) &&
      length(shot$data_base64) == 1L && nzchar(shot$data_base64)) {
    raw_shot <- tryCatch(jsonlite::base64_dec(shot$data_base64), error = function(e) NULL)
    if (is.raw(raw_shot) && length(raw_shot) > 0L) {
      write_bytes_atomic(file.path(comment_dir, "screenshot.png"), raw_shot)
      files_manifest$screenshot <- "screenshot.png"
    }
  }

  # Write visible figure attachments into figures/
  raw_figs <- payload$figures %||% list()
  fig_files <- character(0)
  if (length(raw_figs)) {
    for (i in seq_along(raw_figs)) {
      fig <- raw_figs[[i]]
      if (!is.list(fig) || !is.character(fig$data_base64) || !nzchar(fig$data_base64)) next
      raw_bytes <- tryCatch(jsonlite::base64_dec(fig$data_base64), error = function(e) NULL)
      if (!is.raw(raw_bytes) || !length(raw_bytes)) next
      stem <- sanitize_file_stem(fig$name, fallback = sprintf("fig_%02d", i))
      rel <- file.path("figures", sprintf("figure-%02d-%s.png", length(fig_files) + 1L, stem))
      write_bytes_atomic(file.path(comment_dir, rel), raw_bytes)
      fig_files <- c(fig_files, rel)
    }
  }
  if (length(fig_files)) {
    files_manifest$figures <- as.list(unname(fig_files))
  }

  # Write visible tables into tables/*.csv + keep concise Markdown preview
  raw_tables <- payload$tables %||% list()
  tbl_files <- character(0)
  tbl_previews <- list()
  if (length(raw_tables)) {
    for (i in seq_along(raw_tables)) {
      tbl <- raw_tables[[i]]
      if (!is.list(tbl)) next
      headers <- as.character(unlist(tbl$headers %||% list()))
      rows <- lapply(tbl$rows %||% list(), function(r) as.character(unlist(r)))
      if (!length(headers) && !length(rows)) next
      stem <- sanitize_file_stem(tbl$name, fallback = sprintf("tbl_%02d", i))
      rel <- file.path("tables", sprintf("table-%02d-%s.csv", length(tbl_files) + 1L, stem))
      csv_text <- format_table_csv(headers, rows)
      write_text_atomic(file.path(comment_dir, rel), csv_text)
      tbl_files <- c(tbl_files, rel)
      tbl_previews[[length(tbl_previews) + 1L]] <- list(
        file = rel,
        source_selector = as.character(tbl$source_selector %||% ""),
        total_rows = as.integer(tbl$total_rows %||% length(rows)),
        total_cols = as.integer(tbl$total_cols %||% length(headers)),
        markdown_preview = format_table_md_preview(headers, rows, max_rows = 20L)
      )
    }
  }
  if (length(tbl_files)) {
    files_manifest$tables <- as.list(unname(tbl_files))
  }

  preview <- trimws(gsub("[[:space:]]+", " ", sel_text))
  if (nchar(preview) > 200L) {
    preview <- paste0(substr(preview, 1L, 197L), "...")
  }

  anchor <- drop_null(list(
    mode = as.character(sel$mode %||% "range"),
    css_selector = as.character(sel$css_selector %||% ""),
    opening_tag = as.character(sel$opening_tag %||% ""),
    text_quote = sel$text_quote %||% NULL
  ))

  list(
    files = files_manifest,
    table_previews = tbl_previews,
    selection_preview = preview,
    anchor = anchor
  )
}

# Session-scoped HTTP handler serving screenshot.png directly from disk (zero RAM)
comment_screenshot_http_handler <- function(store, req) {
  qs <- shiny::parseQueryString(req$QUERY_STRING %||% "")
  id <- as.character(qs$id %||% "")[1L]
  if (!is_valid_comment_id(id)) {
    return(shiny::httpResponse(
      status = 400L,
      content_type = "text/plain",
      content = "Invalid comment ID"
    ))
  }
  fp <- file.path(store$path, id, "screenshot.png")
  if (!file.exists(fp)) {
    return(shiny::httpResponse(
      status = 404L,
      content_type = "text/plain",
      content = "Screenshot not found"
    ))
  }
  sz <- file.info(fp)$size
  raw_bytes <- if (is.finite(sz) && sz > 0) readBin(fp, what = "raw", n = sz) else raw(0)
  shiny::httpResponse(
    status = 200L,
    content_type = "image/png",
    content = raw_bytes,
    headers = list("Cache-Control" = "no-cache")
  )
}

register_comment_screenshot_endpoint <- function(session, store) {
  tryCatch(
    session$registerDataObj(
      name = "shidashi_comment_img",
      data = store,
      filterFunc = comment_screenshot_http_handler
    ),
    error = function(e) NULL
  )
}

# ---- Disk-backed CommentStore ----

#' Create or Open a Disk-Backed Comment Store
#'
#' @description
#' Creates a lightweight, reactive store backed by self-contained comment
#' folders under \code{path}
#' (\file{comment-\{yymmddTHHMMSS\}-\{rand4\}/}). Only lightweight comment
#' summaries are kept in memory; full HTML, Markdown, screenshots, figure
#' attachments, table CSVs, and input snapshots remain on disk.
#'
#' @param path character string; directory where \file{comment-*/} folders
#'   and \file{tags.json} are stored.
#' @param tags character vector of preset tags to make available in the UI.
#' @return A \code{shidashi_comment_store} environment.
#' @export
comment_store <- function(path, tags = character()) {
  if (!is.character(path) || length(path) != 1L || is.na(path) || !nzchar(path)) {
    stop("`path` must be a non-empty directory path.", call. = FALSE)
  }
  store <- new.env(parent = emptyenv())
  store$path <- normalize_comment_path(path)
  store$summaries <- new_fastmap()
  store$tags <- normalize_comment_tags(tags)
  store$version <- shiny::reactiveVal(0L)
  # token -> session comment state env (holds session, module_id, digest, app_token, push_sync)
  store$sessions <- new_fastmap()

  save_tags_disk <- function() {
    dir.create(store$path, recursive = TRUE, showWarnings = FALSE)
    tags_path <- file.path(store$path, "tags.json")
    json <- jsonlite::toJSON(
      list(tags = as.list(unname(store$tags))),
      auto_unbox = TRUE, pretty = TRUE
    )
    write_text_atomic(tags_path, as.character(json))
  }

  load_one_summary <- function(comment_dir) {
    meta_path <- file.path(comment_dir, "meta.json")
    meta <- NULL
    if (file.exists(meta_path)) {
      meta <- tryCatch(
        jsonlite::fromJSON(meta_path, simplifyVector = FALSE),
        error = function(e) NULL
      )
    }
    if (!is.list(meta)) {
      # Fallback: parse YAML frontmatter from context.md
      ctx_path <- file.path(comment_dir, "context.md")
      if (file.exists(ctx_path)) {
        lines <- tryCatch(readLines(ctx_path, n = 80L, warn = FALSE), error = function(e) character(0))
        delim <- which(trimws(lines) == "---")
        if (length(delim) >= 2L) {
          fm <- tryCatch(
            yaml::yaml.load(paste(lines[(delim[1L] + 1L):(delim[2L] - 1L)], collapse = "\n")),
            error = function(e) NULL
          )
          if (is.list(fm)) {
            meta <- list(
              id = fm$id %||% basename(comment_dir),
              author = fm$author %||% "unknown",
              created_at = fm$created_at %||% "",
              updated_at = fm$updated_at %||% fm$created_at %||% "",
              module_id = fm$module_id %||% NULL,
              session_token = fm$session_token %||% NULL,
              digest = fm$digest %||% default_comment_digest(),
              comment = "",
              tags = fm$tags %||% list(),
              context = list(module_id = fm$module_id),
              anchor = list(mode = fm$selection_mode %||% "range", css_selector = fm$css_selector %||% ""),
              files = fm$files %||% list()
            )
          }
        }
      }
    }
    if (!is.list(meta) || !is_valid_comment_id(meta$id %||% basename(comment_dir))) {
      return(NULL)
    }
    meta$id <- meta$id %||% basename(comment_dir)
    make_comment_summary(meta, comment_dir)
  }

  store$reload <- function() {
    store$summaries$reset()
    loaded_tags <- store$tags
    if (dir.exists(store$path)) {
      tags_path <- file.path(store$path, "tags.json")
      if (file.exists(tags_path)) {
        tj <- tryCatch(jsonlite::fromJSON(tags_path, simplifyVector = FALSE), error = function(e) NULL)
        if (is.list(tj) && length(tj$tags)) {
          loaded_tags <- merge_comment_tags(loaded_tags, tj$tags)
        }
      }
      dirs <- sort(list.dirs(store$path, full.names = TRUE, recursive = FALSE), decreasing = TRUE)
      for (d in dirs) {
        bn <- basename(d)
        if (!is_valid_comment_id(bn)) next
        s <- load_one_summary(d)
        if (!is.null(s)) {
          store$summaries$set(s$id, s)
          loaded_tags <- merge_comment_tags(loaded_tags, s$tags)
        }
      }
    }
    store$tags <- loaded_tags
    invisible(store)
  }

  store$list_summaries <- function(module_id = NULL, tags = NULL,
                                   digest = NULL, archived = NULL,
                                   current_app_token = NULL) {
    items <- store$summaries$as_list()
    if (!length(items)) return(list())
    # Sort newest first by created_at / id
    ord <- order(vapply(items, function(x) as.character(x$created_at %||% x$id), ""), decreasing = TRUE)
    items <- unname(items[ord])

    if (!is.null(module_id) && !identical(module_id, "all")) {
      if (length(module_id) == 1L && nzchar(module_id)) {
        items <- Filter(function(x) identical(x$module_id, module_id), items)
      }
    }
    if (!is.null(digest) && !is_wildcard_digest(digest)) {
      if (is.character(digest) && length(digest) == 1L && !is.na(digest) && nzchar(digest)) {
        items <- Filter(function(x) identical(x$digest, digest), items)
      }
    }
    if (!is.null(archived) && is.logical(archived) && length(archived) == 1L && !is.na(archived)) {
      items <- Filter(function(x) {
        is_arch <- is.null(current_app_token) || !identical(x$session_token, current_app_token)
        identical(is_arch, archived)
      }, items)
    }
    if (length(tags)) {
      want <- tolower(normalize_comment_tags(tags))
      items <- Filter(function(x) any(tolower(x$tags) %in% want), items)
    }
    if (!is.null(current_app_token)) {
      items <- lapply(items, function(x) {
        x$archived <- !identical(x$session_token, current_app_token)
        x
      })
    }
    items
  }

  store$broadcast_sync <- function() {
    for (tok in store$sessions$keys()) {
      st_env <- store$sessions$get(tok)
      if (!is.environment(st_env) || is.null(st_env$session)) {
        store$sessions$remove(tok)
        next
      }
      closed <- tryCatch(isTRUE(st_env$session$isClosed()), error = function(e) TRUE)
      if (closed) {
        store$sessions$remove(tok)
        next
      }
      if (isTRUE(st_env$enabled) && is.function(st_env$push_sync)) {
        tryCatch(st_env$push_sync(), error = function(e) {})
      }
    }
    invisible()
  }

  store$bump <- function() {
    store$version(shiny::isolate(store$version()) + 1L)
  }

  store$add_tags <- function(new_tags) {
    merged <- merge_comment_tags(store$tags, new_tags)
    if (!identical(merged, store$tags)) {
      store$tags <- merged
      if (dir.exists(store$path)) {
        save_tags_disk()
      }
      store$bump()
      store$broadcast_sync()
    }
    invisible(store$tags)
  }

  store$add <- function(payload, session, opts = list(),
                        digest = NULL, app_token = NULL, author = NULL,
                        state_content = NULL) {
    now <- Sys.time()
    now_iso <- format_iso_time(now)
    dir.create(store$path, recursive = TRUE, showWarnings = FALSE)
    id <- new_comment_id(store$path, time = now)
    comment_dir <- file.path(store$path, id)
    dir.create(comment_dir, recursive = TRUE, showWarnings = FALSE)

    comment_text <- trimws(paste(as.character(payload$comment %||% ""), collapse = "\n"))
    # Tags the person chose, then the ones `auto_tags` adds (new comments
    # only: `update()` never re-adds a tag the person removed)
    tags <- normalize_comment_tags(c(
      payload$tags,
      evaluate_auto_tags(opts$auto_tags, session)
    ))

    module_id <- resolve_session_module_id(session)
    mod_info <- if (length(module_id) == 1L && nzchar(module_id)) {
      tryCatch(current_module(session = session), error = function(e) NULL)
    } else {
      NULL
    }
    resolved_digest <- if (is_wildcard_digest(digest)) {
      WILDCARD_COMMENT_DIGEST
    } else if (is.character(digest) && length(digest) == 1L && !is.na(digest) && nzchar(digest)) {
      digest
    } else {
      default_comment_digest()
    }
    # The content that generated the digest: `null` for the wildcard, `{}`
    # when there is no state
    resolved_content <- if (identical(resolved_digest, WILDCARD_COMMENT_DIGEST)) {
      NULL
    } else if (is.null(state_content)) {
      structure(list(), names = character(0))
    } else {
      state_content
    }
    resolved_token <- app_token %||% globals_get_app_session_token(session)
    resolved_author <- if (is.character(author) && length(author) == 1L && nzchar(trimws(author))) {
      trimws(author)
    } else {
      resolve_comment_author()
    }

    pwd_ids <- as.character(unlist(payload$password_input_ids %||% list()))
    input_snap <- snapshot_session_inputs(
      session = session,
      exclude_inputs = opts$exclude_inputs %||% character(),
      password_dom_ids = pwd_ids
    )
    covered <- enrich_covered_elements(
      raw_shiny_elements = payload$shiny_elements %||% list(),
      input_snap = input_snap,
      module_id = module_id
    )
    dev_ctx <- evaluate_developer_context(opts$context, session)
    captured <- write_comment_capture_assets(comment_dir, payload, clean_existing = FALSE)

    ui_ctx <- payload$ui_context %||% list()
    shared_id <- tryCatch(globals_get_shared_id(session), error = function(e) NULL)

    meta <- list(
      id = id,
      author = resolved_author,
      created_at = now_iso,
      updated_at = now_iso,
      module_id = module_id,
      session_token = resolved_token,
      digest = resolved_digest,
      state_content = resolved_content,
      comment = comment_text,
      tags = as.list(unname(tags)),
      developer_context = dev_ctx,
      selection_preview = captured$selection_preview,
      context = drop_null(list(
        module_id = module_id,
        module_label = mod_info$label %||% NULL,
        session_token = resolved_token,
        shiny_session_token = session$token %||% NULL,
        shared_id = shared_id,
        url_search = as.character(ui_ctx$url_search %||% ""),
        theme = as.character(ui_ctx$theme %||% ""),
        card_title = ui_ctx$card_title %||% NULL,
        active_tab = ui_ctx$active_tab %||% NULL
      )),
      anchor = captured$anchor,
      shiny_elements = covered,
      inputs = input_snap$inputs,
      extra_root_inputs = input_snap$extra_root_inputs,
      table_previews = captured$table_previews,
      files = captured$files
    )

    write_text_atomic(
      file.path(comment_dir, "meta.json"),
      as.character(jsonlite::toJSON(meta, auto_unbox = TRUE, null = "null",
                                    pretty = TRUE, force = TRUE))
    )
    write_text_atomic(
      file.path(comment_dir, "context.md"),
      render_comment_context_md(meta)
    )

    # Update lightweight index & tags
    store$tags <- merge_comment_tags(store$tags, tags)
    save_tags_disk()

    summary <- make_comment_summary(meta, comment_dir)
    store$summaries$set(id, summary)
    store$bump()
    store$broadcast_sync()

    if (is.function(opts$on_comment)) {
      tryCatch(
        opts$on_comment(meta, "add", session),
        error = function(e) {
          warning("[shidashi] on_comment callback failed: ", conditionMessage(e), call. = FALSE)
        }
      )
    }
    invisible(summary)
  }

  store$update <- function(id, comment = NULL, tags = NULL,
                           refresh_snapshot = FALSE, payload = NULL,
                           session = NULL, app_token = NULL, opts = list()) {
    if (!is_valid_comment_id(id)) {
      stop("Invalid comment ID: ", as.character(id)[1L], call. = FALSE)
    }
    comment_dir <- file.path(store$path, id)
    meta_path <- file.path(comment_dir, "meta.json")
    if (!file.exists(meta_path)) {
      stop("Comment not found on disk: ", id, call. = FALSE)
    }

    meta <- jsonlite::fromJSON(meta_path, simplifyVector = FALSE)
    if (!is.null(comment)) {
      meta$comment <- trimws(paste(as.character(comment), collapse = "\n"))
    }

    # Cross-module and archived edits may update comment text and tags only
    # (preserving the original UI snapshot); only Open comments in the same
    # module may refresh screenshot/inputs.
    if (!is.null(tags)) {
      norm_tags <- normalize_comment_tags(tags)
      meta$tags <- as.list(unname(norm_tags))
      store$tags <- merge_comment_tags(store$tags, norm_tags)
      save_tags_disk()
    }

    saved_mod <- meta$module_id %||% meta$context$module_id %||% NULL
    active_mod <- if (!is.null(session)) resolve_session_module_id(session) else NULL
    is_same_module <- is.null(session) || is.null(saved_mod) || is.null(active_mod) ||
      identical(saved_mod, active_mod)

    saved_token <- meta$session_token %||% meta$context$session_token %||% NULL
    resolved_token <- app_token %||% if (!is.null(session)) globals_get_app_session_token(session) else NULL
    is_open <- !is.null(resolved_token) && identical(saved_token, resolved_token)

    if (isTRUE(refresh_snapshot) && is_open && is_same_module && is.list(payload) && !is.null(session)) {
      module_id <- meta$module_id %||% meta$context$module_id %||% resolve_session_module_id(session)
      pwd_ids <- as.character(unlist(payload$password_input_ids %||% list()))
      input_snap <- snapshot_session_inputs(
        session = session,
        exclude_inputs = opts$exclude_inputs %||% character(),
        password_dom_ids = pwd_ids
      )
      covered <- enrich_covered_elements(
        raw_shiny_elements = payload$shiny_elements %||% list(),
        input_snap = input_snap,
        module_id = module_id
      )
      dev_ctx <- evaluate_developer_context(opts$context, session)
      captured <- write_comment_capture_assets(comment_dir, payload, clean_existing = TRUE)

      meta$developer_context <- dev_ctx
      meta$selection_preview <- captured$selection_preview
      if (!nzchar(meta$anchor$css_selector %||% "") && nzchar(captured$anchor$css_selector %||% "")) {
        meta$anchor <- captured$anchor
      }
      meta$shiny_elements <- covered
      meta$inputs <- input_snap$inputs
      meta$extra_root_inputs <- input_snap$extra_root_inputs
      meta$table_previews <- captured$table_previews
      meta$files <- captured$files
      ui_ctx <- payload$ui_context %||% list()
      if (length(ui_ctx)) {
        meta$context$theme <- as.character(ui_ctx$theme %||% meta$context$theme %||% "")
        if (!is.null(ui_ctx$card_title)) meta$context$card_title <- ui_ctx$card_title
        if (!is.null(ui_ctx$active_tab)) meta$context$active_tab <- ui_ctx$active_tab
      }
    }

    meta$updated_at <- format_iso_time(Sys.time())

    # Atomically update meta.json and regenerate context.md
    write_text_atomic(
      meta_path,
      as.character(jsonlite::toJSON(meta, auto_unbox = TRUE, null = "null",
                                    pretty = TRUE, force = TRUE))
    )
    write_text_atomic(
      file.path(comment_dir, "context.md"),
      render_comment_context_md(meta)
    )

    summary <- make_comment_summary(meta, comment_dir)
    store$summaries$set(id, summary)
    store$bump()
    store$broadcast_sync()

    if (is.function(opts$on_comment)) {
      tryCatch(
        opts$on_comment(meta, "update", session),
        error = function(e) {
          warning("[shidashi] on_comment callback failed: ", conditionMessage(e), call. = FALSE)
        }
      )
    }
    invisible(summary)
  }

  store$delete <- function(id, session = NULL, opts = list()) {
    if (!is_valid_comment_id(id)) {
      stop("Invalid comment ID: ", as.character(id)[1L], call. = FALSE)
    }
    comment_dir <- file.path(store$path, id)
    if (dir.exists(comment_dir)) {
      unlink(comment_dir, recursive = TRUE)
    }
    store$summaries$remove(id)
    store$bump()
    store$broadcast_sync()

    if (is.function(opts$on_comment)) {
      tryCatch(
        opts$on_comment(list(id = id, path = comment_dir), "delete", session),
        error = function(e) {
          warning("[shidashi] on_comment callback failed: ", conditionMessage(e), call. = FALSE)
        }
      )
    }
    invisible(TRUE)
  }

  store$read <- function(id) {
    if (!is_valid_comment_id(id)) {
      stop("Invalid comment ID: ", as.character(id)[1L], call. = FALSE)
    }
    comment_dir <- file.path(store$path, id)
    meta_path <- file.path(comment_dir, "meta.json")
    if (!file.exists(meta_path)) {
      return(NULL)
    }
    meta <- jsonlite::fromJSON(meta_path, simplifyVector = FALSE)
    read_if <- function(rel) {
      if (!length(rel) || !nzchar(rel)) return(NULL)
      fp <- file.path(comment_dir, rel)
      if (!file.exists(fp)) return(NULL)
      paste(readLines(fp, warn = FALSE, encoding = "UTF-8"), collapse = "\n")
    }
    meta$path <- comment_dir
    meta$context_md <- read_if("context.md")
    meta$content_html <- read_if(meta$files$content_html)
    meta$content_md <- read_if(meta$files$content_md)
    if (nzchar(meta$files$screenshot %||% "")) {
      meta$screenshot_path <- file.path(comment_dir, meta$files$screenshot)
    }
    fig_files <- as.character(unlist(meta$files$figures %||% list()))
    meta$figure_paths <- if (length(fig_files)) file.path(comment_dir, fig_files) else character(0)
    tbl_files <- as.character(unlist(meta$files$tables %||% list()))
    meta$table_paths <- if (length(tbl_files)) file.path(comment_dir, tbl_files) else character(0)
    meta
  }

  class(store) <- c("shidashi_comment_store", "environment")
  store$reload()
  store
}

# Resolve or create a shared CommentStore for `comments_dir`
get_or_create_comment_store <- function(comments_dir, tags = character()) {
  key <- normalize_comment_path(comments_dir)
  globals <- get_shidashi_globals()
  if (is.environment(globals) && is_shidashi_fastmap(globals$comment_stores)) {
    if (globals$comment_stores$has(key)) {
      st <- globals$comment_stores$get(key)
      if (length(tags)) {
        st$tags <- merge_comment_tags(st$tags, tags)
      }
      return(st)
    }
    st <- comment_store(path = key, tags = tags)
    globals$comment_stores$set(key, st)
    return(st)
  }
  comment_store(path = key, tags = tags)
}

# ---- Public API ----

#' Standalone HTML Dependency for Shiny UI Commenting
#'
#' @description
#' Returns an \code{\link[htmltools]{htmlDependency}} loading the standalone
#' commenting script and stylesheet. Not needed inside \pkg{shidashi} templates
#' (which already bundle the assets in \file{shidashi/js/index.js} and
#' \file{shidashi/css/shidashi.css}); useful for plain Shiny apps or automatic
#' server-side injection via \code{\link{enable_comments}()}.
#'
#' @return An \code{\link[htmltools]{htmlDependency}} object.
#' @export
use_comments <- function() {
  src_dir <- system.file(
    "builtin-templates", "bslib-bare", "www", "shidashi",
    package = "shidashi"
  )
  ver <- tryCatch(
    as.character(utils::packageVersion("shidashi")),
    error = function(e) "0.1.0"
  )
  htmltools::htmlDependency(
    name = "shidashi-comments",
    version = ver,
    src = c(file = src_dir),
    script = "js/comments-standalone.js",
    stylesheet = "css/comments-standalone.css"
  )
}

#' Enable or Manage Shiny-Injected UI Comments
#'
#' @description
#' Enables interactive, selection-based commenting and tagging on a Shiny
#' session (inside a \pkg{shidashi} dashboard module or any standalone Shiny
#' app). Users can select text or pick any visible widget, table, plot, or
#' \pkg{threeBrain} WebGL2/WebGPU canvas, click the floating \dQuote{Comment}
#' button, enter feedback, and choose or create tags.
#'
#' Each comment is stored on disk as a self-contained folder under
#' \file{comments/comment-\{yymmddTHHMMSS\}-\{rand4\}/} at the application root
#' containing \file{context.md}, \file{content.html}, \file{content.md},
#' \file{screenshot.png}, visible figure attachments (\file{figures/}), visible
#' tables (\file{tables/}), and \file{meta.json}. Only lightweight summaries
#' are kept in memory, and screenshots are streamed directly from disk on
#' demand.
#'
#' Comments are filtered automatically by the \code{\link[digest]{digest}()}
#' hash of \code{state_key} (defaulting to \code{digest::digest(list())}),
#' sharing comments across modules that produce the same state digest (include
#' \code{module_id} in \code{state_key} to isolate per module). The names of
#' named lists are sorted before hashing, so \code{list(a = 1, b = 2)} and
#' \code{list(b = 2, a = 1)} give the same digest. The value that generated
#' the digest is saved next to it in \file{meta.json} as
#' \code{state_content}: an empty object when there is no state, and
#' \code{null} for the wildcard. Passing
#' \code{state_key = NA} (or a reactive returning \code{NA}) acts as a wildcard
#' filter that shows comments from all digests (useful for summary or
#' meta-analysis modules). Cross-module comments only allow editing the comment
#' text and tags (never re-capturing screenshots or inputs). Comments created
#' during the current application launch (matching the token created by
#' \code{\link{init_app}()}) appear as \emph{Open}; comments from previous
#' launches automatically appear as \emph{Archived}. To prevent overcrowded UIs,
#' the comments panel and page overlays show at most
#' \code{template_settings$get("max_comments", 40L)} comments by default (set
#' \code{template_settings$set(max_comments = ...)} to change, or \code{Inf} for
#' unlimited).
#'
#' @param session Shiny session (defaults to
#'   \code{shiny::getDefaultReactiveDomain()}).
#' @param tags character vector of preset tags shown in the tag selector.
#'   Merged with any tags already saved on disk.
#' @param state_key optional Shiny \code{\link[shiny]{reactive}()} expression
#'   or function \code{function()} / \code{function(session)} returning a state
#'   object (for example \code{list(subject = input$subject)}), or \code{NA}.
#'   Its value is hashed via \code{\link[digest]{digest}()} to scope visible
#'   comments to matching application states; the names of named lists are
#'   sorted first (nested lists included), so the order of the names does not
#'   matter. Defaults to \code{NULL}, which
#'   uses \code{digest::digest(list())}. Pass \code{NA} (or return \code{NA}
#'   from a reactive) as a wildcard filter that matches comments with any
#'   digest.
#' @param context optional module/developer context written into
#'   \file{context.md}. May be a character string (Markdown), a named list, or
#'   a function \code{function(session)} evaluated inside \code{shiny::isolate()}
#'   when a comment is created.
#' @param storage_path optional directory path where \file{comment-*/} folders
#'   are saved. When \code{NULL} (default), reads
#'   \code{template_settings$get("comment_path", "./comments")}. Relative paths
#'   are resolved against the \pkg{shidashi} application root (or the working
#'   directory for standalone Shiny apps); absolute paths are used directly.
#' @param store optional \code{\link{comment_store}()} object to reuse directly.
#' @param capture_screenshot logical; capture \file{screenshot.png} of the
#'   selected UI region in the browser (including \pkg{threeBrain} WebGPU /
#'   WebGL2 canvases). Default \code{TRUE}.
#' @param capture_images logical; save visible figure attachments (canvases,
#'   SVGs, plot images) into \file{figures/}. Default \code{TRUE}.
#' @param capture_tables logical; save visible tables into \file{tables/*.csv}
#'   with Markdown previews in \file{context.md}. Default \code{TRUE}.
#' @param allow_element_picker logical; enable the element-picker button
#'   (\kbd{Alt+Shift+C}) for commenting on plots, canvases, and widgets.
#'   Default \code{TRUE}.
#' @param exclude_inputs character vector of Shiny input IDs to omit from
#'   recorded input snapshots (password inputs and internal \code{@...@} /
#'   \code{.clientdata_*} inputs are always excluded).
#' @param exclude_selectors character vector of CSS selectors where selection
#'   commenting is disabled.
#' @param max_html_chars integer; maximum HTML characters captured per
#'   selection (default \code{20000L}).
#' @param on_comment optional callback \code{function(record, action, session)}
#'   invoked after \code{"add"}, \code{"update"}, or \code{"delete"}.
#' @param inject \code{"auto"}, \code{TRUE}, or \code{FALSE}; whether to inject
#'   \code{\link{use_comments}()} into \code{<head>} via
#'   \code{\link[shiny]{insertUI}()}. \code{"auto"} injects automatically when
#'   running outside a \pkg{shidashi} template.
#' @param auto_tags optional tags added to every new comment, on top of the
#'   ones the person chose (for example the subject or project the comment is
#'   about, so that comments can be filtered by it). A character vector, or a
#'   function \code{function()} / \code{function(session)} returning one,
#'   evaluated inside \code{shiny::isolate()} when a comment is created.
#'   Editing a comment never adds them back, so a person may remove them.
#' @param enabled logical; whether comments are enabled for this session.
#'   Defaults to \code{comments_enabled(session = session)}, which honors
#'   \code{template_settings$get("enable_comments", TRUE)} and per-module
#'   \code{enable_comments: no} overrides in \file{modules.yaml}. When
#'   \code{FALSE}, commenting is disabled on the session without initializing
#'   storage or observers.
#' @param root_path optional project root path for \code{comments_enabled()}.
#' @param id character string; comment ID for \code{read_comment()}.
#' @param module_id optional module ID filter for \code{get_comments()} or
#'   target module for \code{comments_enabled()}. In \code{get_comments()},
#'   \code{NULL} (default) or \code{"all"} includes comments from all modules.
#' @param digest optional state digest filter for \code{get_comments()};
#'   defaults to the active session's current state digest, or pass \code{NA} /
#'   \code{"all"} to include all digests.
#' @param archived optional logical filter for \code{get_comments()}
#'   (\code{FALSE} for Open comments only, \code{TRUE} for Archived only,
#'   \code{NULL} for both).
#'
#' @return
#' \code{comments_enabled} returns \code{TRUE} or \code{FALSE}.
#' \code{enable_comments} returns the active \code{shidashi_comment_store}
#' invisibly (or \code{NULL} invisibly when \code{enabled} is \code{FALSE}).
#' \code{get_comments} returns a list of lightweight comment summaries
#' (reactive). \code{read_comment} loads the full record and file contents from
#' disk for a single comment ID. \code{get_comment_tags} returns the character
#' vector of available tags (reactive).
#'
#' @name comments
#' @export
comments_enabled <- function(
  session = shiny::getDefaultReactiveDomain(),
  module_id = NULL,
  root_path = NULL
) {
  # 1. App-level flag from template_settings (enabled by default)
  app_flag <- template_settings$get("enable_comments", default = TRUE)
  if (!parse_enable_flag(app_flag, default = TRUE)) {
    return(FALSE)
  }

  # 2. Module-level override in modules.yaml (default TRUE when missing)
  mod_id <- module_id
  if (!length(mod_id) || !nzchar(mod_id)) {
    mod_id <- resolve_session_module_id(session)
  }
  if (!length(mod_id) || !nzchar(mod_id)) {
    env <- parent.frame()
    if (exists(".module_id", envir = env, inherits = TRUE)) {
      mod_id <- get(".module_id", envir = env, inherits = TRUE)
    }
  }
  if (!length(mod_id) || !nzchar(mod_id)) {
    return(TRUE)
  }

  root <- root_path
  if (!length(root) || !nzchar(root)) {
    root <- template_settings$get("root_path", default = NULL)
    if ((!length(root) || !nzchar(root)) && !is.null(get_shidashi_globals())) {
      root <- tryCatch(template_root(), error = function(e) NULL)
    }
  }
  if (!length(root) || !nzchar(root) || !dir.exists(root)) {
    return(TRUE)
  }

  modules_yaml <- file.path(root, "modules.yaml")
  if (file.exists(modules_yaml)) {
    settings <- tryCatch(yaml::read_yaml(modules_yaml), error = function(e) NULL)
    if (is.list(settings)) {
      if (!is.null(settings$enable_comments) &&
          !parse_enable_flag(settings$enable_comments, default = TRUE)) {
        return(FALSE)
      }
      mod_entry <- settings$modules[[mod_id]]
      if (is.list(mod_entry) && !is.null(mod_entry$enable_comments)) {
        return(parse_enable_flag(mod_entry$enable_comments, default = TRUE))
      }
    }
  }

  per_mod_yaml <- file.path(root, "modules", mod_id, "module.yaml")
  if (file.exists(per_mod_yaml)) {
    mod_cfg <- tryCatch(yaml::read_yaml(per_mod_yaml), error = function(e) NULL)
    if (is.list(mod_cfg) && !is.null(mod_cfg$enable_comments)) {
      return(parse_enable_flag(mod_cfg$enable_comments, default = TRUE))
    }
  }

  TRUE
}

#' @rdname comments
#' @export
enable_comments <- function(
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
) {
  if (is.null(session)) {
    stop("shidashi::enable_comments() must be called inside a Shiny server context.", call. = FALSE)
  }

  if (!parse_enable_flag(enabled, default = TRUE)) {
    disable_comments(session = session)
    return(invisible(NULL))
  }

  root_session <- tryCatch(session$rootScope(), error = function(e) session)
  comments_dir <- if (!is.null(store)) store$path else resolve_comments_dir(storage_path, session)
  active_store <- if (!is.null(store)) {
    if (length(tags)) store$tags <- merge_comment_tags(store$tags, tags)
    store
  } else {
    get_or_create_comment_store(comments_dir, tags = tags)
  }

  opts <- list(
    context = context,
    exclude_inputs = as.character(exclude_inputs),
    on_comment = on_comment,
    auto_tags = auto_tags
  )

  module_id <- resolve_session_module_id(session)
  app_token <- globals_get_app_session_token(session)

  initial_state <- tryCatch(
    shiny::isolate(compute_comment_digest(state_key, session)),
    error = function(e) compute_comment_digest(NULL)
  )
  initial_digest <- initial_state$digest

  # Attach store, state & options on session$userData
  token <- session$token %||% rand_string(8L)
  state <- session$userData[["@shidashi_comments@"]]
  if (!is.environment(state)) {
    state <- new.env(parent = emptyenv())
    session$userData[["@shidashi_comments@"]] <- state
  }
  # Detach from a previous store if switching stores on re-enable
  if (is.environment(state$store) && !identical(state$store, active_store)) {
    state$store$sessions$remove(token)
    state$screenshot_url <- NULL
  }

  state$session <- session
  state$store <- active_store
  state$opts <- opts
  state$module_id <- module_id
  state$app_token <- app_token
  state$state_key <- state_key
  state$digest <- initial_digest
  state$state_content <- initial_state$content
  if (!is.function(state$digest_val)) {
    state$digest_val <- shiny::reactiveVal(initial_digest)
  } else {
    state$digest_val(initial_digest)
  }
  state$enabled <- TRUE

  # Register disk-streamed screenshot endpoint once per session/store
  if (is.null(state$screenshot_url)) {
    state$screenshot_url <- register_comment_screenshot_endpoint(session, active_store)
  }

  filtered_wire_comments <- function() {
    summaries <- active_store$list_summaries(
      digest = state$digest
    )
    lapply(summaries, summary_to_wire, current_app_token = state$app_token)
  }

  wire_digest <- function() {
    if (is_wildcard_digest(state$digest)) WILDCARD_COMMENT_DIGEST else state$digest
  }

  sync_payload <- function() {
    reg_io <- get_registered_io_map(session, state$module_id)
    drop_null(list(
      tags = as.list(unname(active_store$tags)),
      comments = filtered_wire_comments(),
      digest = wire_digest(),
      current_module_id = state$module_id,
      max_comments = resolve_max_comments(),
      has_registry = isTRUE(reg_io$has_registry),
      registered_inputs = reg_io$inputs,
      registered_outputs = reg_io$outputs
    ))
  }

  config_payload <- function() {
    reg_io <- get_registered_io_map(session, state$module_id)
    drop_null(list(
      enabled = TRUE,
      tags = as.list(unname(active_store$tags)),
      comments = filtered_wire_comments(),
      digest = wire_digest(),
      current_module_id = state$module_id,
      author = resolve_comment_author(),
      screenshot_url_base = state$screenshot_url,
      has_registry = isTRUE(reg_io$has_registry),
      registered_inputs = reg_io$inputs,
      registered_outputs = reg_io$outputs,
      allow_element_picker = isTRUE(allow_element_picker),
      capture_screenshot = isTRUE(capture_screenshot),
      capture_images = isTRUE(capture_images),
      capture_tables = isTRUE(capture_tables),
      exclude_selectors = as.list(unname(as.character(exclude_selectors))),
      max_html_chars = as.integer(max_html_chars)[1L],
      max_comments = resolve_max_comments()
    ))
  }

  state$push_sync <- function() {
    if (isTRUE(state$enabled)) {
      session$sendCustomMessage("shidashi.comments_sync", sync_payload())
    }
  }
  state$config_fn <- config_payload
  active_store$sessions$set(token, state)

  # Destroy previous comment observers on this session if re-enabled
  for (obs_name in c("action_obs", "ready_obs", "state_obs")) {
    old_obs <- state[[obs_name]]
    if (inherits(old_obs, "Observer")) {
      tryCatch({
        old_obs$suspend()
        old_obs$destroy()
      }, error = function(e) {})
      state[[obs_name]] <- NULL
    }
  }

  # Reactive state observer: re-computes digest and pushes filtered comments
  if (is.function(state_key)) {
    state$state_obs <- safe_observe({
      new_state <- compute_comment_digest(state$state_key, session)
      if (!identical(new_state$digest, state$digest)) {
        state$digest <- new_state$digest
        state$state_content <- new_state$content
        state$digest_val(new_state$digest)
        state$push_sync()
      }
    }, domain = session, label = "shidashi comment state key")
  }

  # Action observer: add / update / delete / add_tag
  state$action_obs <- shiny::bindEvent(
    safe_observe({
      payload <- root_session$input[["@shidashi_comment_action@"]]
      if (!is.list(payload) || !is.character(payload$action) || length(payload$action) != 1L) {
        return()
      }
      st <- state$store
      cur_opts <- state$opts
      switch(
        payload$action,
        "add" = st$add(
          payload = payload,
          session = session,
          opts = cur_opts,
          digest = state$digest,
          state_content = state$state_content,
          app_token = state$app_token
        ),
        "update" = st$update(
          id = payload$id,
          comment = payload$comment,
          tags = payload$tags,
          refresh_snapshot = isTRUE(payload$refresh_snapshot),
          payload = payload,
          session = session,
          app_token = state$app_token,
          opts = cur_opts
        ),
        "delete" = st$delete(id = payload$id, session = session, opts = cur_opts),
        "add_tag" = st$add_tags(payload$tags %||% payload$tag)
      )
    }, domain = root_session, label = "shidashi comment action"),
    root_session$input[["@shidashi_comment_action@"]],
    ignoreNULL = TRUE, ignoreInit = FALSE
  )

  # Ready observer: handles standalone insertUI scripts that finish loading after
  # enable_comments() sends its initial custom message
  state$ready_obs <- shiny::bindEvent(
    safe_observe({
      if (isTRUE(state$enabled)) {
        session$sendCustomMessage("shidashi.comments_config", state$config_fn())
      }
    }, domain = root_session, label = "shidashi comments ready"),
    root_session$input[["@shidashi_comments_ready@"]],
    ignoreNULL = TRUE, ignoreInit = FALSE
  )

  # Push fresh registered I/O map after server.R finishes registering outputs
  tryCatch(
    session$onFlushed(function() {
      if (isTRUE(state$enabled)) {
        tryCatch(state$push_sync(), error = function(e) {})
      }
    }, once = TRUE),
    error = function(e) {}
  )

  # Clean up session reference when session ends
  if (!isTRUE(state$cleanup_registered)) {
    state$cleanup_registered <- TRUE
    root_session$onSessionEnded(function() {
      if (is.environment(state$store)) {
        state$store$sessions$remove(token)
      }
    })
  }

  # Inject standalone JS/CSS when requested or outside a shidashi template
  should_inject <- isTRUE(inject) || (
    identical(inject, "auto") && is.null(get_shidashi_globals())
  )
  if (should_inject && !isTRUE(root_session$userData[["@shidashi_comments_injected@"]])) {
    root_session$userData[["@shidashi_comments_injected@"]] <- TRUE
    tryCatch(
      shiny::insertUI(
        selector = "head",
        where = "beforeEnd",
        ui = use_comments(),
        immediate = TRUE,
        session = root_session
      ),
      error = function(e) {}
    )
  }

  # Push initial configuration immediately
  session$sendCustomMessage("shidashi.comments_config", config_payload())

  invisible(active_store)
}

#' @rdname comments
#' @export
disable_comments <- function(session = shiny::getDefaultReactiveDomain()) {
  if (is.null(session)) return(invisible(NULL))
  state <- session$userData[["@shidashi_comments@"]]
  if (is.environment(state)) {
    state$enabled <- FALSE
    if (inherits(state$state_obs, "Observer")) {
      tryCatch({
        state$state_obs$suspend()
        state$state_obs$destroy()
      }, error = function(e) {})
      state$state_obs <- NULL
    }
  }
  session$sendCustomMessage("shidashi.comments_config", list(enabled = FALSE))
  invisible(NULL)
}

get_session_comment_state <- function(session) {
  if (is.null(session)) return(NULL)
  state <- session$userData[["@shidashi_comments@"]]
  if (is.environment(state) && is.environment(state$store)) {
    return(state)
  }
  root <- tryCatch(session$rootScope(), error = function(e) NULL)
  if (!is.null(root) && !identical(root, session)) {
    rstate <- root$userData[["@shidashi_comments@"]]
    if (is.environment(rstate) && is.environment(rstate$store)) {
      return(rstate)
    }
  }
  NULL
}

get_session_comment_store <- function(session) {
  state <- get_session_comment_state(session)
  if (is.environment(state)) state$store else NULL
}

#' @rdname comments
#' @export
get_comments <- function(
  session = shiny::getDefaultReactiveDomain(),
  module_id = NULL,
  tags = NULL,
  digest = NULL,
  archived = NULL,
  store = NULL
) {
  state <- get_session_comment_state(session)
  st <- store %||% (if (is.environment(state)) state$store else NULL)
  if (is.null(st)) return(list())

  # Reactive dependencies when called inside a reactive context
  tryCatch(st$version(), error = function(e) NULL)
  if (is.environment(state) && is.function(state$digest_val)) {
    tryCatch(state$digest_val(), error = function(e) NULL)
  }

  eff_module <- module_id

  eff_digest <- if (!is.null(digest)) {
    digest
  } else if (is.environment(state)) {
    state$digest
  } else {
    NULL
  }

  cur_token <- if (is.environment(state)) {
    state$app_token
  } else {
    globals_get_app_session_token(session)
  }

  st$list_summaries(
    module_id = eff_module,
    tags = tags,
    digest = eff_digest,
    archived = archived,
    current_app_token = cur_token
  )
}

#' @rdname comments
#' @export
read_comment <- function(
  id,
  session = shiny::getDefaultReactiveDomain(),
  store = NULL
) {
  st <- store %||% get_session_comment_store(session)
  if (is.null(st)) return(NULL)
  st$read(id)
}

#' @rdname comments
#' @export
get_comment_tags <- function(
  session = shiny::getDefaultReactiveDomain(),
  store = NULL
) {
  st <- store %||% get_session_comment_store(session)
  if (is.null(st)) return(character(0))
  tryCatch(st$version(), error = function(e) NULL)
  st$tags
}

#' @rdname comments
#' @export
add_comment_tags <- function(
  tags,
  session = shiny::getDefaultReactiveDomain(),
  store = NULL
) {
  st <- store %||% get_session_comment_store(session)
  if (is.null(st)) {
    stop("Comments have not been enabled for this session. Call `enable_comments()` first.", call. = FALSE)
  }
  st$add_tags(tags)
}
