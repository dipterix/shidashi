# shidashi

<!-- badges: start -->
[![CRAN status](https://www.r-pkg.org/badges/version/shidashi)](https://CRAN.R-project.org/package=shidashi)
[![R-CMD-check](https://github.com/dipterix/shidashi/workflows/R-CMD-check/badge.svg)](https://github.com/dipterix/shidashi/actions)
<!-- badges: end -->

`shidashi` builds dashboards with `Shiny`: modules listed in a sidebar open
as tabs, with cards, widgets, and light and dark themes. Each running app also
serves an `MCP` endpoint, through which AI agents such as Claude can see the
open modules, read and set inputs, read outputs, and run each module's tools.

<div>
<img src="https://raw.githubusercontent.com/dipterix/shidashi/main/inst/screenshots/theme-light.png" width="49%">
<img src="https://raw.githubusercontent.com/dipterix/shidashi/main/inst/screenshots/theme-dark.png" width="49%">
</div>
<small>
*Default template provides two themes: light vs dark*
</small>

This repository holds the `R` package (on `CRAN`) at the repository root and a
port to Shiny for `Python` (in progress) in `pkg-py/`.

| Folder | What it holds | How to get it |
|---|---|---|
| repository root (`R/`, `inst/`, `DESCRIPTION`) | the `R` package | `install.packages("shidashi")`, or the development version: `pak::pak("dipterix/shidashi")` |
| [`pkg-py/`](pkg-py) | the `Python` package (in progress, not on `PyPI` yet) | see [`pkg-py/README.md`](pkg-py/README.md) |
| [`js/`](js) | the browser code both packages ship, built with `esbuild` | for development only |
| [`mcp-proxy/`](mcp-proxy) | the Claude plugin: the `MCP` stdio proxy and its skills | in Claude Code: `/plugin marketplace add dipterix/shidashi`, then `/plugin install shidashi@shidashi` (see [`mcp-proxy/README.md`](mcp-proxy/README.md)) |

## Installation (R)

You can install the released version of `shidashi` from [CRAN](https://CRAN.R-project.org) with:

```r
install.packages("shidashi")
```

Or install the development version from `GitHub`:

```r
# install.packages("pak")
pak::pak("dipterix/shidashi")
```

## Demo & Tutorial Application

The demo app requires installing the following extra packages:

```r
install.packages(c("ggExtra", "rmarkdown"))
```

Once installed, run the following command from R:

```r
library(shidashi)
project <- file.path(tools::R_user_dir('shidashi', which = "data"), "AdminLTE3")

# `use_template` only needs to be called once
use_template(project)
render(project)
```

## Start From Existing Templates

To start a `shidashi` project, open the `RStudio` menu from the navigation bar:

> File > New Project... > New Directory > Shidashi Shiny Template (*)

_*You might need to scroll down to find that template option._

Please enter the project information accordingly. By default, the `Github user` is `dipterix`, and theme is `AdminLTE3`, which leads to [the default template](https://github.com/dipterix/shidashi-templates/tree/master/AdminLTE3).

### File Structure

A typical `shidashi` project has the following file structure:

```
<project root_path>
├─modules/
│ └─<module ID>           - Module folder; folder name is module ID
│   ├─R                   - Module functions shared across UI and server
│   ├─module-ui.html      - Module HTML template
│   └─server.R            - Module-level server function
├─R/                      - Common functions shared across modules
├─views/                  - Small snippets (see `?include_view` function)
├─www/                    - Static files: css, js, img, ...
├─index.html              - Template for homepage
├─modules.yaml            - Module label, order, icon, badge..
└─server.R                - Root server function, usually no modification is required
```

## Development

Set up once, from the repository root (`Python` 3.11 or newer):

```sh
npm --prefix js ci
npm --prefix js/stream-viz ci
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"     # Windows: .venv\Scripts\pip
Rscript -e 'devtools::install_dev_deps(".")'
```

Then build and test everything from the repository root:

| Command | What it runs |
|---|---|
| `npm run build` | `build:js`, then `build:r`, then `build:py` |
| `npm run build:js` | the `js/` and `js/stream-viz/` bundles, copied into `inst/` |
| `npm run build:r` | `document`, then the `R` source package, into `dist/r/` |
| `npm run build:py` | the `Python` wheel and source archive, into `dist/py/` |
| `npm run document` | `devtools::document(".")`: the `R` help pages and `NAMESPACE` |
| `npm test` | `test:js`, then `test:r`, then `test:py`; stops at the first failure |
| `npm run test:js` | `node js/sync.mjs --check`: the copies in the packages match their sources |
| `npm run test:r` | `devtools::test(".")` |
| `npm run test:py` | `ruff check pkg-py`, `pyright`, then `pytest` |

The `Python` steps run in the active virtual environment, or else in `.venv`
(through `tools/venv.mjs`), so it need not be active. To run the `Python` tools
by hand, activate it first (`source .venv/bin/activate`; Windows:
`.venv\Scripts\activate`): `pyright` looks up imports with the `python` it
finds first. The root `package.json` holds only these scripts; it has no
dependencies to install. For interactive work in `R`, use
`devtools::load_all(".")`; for a full `R CMD check`,
`devtools::check(".")`.

Browser code: edit `js/src/`, then run `npm run build:js`. The build copies the
bundle into the `R` package (`js/sync.mjs`); commit the copies with the sources.

The `bslib-bare` template has one copy in the repository, the `R` package's
(`inst/builtin-templates/bslib-bare/`). The `Python` package runs its page
files and `www/` as they are: its build (`pkg-py/hatch_build.py`, files listed
in `pyproject.toml`) copies them into the package at every `pip install` and
`python -m build`, and the copies are gitignored. An editable install
(`pip install -e .`) keeps the copies of its last build: after editing those
files or rebuilding the bundle, run it again (`pytest` fails until you do).

Images (`js/static/`) and the proxy (`mcp-proxy/shidashi-proxy.mjs`) have one
source each, too: after editing them, run `node js/sync.mjs`. To list copies
that differ from their sources, run `node js/sync.mjs --check`. A sync does
not overwrite copies that differ from each other, because that means a copy
was changed (by hand, or by a merge): move the change into its source, or
overwrite the copies with `node js/sync.mjs --force`.

Versions: the `R` package is tagged `vX.Y.Z` and the `Python` package
`py/vX.Y.Z`. The Claude plugin has its own version, in
`mcp-proxy/.claude-plugin/plugin.json`, raised when the proxy or the plugin
files change.

## Contribute

Create your own `GitHub` repository with name `shidashi-templates`. Add folders named by the themes. Then people can install your themes as templates through `RStudio`.
An easy start is to fork [this repository](https://github.com/dipterix/shidashi-templates/).

## License

MIT, see [`LICENSE.md`](LICENSE.md).
