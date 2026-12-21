# Create or Open a Disk-Backed Comment Store

Creates a lightweight, reactive store backed by self-contained comment
folders under `path` (`comment-{yymmddTHHMMSS}-{rand4}/`). Only
lightweight comment summaries are kept in memory; full HTML, Markdown,
screenshots, figure attachments, table CSVs, and input snapshots remain
on disk.

## Usage

``` r
comment_store(path, tags = character())
```

## Arguments

- path:

  character string; directory where `comment-*/` folders and `tags.json`
  are stored.

- tags:

  character vector of preset tags to make available in the UI.

## Value

A `shidashi_comment_store` environment.
