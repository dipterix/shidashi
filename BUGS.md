# Known bugs and findings

Collected on 2026-12-15 on branch `py`, at commit `dfee56d` (milestone
M1a, running the `bslib-bare` template from Python, plus the R1 fix).
Line numbers refer to that commit; the fix paragraphs of R2 to R7 and J1
give the lines of the fixes made after it. R10, R11 and J2 were found
later the same day, while building and checking milestone M1b (the
example pages), and their line numbers refer to commit `fddcb53`.

How to read the entries:

- **Severity** is the effect on someone who hits the problem. High: a
  default setup breaks. Medium: wrong behavior, or exposed information,
  in a plausible setup. Low: minor, rare, or seen only by the app
  developer.
- **Basis** says how the finding was established. *Measured*: run and
  observed. *Read*: the code was read, but the failing case was not run.
  *Inferred*: a likely consequence that was not observed.
- **Affected today** is who would hit it now, as far as checked. RAVE
  was checked through the `rave-pipelines` repository and the installed
  `ravedash` package.
- Each entry gives why it is an issue, the basis (with file and line),
  the difference between what the code does and what it seems meant to
  do, and the consequences.
- Fixed so far: F1 (commit `7031e26`), R1 (commit `dfee56d`), R5 (commit
  `407c8d4`) and R2 to R4 (commit `68afc30`); R6, R7 (except on Windows)
  and J1 (commit `fddcb53`).
- Decided by the maintainer on 2026-12-15: R8 is not a bug, and S1, S2,
  P1 and P3 work as intended; each entry gives the reason. Only severe
  bugs are fixed, so R9 and P2 are kept open; since M1b, P2 shows an
  error toast instead of ending the session.
- Found in M1b and open, for the maintainer to decide: R10, R11 and J2.
  R11 is avoided in the Python port only.

## Summary

