# shidashi for Python

A port of the [`shidashi`](https://github.com/dipterix/shidashi) dashboard
framework to Shiny for Python: modules listed in a sidebar open as tabs, with
cards, widgets, and light and dark themes, and each running app serves an
`MCP` endpoint through which AI agents such as Claude can drive it.

**Status:** in development, not on `PyPI` yet. This version installs and
ships the browser bundle and the `MCP` proxy shared with the `R` package, but
has no features yet.

## Install

Requires Python 3.11 or newer. The development version, from the `py`
branch:

```sh
pip install "shidashi @ git+https://github.com/dipterix/shidashi@py"
```

The [repository README](https://github.com/dipterix/shidashi#readme) explains
the layout and the development commands.

## License

MIT
