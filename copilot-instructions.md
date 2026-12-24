# Copilot Instructions for shidashi

## Project Overview

`shidashi` is an R package providing Shiny dashboard templates. It is
migrating from AdminLTE3 (Bootstrap 4) to bslib (Bootstrap 5). The main
template under active development is `bslib-bare` at:

    inst/builtin-templates/bslib-bare/

The repository holds the R package at the repository root and the Python
package (a port to Shiny for Python, in progress) in `pkg-py/`. The
browser code both packages ship is built in the template folder, and the
Claude plugin (the MCP stdio proxy) is in `inst/mcp-proxy/`. Developer
tools are in `devs/tools/`. From the repository root, `npm run build`
builds the browser code and both packages, and `npm test` runs the R and
the Python tests (see the root `README.md`).

## Building the bslib-bare Template

The template uses **esbuild** with esbuild-sass-plugin to bundle JS and
compile SCSS.

### Build command

``` bash
cd inst/builtin-templates/bslib-bare && npm run build
```

This single command compiles: - `src/index.js` -\>
`www/shidashi/js/index.js` (IIFE bundle) - `src/shidashi.scss` -\>
`www/shidashi/css/shidashi.css` - `src/comments-standalone.js` -\>
`www/shidashi/js/comments-standalone.js` -
`src/comments-standalone.scss` -\>
`www/shidashi/css/comments-standalone.css`

Source maps are generated alongside each output. The built files are
committed; never edit them by hand. The Python package’s build
(`pkg-py/hatch_build.py`) copies the page files and `www/` of R’s
bslib-bare template into the Python package; those copies are
gitignored, so edit R’s files only.

### Watch mode (for development)

``` bash
cd inst/builtin-templates/bslib-bare && npm run watch
```

### Install dependencies (first time only)

``` bash
cd inst/builtin-templates/bslib-bare && npm install
```

**Always run `npm run build` there (or `npm run build:js` from the
repository root) after any changes to files under `src/`.** Do NOT use
manual `node -e` or `npx esbuild` one-liners.

The `StreamViz` widget is built separately:
`cd inst/stream-viz-src && npm run build` writes
`inst/htmlwidgets/lib/stream-viz/stream_main.js`.

After editing `inst/mcp-proxy/shidashi-proxy.mjs`, copy it to
`pkg-py/src/shidashi/mcp-proxy/`; the `assets-check` workflow fails when
the two differ.

## Key Architecture

- **Bootstrap 5** is provided by `bslib` at runtime (NOT vendored). The
  R function
  [`shidashi::bslib_dependency()`](https://dipterix.org/shidashi/reference/bslib_dependency.md)
  returns bslib theme dependencies.
- **R source files** are in `R/`. Key files: `aaa.R` (bootstrap dep),
  `barebone.R` (template scaffolding), `settings.R` (template
  selection), `modules.R` (iframe module loading).
- **Template views** are in `inst/builtin-templates/bslib-bare/views/` —
  HTML fragments rendered via `httpuv`/`whisker`.
- **JS architecture**: Vanilla JS with `ShidashiApp` class (IIFE, global
  `Shidashi`). Sub-modules: `iframe-manager.js`, `sidebar.js`.
- **SCSS**: Uses `@use` modules (`sass:meta`, `sass:map`, `sass:string`,
  `sass:color`). No `@import`.

## Downstream Dependents

Several packages depend on shidashi (notably `ravedash` and
`rave-pipelines`). The following 22 interfaces must be preserved:

### R Functions (16)

[`render()`](https://dipterix.org/shidashi/reference/render.md),
[`adminlte_ui()`](https://dipterix.org/shidashi/reference/adminlte.md),
`template_settings$set()`,
[`show_notification()`](https://dipterix.org/shidashi/reference/notification.md),
[`clear_notifications()`](https://dipterix.org/shidashi/reference/notification.md),
[`card()`](https://dipterix.org/shidashi/reference/card.md),
[`card_tool()`](https://dipterix.org/shidashi/reference/card_tool.md),
[`card_tabset()`](https://dipterix.org/shidashi/reference/card_tabset.md),
[`flex_container()`](https://dipterix.org/shidashi/reference/flex_container.md),
[`flex_item()`](https://dipterix.org/shidashi/reference/flex_container.md),
[`as_icon()`](https://dipterix.org/shidashi/reference/as_icon.md),
[`add_class()`](https://dipterix.org/shidashi/reference/add-remove-html-class.md),
[`remove_class()`](https://dipterix.org/shidashi/reference/add-remove-html-class.md),
[`register_session()`](https://dipterix.org/shidashi/reference/register_session.md),
[`enable_input_broadcast()`](https://dipterix.org/shidashi/reference/register_session.md),
[`enable_input_sync()`](https://dipterix.org/shidashi/reference/register_session.md),
[`get_theme()`](https://dipterix.org/shidashi/reference/fire_event.md)

### JS Message Handlers (6)

`shidashi.set_current_module`, `shidashi.shutdown_session`,
`shidashi.open_iframe_tab`, `shidashi.set_html`, `shidashi.add_class`,
`shidashi.remove_class`

## Testing

``` r

devtools::load_all(".")
tmp <- file.path(tempdir(), "test-bslib")
unlink(tmp, recursive = TRUE)
create_barebone_bslib(tmp)
render(root_path = tmp)
```

## CSS Class Conventions

- Bootstrap 5 utilities (e.g. `ms-auto`, `visually-hidden`, `float-end`,
  `dropdown-menu-end`)
- Custom prefix: `shidashi-` for all custom components (sidebar, header,
  tab-bar, iframe-container, brand-link, etc.)
- Data attributes: `data-shidashi-*` for custom actions, `data-bs-*` for
  Bootstrap 5

## Application-Level State (`global.R`)

Per-application mutable state (session registries, per-module input
specs, etc.) lives in a `.__shidashi_globals__.` environment created by
[`shidashi::init_app()`](https://dipterix.org/shidashi/reference/init_app.md)
in `global.R`. Internal helpers obtain it via `get_shidashi_globals()`
which walks the environment chain with `inherits = TRUE`.

- **Never add package-level mutable state** (e.g. `local({})` singletons
  or environments assigned at package load time in `R/*.R`). This
  pattern risks memory leaks across Shiny app restarts, violates CRAN
  policy, and makes testing unreliable. All mutable registries must be
  scoped to the application via `.__shidashi_globals__.`.
- `global.R` is generated by
  [`render()`](https://dipterix.org/shidashi/reference/render.md)
  (copied from `inst/global.R`). It is listed in each template’s
  `.gitignore` because it is a build artifact.

## Editing Rules

- **Never remove comments** from R source files or template files.
  Comments (especially commented-out code and `#---` section headers)
  are intentional documentation for users. When editing
  [`writeLines()`](https://rdrr.io/r/base/writeLines.html) blocks in
  `barebone.R`, preserve all comment lines exactly as they appear in the
  corresponding template files
  (e.g. `inst/builtin-templates/*/R/common.R`).