| ID | Area | Severity | Basis | Affected today | In one line |
|----|----|----|----|----|----|
| R1 | R: input broadcast | High; fixed in `dfee56d` | measured | released versions: `bslib-bare` and apps made from it; not RAVE, as far as checked | A page broadcasts the stored session inside itself; it doubles until browser storage is full |
| R2 | R: [`shiny_progress()`](https://dipterix.org/shidashi/reference/shiny_progress.md) | Medium; fixed in `68afc30` | measured | no known caller | [`close()`](https://rdrr.io/r/base/connections.html) and `reset()` miss the module namespace |
| R3 | R: sidebar links | Medium; fixed in `68afc30` | measured | none found | A module entry with extra keys loses its `shiny-module` attribute |
| R4 | R: sidebar order | Low; fixed in `68afc30` | measured | none found | A group without `order` produces dividers labelled `NA` |
| R5 | R: [`guess_body_class()`](https://dipterix.org/shidashi/reference/guess_body_class.md) | Low; fixed in `407c8d4` | read | none | The default class has the typo `darm-mode` |
| R6 | R: theme handler | Low; fixed in `fddcb53` | measured | apps run with `Rscript` | [`par()`](https://rdrr.io/r/graphics/par.html) on a theme change creates `Rplots.pdf` |
| R7 | R: MCP app records | Low; fixed in `fddcb53` except on Windows | measured | apps that are killed | App records and `logs/server-info.log` remain after a kill |
| R8 | R: [`shiny_progress()`](https://dipterix.org/shidashi/reference/shiny_progress.md) | not a bug | measured | \- | With `outputId`, `shiny_auto_close = TRUE` does nothing, by design |
| R9 | R: [`show_notification()`](https://dipterix.org/shidashi/reference/notification.md) | Low; kept open | measured | none found | The documented `collapse` argument is ignored |
| R10 | R: Cards demo page | Low | measured | the R template’s Cards page | `ui_card_controls()` is defined twice; the file sourced last wins |
| R11 | R: [`clipboardOutput()`](https://dipterix.org/shidashi/reference/clipboardOutput.md) | Low | measured | R’s Cards and Widgets demo pages, `show_ui_code(as_card = TRUE)`, `power_explorer` in `rave-pipelines` | With `as_card_tool = TRUE`, one id is both an input and an output; Shiny warns in the console, and shows a panel in dev mode |
| J1 | JS: localStorage | Low; fixed in `fddcb53` | measured | apps with input broadcast | `shidashi-session-*` keys are never deleted |
| J2 | JS: queued Shiny calls | Low | measured | module pages opened on their own (not in the dashboard), in R and Python | Calls queued while the page loads wait for a later call; the page’s theme reply is one, so [`get_theme()`](https://dipterix.org/shidashi/reference/fire_event.md) plots stay light on a dark page |
| S1 | R and Python: 500 page | intended | read | \- | The error page shows the full traceback to any visitor |
| S2 | Both templates | intended | measured | \- | Font Awesome 5 is loaded from a CDN on top of the bundled 6.5.2 |
| P1 | Python: `run_module()` | intended | read | \- | A module that fails to import also ends the 500 page’s session |
| P2 | Python: `run_module()` | Low; kept open | read | none | `module.py` without `module_server` shows an error toast (before M1b: ended the session) |
| P3 | Python: `App.page()` | intended | read | \- | A `View` subclass that raises in `__init__` gives a plain-text 500 |
| F1 | JS: Shiny start-up | fixed in `7031e26` | measured | \- | Inputs sent before Shiny’s `init` message were rejected by Shiny for Python |

Also listed, but not shidashi bugs: U1 and U2 (py-shiny), N1 (non-ASCII
characters).

## R package (pre-existing bugs)

### R1. Input broadcast nests the stored session inside itself until browser storage is full (fixed in commit `dfee56d`)

High; measured. Fixed in commit `dfee56d` on `py`; released versions
still have it. Affects apps that call
[`enable_input_broadcast()`](https://dipterix.org/shidashi/reference/register_session.md),
including the `bslib-bare` template
(`pkg-r/inst/builtin-templates/bslib-bare/server.R:13`) and apps created
from it. RAVE does not appear to call it: there is no match in
`rave-pipelines` or in the installed `ravedash` code.

**Why it is an issue.** The broadcast shares a page’s own inputs with
the other pages of the same dashboard, through the browser’s
localStorage. A page without regular inputs also broadcasts shidashi’s
internal `@...@` inputs. One of them, `@shidashi@`, holds the whole
stored session that another page sent. The stored session then contains
a copy of itself, and each round trip about doubles its size.

**Basis.**

- `pkg-r/R/globals.R:512-520`, before the fix: the filter
  `sel <- !startsWith(nms, "@")` is computed, but
  `inputs <- inputs[sel]` runs only inside `if (length(nms) > 0)`. With
  no regular inputs, the unfiltered list is sent as
  `shidashi.cache_session_input`.
- `inst/builtin-templates/bslib-bare/src/index.js:1877-1880` and
  `:165-187` (`broadcastSessionData`): the page merges the received
  inputs into the localStorage key `shidashi-session-<shared_id>`, then
  writes a notification key.
- `inst/builtin-templates/bslib-bare/src/index.js:1514-1531`: the other
  pages of the dashboard answer the notification by sending the whole
  stored value as their `@shidashi@` input. R parses it at
  `pkg-r/R/globals.R:549`.
- Measured with the R `bslib-bare` app, the dashboard page and one Get
  Started tab (neither page has a regular input):
  - the first localStorage writes had string lengths 530, 1190, 1114,
    2921, 2809 and 6980;
  - within about 4 seconds, the `@shidashi@` value that R sent back
    reached 4,048,349 characters on the dashboard page and 8,090,263 in
    the tab;
  - the console then showed
    `QuotaExceededError: Failed to execute 'setItem' on 'Storage': Setting the value of 'shidashi-session-...' exceeded the quota`
    and `[shiny] Error on client while running Shiny app`.
- The same happens with the JS bundle as it was before F1, so F1 did not
  cause it.

**Difference.** The code means to send only the page’s regular inputs,
with the module prefix added (`names(inputs) <- session$ns(nms)`). A
page without regular inputs should send nothing; the JS already ignores
an empty list
(`inst/builtin-templates/bslib-bare/src/index.js:170-171`). Instead,
such a page sends every internal input.

**Consequences.**

- In the measured case the loop starts by itself, within seconds of
  opening a module tab, and runs until the browser refuses to store
  more.
- While it runs, messages of several MB cross the websocket in both
  directions. The R process parses each one
  ([`jsonlite::fromJSON`](https://rdrr.io/pkg/jsonlite/man/fromJSON.html))
  and hashes it
  ([`digest::digest`](https://eddelbuettel.github.io/digest/man/digest.html),
  `globals.R:524`). The load was not measured.
- After the quota error, inputs no longer sync between the pages of that
  dashboard (inferred: every later write throws).
- The oversized key is never deleted (J1). Later dashboards at the same
  host and port may hit the quota at their first write (inferred, not
  run).
- From reading the code: one page without regular inputs is enough for
  the stored value to about double each time another page writes. The
  self-sustaining loop needs two such pages, and only that case was
  measured. The `bslib-bare` dashboard page itself has no regular
  inputs.
- The Python port is not affected yet: input broadcast is planned for
  0.2.

**Fix (commit `dfee56d`).** `inputs <- inputs[sel]` now runs before the
`if` (`pkg-r/R/globals.R:515-522`), so the internal inputs are never
broadcast. `pkg-r/NEWS.md` has an entry under 0.3.2. Checked with a
browser test on the R `bslib-bare` app, before and after the change: the
dashboard page plus a Get Started tab, 5 seconds idle, then a regular
input (`probe_input`) set on the module page.

- Before: 17 and 18 writes on the two pages, the largest 8,484,036
  characters; the stored session reached 4,048,939 characters and held
  only `@...@` inputs; 6 console errors, including `QuotaExceededError`.
- After: no writes while the pages have no regular input; once
  `probe_input` was set, one stored session of 202 characters that holds
  only that input; no console errors.

### R2. `shiny_progress()` with `outputId`: `close()` and `reset()` miss the module namespace (fixed in commit `68afc30`)

Medium; measured. Fixed in commit `68afc30`. No known caller is
affected.

**Why it is an issue.** Inside a module, `inc()` updates the bar, but
[`close()`](https://rdrr.io/r/base/connections.html) and `reset()`
address an element id that does not exist, so they silently do nothing.

**Basis.**

- `pkg-r/R/progress.R:115`: `inc()` sends
  `outputId = session$ns(outputId)`.
- `pkg-r/R/progress.R:124`
  ([`close()`](https://rdrr.io/r/base/connections.html)) and `:143`
  (`reset()`) send `outputId = outputId`, without the namespace.
- `inst/builtin-templates/bslib-bare/src/index.js:869-872`:
  `setProgress()` finds the bar with `document.getElementById()` and
  returns when nothing matches.
- Measured with a stand-in session whose `ns()` adds `mod-`: `inc()`,
  `reset()` and [`close()`](https://rdrr.io/r/base/connections.html)
  sent `mod-bar`, `bar` and `bar`.

**Difference.** All three should address the same bar. Outside a module
the namespace adds nothing and all three work; inside a module only
`inc()` reaches the bar.

**Consequences.** In a module, the bar never jumps to 100% with the
“Finished” message after
[`close()`](https://rdrr.io/r/base/connections.html), and `reset()`
leaves it as it was. (An earlier version of this entry also named
`shiny_auto_close = TRUE`; that option is meant only for Shiny’s own
progress bar, without `outputId`, see R8.) No error is shown. Nobody is
affected today: the template demos that pass an `outputId` call only
`inc()` (in `pkg-r/inst/builtin-templates/bslib-bare/modules/`:
`demo/R/demo-ui.R:334`, `widgets/R/demo-progress.R:65,85`,
`widgets/R/demo-notification.R:103`, `widgets/R/demo-info-box.R:78`),
and the `rave-pipelines` callers pass no `outputId`. The Python port
will add the namespace in all three.

**Fix (commit `68afc30`).**
[`close()`](https://rdrr.io/r/base/connections.html) and `reset()` now
send `session$ns(outputId)` (`pkg-r/R/progress.R:124`, `:143`), as
`inc()` does. With the same stand-in session, all three send `mod-bar`.
`pkg-r/NEWS.md` has an entry under 0.3.2.

### R3. A module entry with extra keys loses its `shiny-module` attribute (fixed in commit `68afc30`)

Medium; measured. Fixed in commit `68afc30`. None found affected: the
modules in `bslib-bare` and the 25 modules in `rave-pipelines` use only
the standard keys.

**Why it is an issue.** The JS finds a module’s sidebar link only
through the link’s `shiny-module` attribute. When a module’s entry in
`modules.yaml` has a key other than the standard ones, that attribute is
empty.

**Basis.**

- `pkg-r/R/ui-adminlte.R:113-116`: keys other than `order`, `group`,
  `label`, `icon`, `badge`, `module` and `hidden` become query
  parameters, and `module` is appended after them, so the link is
  `?<key>=...&module=<id>&shared_id=...` (the host is removed at
  `:139`).
- `pkg-r/R/menu-item.R:88-93`: the module attribute is filled only when
  the link starts with `?module=`; otherwise it stays `""`.
- Users of the attribute:
  `inst/builtin-templates/bslib-bare/src/iframe-manager.js:327`
  (`showModule()`, which
  [`switch_module()`](https://dipterix.org/shidashi/reference/module_info.md)
  reaches through `inst/builtin-templates/bslib-bare/src/index.js:219`)
  and `inst/builtin-templates/bslib-bare/src/sidebar.js:147`
  (`setActiveByModule()`, called at
  `inst/builtin-templates/bslib-bare/src/index.js:221` and `:1912`).
- Measured with a scratch `modules.yaml` whose module `alpha` has the
  extra key `tab`: its link `?tab=extra&module=alpha&shared_id=sid` got
  `shiny-module=""`.

**Difference.** Extra keys are deliberately passed into the link
(`ui-adminlte.R:113`), so they look supported. The module id is still in
the link, but not where `menu-item.R` looks for it.

**Consequences.** For such a module,
[`switch_module()`](https://dipterix.org/shidashi/reference/module_info.md),
the tool agents use to show a module, returns `not_found` unless the
module’s tab is already open, and the sidebar does not highlight the
module when it is shown that way. Clicking the link still opens the
page: the sidebar’s click handler opens any link’s `href` in a tab
(`inst/builtin-templates/bslib-bare/src/index.js:1535-1545`).

**Fix (commit `68afc30`).** `menu_item()` now takes a link as a module
link when `module=` is any key of its query (`pkg-r/R/menu-item.R:91`,
pattern `^\?(.*&)?module=`). The links keep their order, which the
Python port shares (`pkg-py/src/shidashi/_modules.py:203`). With the
same `modules.yaml`, the link now gets `shiny-module="alpha"`. Lookalike
keys (`xmodule=`, an encoded `&`) and absolute URLs are still not module
links, as before. `pkg-r/NEWS.md` has an entry under 0.3.2.

### R4. A sidebar group without `order` produces dividers labelled `NA` (fixed in commit `68afc30`)

Low; measured. Fixed in commit `68afc30`. None found affected: every
group in `bslib-bare` and in `rave-pipelines` (6 groups, 3 dividers) has
an `order`.

**Why it is an issue.** A missing group `order` becomes `NA`, and the
`NA` reaches the comparisons that place the dividers.

**Basis.**

- `pkg-r/R/ui-adminlte.R:98`: a group without `order` gets `NA`.
- `:124`: its modules get `renderOrder <- NA + order / 10000`, which is
  `NA`.
- `:149`: [`order()`](https://rdrr.io/r/base/order.html) puts these
  modules last.
- `:163-164`:
  `divider$order <= current_order & divider$order > last_order` is `NA`
  for every divider not placed yet, and indexing the divider table with
  `NA` returns rows of `NA`.

**Difference.** The modules of an unordered group presumably belong at
the end, and each divider should appear once, at its own order.

**Consequences.** Measured with a scratch `modules.yaml`: dividers
`Section A` (order 0.5) and `Section B` (50), group `Ordered` (order 1)
holding `Alpha`, module `Beta` (10), and group `Unordered` (no order)
holding `Gamma` and `Delta`. The sidebar read
`[Section A] Alpha Beta [NA] Gamma Delta [NA] [NA]`: `Section B` was
lost, and three dividers were labelled `NA`, one before the group and
two after it.

**Fix (commit `68afc30`).** A group without `order` now gets 9999, like
a module without one (`pkg-r/R/ui-adminlte.R:98-100`); the Python port
already does this (`pkg-py/src/shidashi/_modules.py:184`). With the same
`modules.yaml` the sidebar reads
`[Section A] Alpha Beta [Section B] Delta Gamma`. `pkg-r/NEWS.md` has an
entry under 0.3.2.

### R5. `guess_body_class()` default has the typo `darm-mode` (fixed in commit `407c8d4`)

Low; read. Fixed in commit `407c8d4`: the default is now
`fancy-scroll-y dark-mode`. Nothing was affected: every template passes
`body_class()` explicitly.

**Why it is an issue.** `darm-mode` is not a class anything styles;
`dark-mode` is.

**Basis.** `pkg-r/R/aaa.R:119` sets `cls <- "fancy-scroll-y darm-mode"`
when no argument is given. With an argument, the function keeps only
`fancy-scroll-*` and `dark-mode` (`aaa.R:121-122`), so `dark-mode` is
the intended class.

**Difference.** Called without an argument, it returns `darm-mode`
instead of `dark-mode`.

**Consequences.** A page that relies on the default does not get the
`dark-mode` class from it. No current code calls it that way.

### R6. A theme change calls `par()`, which creates `Rplots.pdf` (fixed in commit `fddcb53`)

Low; measured. Fixed in commit `fddcb53`.

**Why it is an issue.** Each theme change calls
[`par()`](https://rdrr.io/r/graphics/par.html) on R’s current graphics
device. When no device is open, R opens the default one; in a
non-interactive R session that is a PDF file, `Rplots.pdf`, in the
working directory.

**Basis.** `pkg-r/R/globals.R:440-471` is the theme handler;
[`par()`](https://rdrr.io/r/graphics/par.html) is called at `:454-462`.
While the R `bslib-bare` app ran under `Rscript` and a test browser
toggled the theme, an empty `Rplots.pdf` appeared in the template folder
right after the toggles (it was deleted afterwards). It also appeared in
a later run that never toggled the theme, so a device was opened at page
load as well. The fix below changes only this handler and stops both, so
this handler opened the device in both cases, probably at page load in
reply to the page’s first theme report. The repository already ignores
the file (`.gitignore:18`).

**Difference.** The comment at `globals.R:451` suggests the aim is
base-graphics colors that follow the theme. Graphical parameters belong
to one device (see [`?par`](https://rdrr.io/r/graphics/par.html)), and
Shiny draws each `renderPlot()` on a new device, so these settings
probably never reach Shiny plots (not checked).

**Consequences.**

- A stray `Rplots.pdf` appears in the folder the app runs from, which
  other projects may not ignore.
- In an interactive R session (RStudio, Positron), the call probably
  opens an empty plot device, or changes the colors of a plot device the
  user has open (inferred, not run).

**Fix (commit `fddcb53`).** The handler now returns before
[`par()`](https://rdrr.io/r/graphics/par.html) when no device is open:
`if (do.call("dev.cur", list()) == 1) { return() }`
(`pkg-r/R/globals.R:454-457`). It calls
[`dev.cur()`](https://rdrr.io/r/grDevices/dev.html) by name, as the
block already does for [`par()`](https://rdrr.io/r/graphics/par.html),
because the package does not import `grDevices`. A device that is open
still gets the theme colors. `pkg-r/NEWS.md` has an entry under 0.3.2.

- Browser test, run the same way before and after: the R `bslib-bare`
  app under `Rscript`, the dashboard page loaded, the theme toggled
  twice, then the app stopped. Before: `Rplots.pdf` in the app folder.
  After: no file, and no console errors.
- In `Rscript`, with no device open, the guard skips
  [`par()`](https://rdrr.io/r/graphics/par.html) and no file appears;
  with `pdf(NULL)` open, `par("fg")` takes the new color.
- Not changed: an open device in an interactive session still gets its
  colors changed, as before. Whether these colors ever reach a Shiny
  plot is still not checked (see Difference).

### R7. App records and `logs/server-info.log` remain after the R process is killed (fixed in commit `fddcb53`, except on Windows)

Low; measured. Fixed in commit `fddcb53`, except on Windows.

**Why it is an issue.** The files that announce a running app are
removed only by
[`shiny::onStop()`](https://rdrr.io/pkg/shiny/man/onStop.html), which
does not run when the process is killed or crashes.

**Basis.**

- `pkg-r/R/mcp-http.R:221-237` writes the app record and
  `logs/server-info.log`, and removes both in
  [`shiny::onStop()`](https://rdrr.io/pkg/shiny/man/onStop.html).
  Otherwise R only kept the 20 newest records (`:123-128`), without
  checking whether their processes still run.
- The proxy checks the process of every record whenever it lists apps
  (`inst/mcp-proxy/shidashi-proxy.mjs:392-428`): `isAlive()` uses
  `process.kill(pid, 0)` and counts a process of another user as
  running, and `liveRecords()` deletes the record of a process that has
  exited. It never touches `logs/server-info.log`.
- Measured with a scratch cache (`SHIDASHI_CACHE_DIR`): app B started
  and was killed with SIGKILL; its record and `logs/server-info.log`
  were still there after app A had started. An earlier test that stopped
  apps with SIGTERM also left both behind.
- That earlier test also found that SIGINT did not stop the apps,
  probably because the test shell started them in the background, where
  SIGINT is ignored; that part is not about shidashi.

**Difference.** None from the comments: they promise removal on a normal
stop, an interrupt, or an error while starting (`mcp-http.R:218-220`,
`:232-233`). A kill or a crash is not covered.

**Consequences.**

- Records of killed apps stay until the proxy next lists apps, or until
  20 newer records push them out. Users who never run the proxy (most
  RAVE users do not use agents) keep up to 20 of them.
- Agents are not misled by these records: the proxy checks the process
  before it uses a record. An earlier version of this entry said the
  proxy might take another program on the old port for the dead app;
  that was wrong.
- A stale `logs/server-info.log` stays in the app folder until an app
  starts there again. The RAVE skill’s `find-rave.R` probes the address
  in it and reports “not running (port … does not answer)”
  (`inst/mcp-proxy/skills/rave/scripts/find-rave.R:106-119`), so agents
  are not misled by it either. The skill text says the file exists only
  while the app runs (`inst/mcp-proxy/skills/rave/SKILL.md:47`).

**Fix (commit `fddcb53`).** When an app starts, `mcp_write_app_record()`
now first removes every record whose process has exited, with the
`logs/server-info.log` it names, and then applies the 20-record cap
(`pkg-r/R/mcp-http.R:125-146`). `mcp_remove_app_files()` gained a `pid`
argument (default: this process, `:205-208`) and removes a file only
while it still names that process, so an app started since in the same
folder keeps its file. `pkg-r/NEWS.md` has an entry under 0.3.2.

- A process counts as exited when `tools::psnice(pid)` is `NA`;
  `psnice()` only reads the priority. Measured on macOS: 0 for the
  running R process and for pid 1 (another user’s), `NA` for an exited
  process. So, as in the proxy, a process of another user counts as
  running. `tools::pskill(pid, 0)` was not used: it gives `FALSE` for
  another user’s process, and on Windows it ends the process (R’s source
  calls `TerminateProcess` for any signal).
- Not on Windows: there `psnice()` asks for query access and gives `NA`
  when Windows refuses it. Windows refuses it for an app run as
  administrator when asked from an app that is not, so that running app
  would lose its files (from Windows’ access rules; not run on Windows).
  On Windows, records are still left to the proxy and the cap.
- The scratch run after the fix: once A had started, B’s record and
  `logs/server-info.log` were gone; A stopped normally and left no
  record.
- Still open: if the proxy deletes a dead record first, R no longer
  knows that app’s folder, and its `logs/server-info.log` stays until an
  app starts there again. Removing it would need the proxy to delete the
  log along with the record. The proxy was not changed, because it has
  its own version and ships in the plugin.

### R8. With `outputId`, `shiny_progress(shiny_auto_close = TRUE)` does nothing (not a bug)

Not a bug (maintainer, 2026-12-15): without `outputId`, the progress is
Shiny’s own progress bar, which has its own internal id and is handled
by Shiny; `shiny_auto_close` is meant for that bar. Nothing was changed.

**What was observed.** The
[`on.exit()`](https://rdrr.io/r/base/on.exit.html) registration
(`pkg-r/R/progress.R:169-173`) sits inside the `else` branch that starts
at `:149`; the `outputId` branch (`:109-148`) has none. Measured with a
stand-in session: after a function that calls
`shiny_progress(..., outputId = "bar", shiny_auto_close = TRUE)`
returns, no message has been sent, both at commit `dfee56d` and with the
R2 fix. No caller passes both.

**Note.** The documentation of the option, “whether to close the
progress once function exits” (`pkg-r/R/progress.R:9`), does not say
that it applies only without `outputId`. A caller who passes both gets
no error, and the bar stays at its last value.

### R9. `show_notification()` ignores its `collapse` argument

Low; measured. Found on 2026-12-15 while designing the Python port of
[`show_notification()`](https://dipterix.org/shidashi/reference/notification.md).
Nothing found affected. Kept open by the maintainer’s decision
(2026-12-15: only severe bugs are fixed).

**Why it is an issue.** The argument is documented as “if `message` is a
character vector, the collapse string” (`pkg-r/R/notification.R:17`),
but the function always joins the message with `""`.

**Basis.** `pkg-r/R/notification.R:69` declares `collapse = ""`, and
`:86` runs `message <- paste(message, collapse = "")`; nothing else uses
`collapse`. It has been like this since the first commit (`973c5e7`,
2021). Measured with a stand-in session:
`show_notification(c("line 1", "line 2"), collapse = "<br>")` sends the
body `line 1line 2`.

**Difference.** The documentation says the pieces are joined with
`collapse`; they are joined with nothing.

**Consequences.** A caller who passes a vector gets its pieces run
together. None is affected today: the callers that pass `collapse` all
pass a single string (`rave-pipelines`:
`modules/reference_module/R/module_server.R:29`, `:41` and `:1116`,
`modules/yael_preprocess/R/module_server.R:18`; and
`ravedash::error_notification()`). The Python port will not have
`collapse`: Python callers pass one string.

### R10. The Cards demo page defines `ui_card_controls()` twice

Low; measured. Found on 2026-12-15 while porting the Cards page to
Python (M1b). Not fixed: it is for the maintainer to decide. Affects
only the R template’s Cards page.

**Why it is an issue.** Two files of the same module define a function
with the same name, and which one the page uses depends only on the
order in which the files are sourced. The other definition is dead code
that looks live: an edit to it changes nothing on the page.

**Basis.**

- `pkg-r/inst/builtin-templates/bslib-bare/modules/card/R/card-controls.R:2`
  and `.../card/R/demo-card.R:10` both define
  `ui_card_controls <- function()`. The two bodies differ: the first
  builds a “Tabset Control” card with “Activate Tab A” and “Insert
  Random Tab” buttons; the second builds the “Card Expand”, “Cardset”
  and “Card2” cards.
- The module loader sources a module’s `R/*.R` files one after the other
  in [`list.files()`](https://rdrr.io/r/base/list.files.html) order
  (`pkg-r/R/modules.R:306-317`).
- Measured by listing the files with the loader’s
  [`list.files()`](https://rdrr.io/r/base/list.files.html) arguments and
  parsing each: the order is
  `aaa.R basic.R card-badge.R card-controls.R card-set.R card-tools.R card2.R demo-card.R`,
  so `demo-card.R`, sourced last, defines the function the page uses.
  The R app’s Cards page shows that version (screenshot in the M1b
  browser check).

**Difference.** The page has one “Server-side Control” section, so one
definition is meant; the module carries two different ones.

**Consequences.** None visible today: the page shows `demo-card.R`’s
version every time, as alphabetical order is stable. A maintainer who
edits `card-controls.R` sees no change, and renaming either file (for
example to a name after `demo-card.R`) silently switches the page to the
other version. The Python port follows `demo-card.R`’s version
(`pkg-py/src/shidashi/builtin-templates/bslib-bare/modules/card/demo_card.py`).

### R11. `clipboardOutput(as_card_tool = TRUE)` makes one id both an input and an output

Low; measured. Found on 2026-12-15 in the M1b browser check of the
Python app. Not fixed in R: it is for the maintainer to decide. The
Python port avoids it.

**Why it is an issue.** Shiny requires an id to belong to one input or
one output. With `as_card_tool = TRUE`, the copy button is both: an
action button (an input) and the clipboard output, under the same id.

**Basis.**

- `pkg-r/R/clipboard.R:22-30` calls
  `card_tool(..., inputId = outputId, widget = "custom", ...)` with the
  class `shidashi-clipboard-output`, which the clipboard output binding
  finds.
  [`card_tool()`](https://dipterix.org/shidashi/reference/card_tool.md)
  adds `action-button` to every tool that has an `inputId`
  (`pkg-r/R/card-tool.R:58-59`) and gives the element that id (`:74`).
- R Shiny 1.16.0’s client checks every id it binds
  (`bindingsRegistry.checkValidity()` in `shiny/www/shared/shiny.js`).
  An id used by an input and an output gets the message “Shared
  input/output ID was found”, which `showShinyClientMessage()` writes
  with `console.warn()`, and shows as a “Shiny Client Errors” panel only
  in dev mode (`shiny::devmode(TRUE)`).
- Measured on the Python app before the Python fix: py-shiny runs in dev
  mode by default (`shiny run`, `shiny.run_app()`), and the panel
  appeared on the Cards and Widgets pages.
- Measured on the R app, which does not run in dev mode: no panel, but
  while the page loads the console gets the warning “\[shiny\] Shared
  input/output IDs were found”, listing every clipboard tool’s id, twice
  on the Cards page and three times on the Widgets page. The Demo and
  Session Events pages, which have no clipboard card tool, log none.

**Difference.** The function is an output
([`clipboardOutput()`](https://dipterix.org/shidashi/reference/clipboardOutput.md),
filled by
[`renderClipboard()`](https://dipterix.org/shidashi/reference/clipboardOutput.md));
the action-button input is a side effect of reusing
[`card_tool()`](https://dipterix.org/shidashi/reference/card_tool.md).
Nothing reads the input: no code in `pkg-r`, its templates or
`rave-pipelines` reads `input[[<clipboard id>]]`.

**Consequences.**

- Every page with a clipboard card tool logs the warning while it loads
  (inferred for the pages below other than the demo pages): R’s Cards
  and Widgets demo pages (`modules/card/R/aaa.R:9-13`,
  `modules/widgets/R/aaa.R:10-11`), every card from
  `show_ui_code(as_card = TRUE)` (`pkg-r/R/aaa.R:271-273`), and the
  “copy data” tool of `power_explorer` in `rave-pipelines`
  (`modules/power_explorer/R/module_html.R:1361`, an output that agents
  read with `shiny_output_result`).
- With `shiny::devmode(TRUE)`, those pages show the “Shiny Client
  Errors” panel.
- No wrong result was seen: the copy button and the output work, and the
  extra input is never read.

**Python port.** `output_clipboard(as_card_tool=True)` sets the id on
the card tool without making it an action button
(`pkg-py/src/shidashi/ui/_clipboard.py:40-51`). The R parity test
carries this one difference (`NOT_AS_IN_R`,
`pkg-py/tests/test_components.py:104`), and
`test_clipboard_tool_is_not_an_input` checks it. A possible R fix is the
same: set the id with
`htmltools::tagAppendAttributes(card_tool(...), id = outputId)` instead
of `inputId = outputId`.

## Shared JavaScript (pre-existing)

### J1. Stored session keys are never deleted (fixed in commit `fddcb53`)

Low; measured. Fixed in commit `fddcb53`. Affects browsers that open
apps with input broadcast enabled.

**Why it is an issue.** Each dashboard page load gets a new random
`shared_id` (`pkg-r/R/modules.R:430-433`: `rand_string(26)` unless the
`shidashi.shared_id` option is set), and the broadcast writes one
`shidashi-session-<shared_id>` key for it. The function that removes old
keys exists, but nothing calls it.

**Basis.** `inst/builtin-templates/bslib-bare/src/index.js:127-144`
defines `cleanLocalStorage()`, which drops keys older than one day
(`_storageDuration`, `:31`) and keeps at most 1000. No code in
`inst/builtin-templates/bslib-bare/src` calls it, and none did in the
commit that first defined it (`b93063b`, 2021). `broadcastSessionData`
reads with `ignoreDuration = true` (`:174`), so it never removes old
keys either.

**Difference.** The one-day duration and the cleanup function suggest
keys were meant to expire. They stay until the user clears the site’s
data.

**Consequences.** Usually small: the first write measured in R1 was 530
characters. Over many page loads, keys pile up for each host and port.
With R1 unfixed (released versions), one multi-MB key stays behind and
can fill the quota for later sessions (inferred).

**Fix (commit `fddcb53`).** Every page now calls `cleanLocalStorage()`
once while it starts
(`inst/builtin-templates/bslib-bare/src/index.js:1450-1453`, in
`_finalize_initialization()`). Pages inside a frame do too, so a
dashboard shown in an IDE viewer also cleans up. Through
`fromLocalStorage()` (`:95-125`) the call removes `shidashi-session-*`
keys older than one day and keys it cannot read, then keeps the 1000
newest. The notification key `shidashi-session` has no trailing dash, so
it is left alone. Both bundles were rebuilt, and `pkg-r/NEWS.md` has an
entry under 0.3.2.

- Browser test, run the same way before and after: one key saved two
  days earlier and one saved a minute earlier were seeded, then the
  dashboard was opened, the theme toggled twice and a module tab opened.
  Before: both keys stayed. After: only the recent one. No console
  errors either time.
- One behavior change (read, not run): in a dashboard where no input
  changed for more than a day, the next page to open removes the shared
  key. Pages never read that key when they load. They receive it only
  when another page writes (the `storage` listener, `:1520-1536`), and
  that write now starts a fresh key with only the writing page’s inputs.
  So a page opened after the cleanup gets the other pages’ older inputs
  only once those pages change an input again. The listener already
  ignores notifications older than a day (`:1529`), so this matches the
  one-day lifetime the code sets.

### J2. Calls queued while a page loads wait for a later call

Low; measured. Found on 2026-12-15 in the M1b browser check. Not fixed:
it is for the maintainer to decide. The code is older than the `py`
branch, and R and Python behave the same.

**Why it is an issue.** The page script queues its calls to Shiny until
Shiny is ready, and runs the queue only once the page has also finished
loading. It checks the queue when the session starts and whenever a new
call comes in, but not when the page finishes loading. When the session
starts first, the queued calls wait for the next call, which may not
come.

**Basis.**

- `ensureShiny()`
  (`inst/builtin-templates/bslib-bare/src/index.js:44-62`) runs the
  queued calls only when `document.readyState === 'complete'` and
  `shiny_connected` is true (`:51-52`). It runs on
  `shiny:sessioninitialized` (`:2474-2478`) and on each new call;
  nothing runs it on the window’s `load` event.
- `broadcastEvent()` (`:316-333`), which sets `@shidashi_event@`, goes
  through this queue, and so does the page’s reply to the server’s
  `shidashi.get_theme` message (`:1887-1889`, then `_reportTheme()` at
  `:376-393`). Both packages send `shidashi.get_theme` when a page’s
  session is registered (R twice: `pkg-r/R/globals.R:437` and `:481`;
  Python once: `pkg-py/src/shidashi/_events.py:123`), and
  [`get_theme()`](https://dipterix.org/shidashi/reference/fire_event.md)
  returns the light default until the reply arrives
  (`pkg-r/R/globals.R:1065-1077`).
- Measured with a test browser on a module page opened on its own
  (`/?module=demo`), three loads per app: `shiny:sessioninitialized`
  fired while `document.readyState` was still `interactive`, the page
  reached `complete` afterwards, and none of the six loads sent a theme
  reply.
- Measured five seconds after such a load: 4 calls (Python) and 5
  calls (R) were still queued: the `@shidashi_focus@` report, the
  `@shidashi_active_module@` report, the card tab scan, and the theme
  reply (twice in R). On the dashboard page itself, 1 call (Python) and
  3 calls (R) were still queued. Calling `window.shidashi.ensureShiny()`
  by hand sent the queue, and both apps then redrew the Demo plots in
  the dark theme.
- The `readyState` condition dates from the file’s first commit
  (`9e551c1e`). Before F1 the queue ran on `shiny:connected`, which
  fires even earlier than `shiny:sessioninitialized`, so F1 did not
  cause this.

**Difference.** The queue is there to hold calls until Shiny can take
them, not to hold them after Shiny is ready.

**Consequences.**

- A module page opened on its own, in the dark theme, draws its
  [`get_theme()`](https://dipterix.org/shidashi/reference/fire_event.md)
  plots with the light default (white plots on a dark page) until some
  later call runs the queue, for example a theme toggle. Measured on the
  Demo page in both apps: over the direct loads of the M1b check, R’s
  reply arrived in time in 2 of 8 loads and Python’s in none of 8.
  py-shiny sends `shidashi.get_theme` sooner after the page connects
  (about 2 ms against R’s 8 ms), so Python loses the race more often.
- Inside the dashboard, the Demo plots had the dark theme in every run
  made (two per app); not checked further.
- The `@shidashi_focus@` report of such a page also waits. R records it
  as the session’s latest activity (`pkg-r/R/globals.R:484-496`), which
  agents use to choose the module they work on, so an agent may prefer
  another page until this one sends a later call (inferred, not run).
  [`active_module()`](https://dipterix.org/shidashi/reference/module_info.md)
  falls back to
  [`current_module()`](https://dipterix.org/shidashi/reference/module_info.md)
  while its input is missing (`pkg-r/R/modules.R:183-196`), so the late
  `@shidashi_active_module@` report changes little.
- A possible fix: also run `ensureShiny()` on the window’s `load` event,
  in `_init()`.

## Both packages and templates

### S1. The 500 page shows the full traceback to any visitor (intended)

Intended (maintainer, 2026-12-15): the 500 page is a debugging aid, and
RAVE is never hosted on the public internet. Nothing was changed.

**What it does.** R: `pkg-r/R/ui-adminlte.R:39-58` puts the error
message and `traceback(e)` into `views/500.html`, or into the response
when that file is missing. Python copies this on purpose, for parity:
`pkg-py/src/shidashi/_app.py:100-109`, including the fallback page at
`:109`.

**What it means.** Anyone who can reach the app and trigger a page
error, for example through the `page500` demo module, sees server file
paths, code lines and error text. In local, single-user use, as RAVE
runs, that is only the developer.

### S2. Font Awesome 5 is loaded from a CDN on top of the bundled Font Awesome 6 (intended)

Intended (maintainer, 2026-12-15): Font Awesome keeps renaming its
icons, so the templates pin version 5.15.4 to keep the icon names that
apps use valid. Nothing was changed.

**What it does.** Each page loads Font Awesome twice: the bundled 6.5.2
copy, and 5.15.4 from cdnjs. `views/header.html:15` in both templates
(`pkg-r/inst/builtin-templates/bslib-bare/views/header.html` and
`pkg-py/src/shidashi/builtin-templates/bslib-bare/views/header.html`)
links
`https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/css/all.min.css`.
Measured on the Python app:

- the stylesheets load in the order
  `lib/font-awesome-6.5.2/css/all.min.css`, `v4-shims.min.css`, then the
  CDN file;
- `.fas` icons get the “Font Awesome 5 Free” font, so the CDN copy wins
  the cascade;
- an icon that exists only in version 6 (`fa-person-rays`) still
  renders;
- the R and Python screenshots show the same icons.

**What it means.**

- Each page load contacts `cdnjs.cloudflare.com`, which sees the
  visitor’s IP address.
- Offline, or behind a firewall that blocks the CDN, the request fails
  with a console error, and only the bundled version 6 styles the icons
  (inferred, not run offline).
- A stylesheet in `<head>` blocks rendering, so a network that drops the
  request instead of refusing it could hold the page until the browser
  gives up (inferred).
- No icon problem was found.

## Python package (new code on `py`)

### P1. A module that fails to import also ends the 500 page’s session (intended)

Intended (maintainer, 2026-12-15): the 500 page is a debugging aid.
Nothing was changed. The error handling planned for Python, which keeps
sessions running after errors, may change this as well.

**What happens (read, not run).** When `modules/<id>/module.py` raises
on import, the page fails to render and the 500 page is shown. The 500
page is served at the same `?module=<id>` address and starts its own
Shiny session. In that session `run_module()` imports the module again,
and the same error ends the session.

**Basis.** `pkg-py/src/shidashi/_app.py:100-109` renders the 500 page.
At `:173-179`, `run_module()` takes the module from the page address and
calls `import_module(...).module_server(...)` when `module.py` exists.
Python does not cache a failed import, so the error repeats. The R
package behaves the same way.

**What it means.** Mostly cosmetic: the error text is already on the
page. Shiny probably greys the page out as disconnected (not run), and
the server log shows the traceback twice.

### P2. `module.py` without `module_server` shows an error toast (before M1b: ended the session)

Low; read, and since M1b covered by a test. Kept open by the
maintainer’s decision (2026-12-15: only severe bugs are fixed). None of
the shipped modules is affected: each `module.py` defines
`module_server` (`page500` has no `module.py`).

**Why it is an issue.** `run_module()` calls `module_server` whenever
`module.py` exists. A module that defines only `module_ui`, such as a
static page, gets
`AttributeError: module 'modules.<id>.module' has no attribute 'module_server'`
in its session.

**Basis.** `pkg-py/src/shidashi/_app.py:178-179`.

**Difference.** The docstring of `run_module()` (`_app.py:160-165`) says
the function is called “if that file exists”, but does not say the
function is required. A missing `module.py` is fine; a missing function
is fatal.

**Consequences.** Before M1b, the page rendered, then its session ended
(the page probably greyed out); the log named the missing function.
Since M1b, `run_module()` catches the error
(`pkg-py/src/shidashi/_app.py:219-223`): the session stays open, the
traceback goes to the log, and a red toast names the missing function
(`test_module_without_module_server_shows_toast`,
`pkg-py/tests/test_app.py:528`). A page without server code, such as a
static page, still has to define `module_server` to avoid the toast.
Workaround: define an empty `@module.server` function. Possible fix:
treat a missing `module_server` like a missing `module.py`.

### P3. A `View` subclass whose `__init__` raises gives a plain-text 500 (intended)

Intended (maintainer, 2026-12-15): the 500 page is a debugging aid.
Nothing was changed. Affects only app developers who subclass `View`.

**What happens (read, not run).** `App.page()` creates the view
(`pkg-py/src/shidashi/_app.py:94`) before its `try` block (`:95-109`),
so an exception in a custom `View.__init__` reaches Starlette. Every
other page error shows `views/500.html` with the message and traceback;
this one shows Starlette’s plain “Internal Server Error”.

**What it means.** The developer sees no details in the browser; the
traceback is in the server console.

## Fixed on `py` (commit `7031e26`)

### F1. Inputs sent before Shiny’s `init` message were rejected by Shiny for Python

**What was wrong.** shiny.js triggers `shiny:connected` before it sends
its `init` message, and shidashi sent its queued inputs on
`shiny:connected`. R’s Shiny accepts that order. Shiny for Python
rejects any input that arrives before `init` with a `ProtocolError` and
closes the session.

**Fix.** `inst/builtin-templates/bslib-bare/src/index.js:2459-2473`:
`shiny:connected` now only registers the message handlers. The queue is
sent on `shiny:sessioninitialized`, which fires after the server’s
`config` message, and so after `init`. The event exists since R Shiny
1.0.2, and `pkg-r` requires `shiny (>= 1.7.0)`. Both bundles were
rebuilt, and `pkg-r/NEWS.md` has an entry under 0.3.2.

**Evidence.** The browser test of the Python app went from 6 of 9 checks
passing to 9 of 9. The R tests pass (763). Screenshots of the R app with
the old and the new bundle are identical except for the moving busy
indicator.

**Remaining risk.** In R, queued inputs now reach the server slightly
later (after `config` rather than at `shiny:connected`). No visible
difference was found.

## Notes on py-shiny (not shidashi bugs)

### U1. `ui.page_html()` does not remove duplicate dependencies

`ui.page_html()` always adds requirejs, jQuery and Shiny, and does not
remove duplicates passed in `extra_deps`; the Bootstrap dependencies
from `ui.page_bootstrap()` include jQuery. shidashi reads these names
from `ui.page_html()` itself when it is imported
(`PAGE_HTML_DEPENDENCY_NAMES`,
`pkg-py/src/shidashi/_template.py:20-24`), so a renamed dependency is
followed automatically, and leaves them out (`resolve_dependencies`,
`:27`). Tests check that jQuery loads once
(`pkg-py/tests/test_app.py:68-69`) and that the view adds no jQuery
(`pkg-py/tests/test_view.py:60-67`,
`pkg-py/tests/test_template.py:65,76`). No effect today; this could be
reported upstream.

### U2. `PageHtmlDocument` is not public

`ui.page_html()` returns a `PageHtmlDocument`, which py-shiny does not
export. `_app.py` imports it from `shiny.ui._page` for type checking
only (`pkg-py/src/shidashi/_app.py:25-27`), and
`test_no_runtime_imports_from_private_shiny_modules`
(`pkg-py/tests/test_app.py:194`) keeps private imports out of run time.
No effect at run time; if py-shiny moves the class, only pyright
complains.

## Housekeeping

### N1. Non-ASCII characters that predate the `py` work

Listed because the project keeps its files ASCII:

- `inst/builtin-templates/bslib-bare/src/index.js`: comments at lines
  360, 1109, 1113, 1118, 1445, 1534, 1569, 1585, 1592 and 1610.
- Line 53 of both built bundles (`www/shidashi/js/index.js` in each
  template): the license comment of clipboard.js, which should stay as
  published.
- `pkg-r/R/globals.R`: roxygen text at lines 223, 232, 236 and 250, and
  a comment at line 508.
- `pkg-r/NEWS.md:152`.
- `pkg-py/src/shidashi/lib/font-awesome/LICENSE.txt:64`: vendored
  license text, which should stay as published.
