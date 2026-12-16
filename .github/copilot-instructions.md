# Copilot Instructions for shidashi

## Project Overview

`shidashi` is an R package providing Shiny dashboard templates. It is migrating from AdminLTE3 (Bootstrap 4) to bslib (Bootstrap 5). The main template under active development is `bslib-bare` at:

```
pkg-r/inst/builtin-templates/bslib-bare/
```

The repository holds the R package in `pkg-r/` and the Python package (a port to Shiny for Python, in progress) in `pkg-py/`. The browser code both packages ship is built from `js/`, and the Claude plugin (the MCP stdio proxy) is in `mcp-proxy/`. From the repository root, `npm run build` builds the browser code and both packages, and `npm test` runs every check (see the root `README.md`).

## Building the bslib-bare Template

The template uses **esbuild** with esbuild-sass-plugin to bundle JS and compile SCSS. The sources are in `js/`.

### Build command

```bash
cd js && npm run build
```

This single command compiles both:
- `js/src/index.js` -> `js/dist/shidashi/js/index.js` (IIFE bundle)
- `js/src/shidashi.scss` -> `js/dist/shidashi/css/shidashi.css`

Source maps are generated alongside each output. The build then runs `js/sync.mjs`, which copies `js/dist/shidashi/js/` and `js/dist/shidashi/css/`, and the images in `js/static/`, into the template's `www/` in the R package (`pkg-r/inst/builtin-templates/bslib-bare/www/`), and `mcp-proxy/shidashi-proxy.mjs` into `pkg-r/inst/mcp-proxy/` and `pkg-py/src/shidashi/mcp-proxy/`. The copies are committed; never edit them by hand. The Python package's build (`pkg-py/hatch_build.py`) copies the page files and `www/` of R's bslib-bare template into the Python package; those copies are gitignored, so edit R's files only. `node js/sync.mjs --check` lists the copies that differ from their sources. A sync does not overwrite copies that differ from each other, because that means a copy was changed (by hand, or by a merge): move the change into the source, or overwrite the copies with `node js/sync.mjs --force`. Any other build output (such as a font an SCSS `url()` pulls in) makes the sync fail until it is added to `COPIES` in `js/sync.mjs`.

### Watch mode (for development)

```bash
cd js && npm run watch
```

### Install dependencies (first time only)

```bash
cd js && npm install
```

**Always run `cd js && npm run build` (or `npm run build:js` from the repository root) after any changes to files under `js/src/`.** Do NOT use manual `node -e` or `npx esbuild` one-liners. After editing `mcp-proxy/shidashi-proxy.mjs` or `js/static/`, run `node js/sync.mjs`.

The `StreamViz` widget is built separately: `cd js/stream-viz && npm run build` writes `pkg-r/inst/htmlwidgets/lib/stream-viz/stream_main.js`.

## Key Architecture

- **Bootstrap 5** is provided by `bslib` at runtime (NOT vendored). The R function `shidashi::bslib_dependency()` returns bslib theme dependencies.
- **R source files** are in `pkg-r/R/`. Key files: `aaa.R` (bootstrap dep), `barebone.R` (template scaffolding), `settings.R` (template selection), `modules.R` (iframe module loading).
- **Template views** are in `pkg-r/inst/builtin-templates/bslib-bare/views/` — HTML fragments rendered via `httpuv`/`whisker`.
- **JS architecture**: Vanilla JS with `ShidashiApp` class (IIFE, global `Shidashi`). Sub-modules: `iframe-manager.js`, `sidebar.js`.
- **SCSS**: Uses `@use` modules (`sass:meta`, `sass:map`, `sass:string`, `sass:color`). No `@import`.

## Downstream Dependents

Several packages depend on shidashi (notably `ravedash` and `rave-pipelines`). The following 22 interfaces must be preserved:

### R Functions (16)
`render()`, `adminlte_ui()`, `template_settings$set()`, `show_notification()`, `clear_notifications()`, `card()`, `card_tool()`, `card_tabset()`, `flex_container()`, `flex_item()`, `as_icon()`, `add_class()`, `remove_class()`, `register_session()`, `enable_input_broadcast()`, `enable_input_sync()`, `get_theme()`

### JS Message Handlers (6)
`shidashi.set_current_module`, `shidashi.shutdown_session`, `shidashi.open_iframe_tab`, `shidashi.set_html`, `shidashi.add_class`, `shidashi.remove_class`

## Testing

```r
devtools::load_all("pkg-r")
tmp <- file.path(tempdir(), "test-bslib")
unlink(tmp, recursive = TRUE)
create_barebone_bslib(tmp)
render(root_path = tmp)
```

## CSS Class Conventions

- Bootstrap 5 utilities (e.g. `ms-auto`, `visually-hidden`, `float-end`, `dropdown-menu-end`)
- Custom prefix: `shidashi-` for all custom components (sidebar, header, tab-bar, iframe-container, brand-link, etc.)
- Data attributes: `data-shidashi-*` for custom actions, `data-bs-*` for Bootstrap 5

## Application-Level State (`global.R`)

Per-application mutable state (session registries, per-module input specs, etc.) lives in a `.__shidashi_globals__.` environment created by `shidashi::init_app()` in `global.R`. Internal helpers obtain it via `get_shidashi_globals()` which walks the environment chain with `inherits = TRUE`.

- **Never add package-level mutable state** (e.g. `local({})` singletons or environments assigned at package load time in `R/*.R`). This pattern risks memory leaks across Shiny app restarts, violates CRAN policy, and makes testing unreliable. All mutable registries must be scoped to the application via `.__shidashi_globals__.`.
- `global.R` is generated by `render()` (copied from `pkg-r/inst/global.R`). It is listed in each template's `.gitignore` because it is a build artifact.

## Editing Rules

- **Never remove comments** from R source files or template files. Comments (especially commented-out code and `#---` section headers) are intentional documentation for users. When editing `writeLines()` blocks in `barebone.R`, preserve all comment lines exactly as they appear in the corresponding template files (e.g. `pkg-r/inst/builtin-templates/*/R/common.R`).
