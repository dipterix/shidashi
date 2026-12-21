# Standalone HTML Dependency for Shiny UI Commenting

Returns an
[`htmlDependency`](https://rstudio.github.io/htmltools/reference/htmlDependency.html)
loading the standalone commenting script and stylesheet. Not needed
inside shidashi templates (which already bundle the assets in
`shidashi/js/index.js` and `shidashi/css/shidashi.css`); useful for
plain Shiny apps or automatic server-side injection via
[`enable_comments()`](https://dipterix.org/shidashi/reference/comments.md).

## Usage

``` r
use_comments()
```

## Value

An
[`htmlDependency`](https://rstudio.github.io/htmltools/reference/htmlDependency.html)
object.
