# shidashi

`shidashi` builds dashboards with `Shiny`: modules listed in a sidebar open
as tabs, with cards, widgets, and light and dark themes. Each running app also
serves an `MCP` endpoint, through which AI agents such as Claude can see the
open modules, read and set inputs, read outputs, and run each module's tools.

This repository holds the `R` package (on `CRAN`) and a port to Shiny for
`Python` (in progress).

| Folder | What it holds | How to get it |
|---|---|---|
| [`pkg-r/`](pkg-r) | the `R` package | `install.packages("shidashi")`, or the development version: `pak::pak("dipterix/shidashi/pkg-r")` |
| [`pkg-py/`](pkg-py) | the `Python` package (in progress, not on `PyPI` yet) | see [`pkg-py/README.md`](pkg-py/README.md) |
| [`js/`](js) | the browser code both packages ship, built with `esbuild` | for development only |
| [`mcp-proxy/`](mcp-proxy) | the Claude plugin: the `MCP` stdio proxy and its skills | in Claude Code: `/plugin marketplace add dipterix/shidashi`, then `/plugin install shidashi@shidashi` (see [`mcp-proxy/README.md`](mcp-proxy/README.md)) |

## Development

`R` package, from the repository root:

```r
devtools::load_all("pkg-r")
devtools::test("pkg-r")
devtools::check("pkg-r")
```

`Python` package (3.11 or newer), from the repository root, with the virtual
environment active (`pyright` looks up imports with the `python` it finds
first):

```sh
python3 -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
ruff check pkg-py
pyright
```

Browser code: edit `js/src/`, then build. The build copies the bundle into
both packages (`js/sync.mjs`); commit the copies with the sources.

```sh
cd js
npm ci
npm run build
```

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

## License

MIT, see [`LICENSE.md`](LICENSE.md).
