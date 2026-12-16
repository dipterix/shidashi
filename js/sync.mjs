// Copy what both packages ship from its single source in this repository:
// the browser bundle built from js/src, the images in js/static, the MCP
// proxy in mcp-proxy/, and the page files of R's bslib-bare template, which
// the Python package runs as they are (both packages run one template
// syntax). The copies are committed, so the R package (pkg-r) and the Python
// package (pkg-py) each build on their own.
//
//   node js/sync.mjs           make every copy an exact mirror of its source
//   node js/sync.mjs --check   list the copies that differ; exit 1 if any do
//   node js/sync.mjs --force   copy even where the copies differ from each other
//
// The copies of one source are always written alike, so copies that differ
// from each other hold a change made in a copy, by hand or by a merge.
// Without --force such a source is not copied, and the change is kept: move
// it into the source first.
//
// `npm run build` (esbuild.config.mjs) runs the copy after every build.
// A fresh clone has no js/dist/ yet: --check then compares the R and the
// Python copies of the built files with each other.
//
// No dependencies, so CI can run --check before `npm ci`.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const R_TPL = 'pkg-r/inst/builtin-templates/bslib-bare';
const PY_TPL = 'pkg-py/src/shidashi/builtin-templates/bslib-bare';
const R_WWW = `${R_TPL}/www`;
const PY_WWW = `${PY_TPL}/www`;

// Each source (a file or a folder) and its copies, relative to the
// repository root. `built` marks the output of `npm run build`, which is not
// committed. `keep` names files directly inside a copied folder that belong
// to the copy: they are never compared, deleted or overwritten.
export const COPIES = [
  {
    from: 'js/dist/shidashi/js',
    to: [`${R_WWW}/shidashi/js`, `${PY_WWW}/shidashi/js`],
    built: true,
  },
  {
    from: 'js/dist/shidashi/css',
    to: [`${R_WWW}/shidashi/css`, `${PY_WWW}/shidashi/css`],
    built: true,
  },
  {
    from: 'js/static/img',
    to: [`${R_WWW}/shidashi/img`, `${PY_WWW}/shidashi/img`],
  },
  {
    from: 'js/static/favicon.ico',
    to: [`${R_WWW}/favicon.ico`, `${PY_WWW}/favicon.ico`],
  },
  {
    from: 'mcp-proxy/shidashi-proxy.mjs',
    to: [
      'pkg-r/inst/mcp-proxy/shidashi-proxy.mjs',
      'pkg-py/src/shidashi/mcp-proxy/shidashi-proxy.mjs',
    ],
  },
  // R's page files. pkg-py has its own module frame (views/module-ui.html),
  // which shows a module's py-shiny UI
  {
    from: `${R_TPL}/index.html`,
    to: [`${PY_TPL}/index.html`],
  },
  {
    from: `${R_TPL}/views`,
    to: [`${PY_TPL}/views`],
    keep: ['module-ui.html'],
  },
  {
    from: `${R_TPL}/modules/page500/module-ui.html`,
    to: [`${PY_TPL}/modules/page500/module-ui.html`],
  },
];

// Finder metadata on macOS, never copied or compared
const IGNORED = new Set(['.DS_Store']);

// The files at `rel` (a file or a folder) as sorted paths relative to it; a
// single file gives ['']. null when `rel` does not exist.
function listFiles(rel) {
  const abs = path.join(root, rel);
  if (!fs.existsSync(abs)) return null;
  if (!fs.statSync(abs).isDirectory()) return [''];
  const out = [];
  const walk = (dir, prefix) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if (IGNORED.has(entry.name)) continue;
      const name = prefix ? `${prefix}/${entry.name}` : entry.name;
      if (entry.isDirectory()) walk(path.join(dir, entry.name), name);
      else out.push(name);
    }
  };
  walk(abs, '');
  return out.sort();
}

const join = (rel, file) => (file ? `${rel}/${file}` : rel);
const read = (rel) => fs.readFileSync(path.join(root, rel));

// How the copy at `b` differs from `a`, one line per file; files named in
// `keep` belong to the copy and are skipped
function compare(a, b, keep = []) {
  const filesA = listFiles(a);
  const filesB = listFiles(b);
  if (filesA === null) return [`${a}: missing`];
  if (filesB === null) return [`${b}: missing`];
  const problems = [];
  const inB = new Set(filesB);
  for (const file of filesA) {
    if (keep.includes(file)) continue;
    if (!inB.has(file)) {
      problems.push(`${join(b, file)}: missing`);
    } else if (!read(join(a, file)).equals(read(join(b, file)))) {
      problems.push(`${join(b, file)}: differs from ${join(a, file)}`);
    }
  }
  const inA = new Set(filesA);
  for (const file of filesB) {
    if (!inA.has(file) && !keep.includes(file)) {
      problems.push(`${join(b, file)}: extra file, not in ${a}`);
    }
  }
  return problems;
}

// Replace the copy at `to` with an exact copy of `from`, except the files
// named in `keep`, which stay as they are
function mirror(from, to, keep = []) {
  const src = path.join(root, from);
  const dest = path.join(root, to);
  if (keep.length > 0 && fs.existsSync(dest)) {
    for (const name of fs.readdirSync(dest)) {
      if (!keep.includes(name)) {
        fs.rmSync(path.join(dest, name), { recursive: true, force: true });
      }
    }
  } else {
    fs.rmSync(dest, { recursive: true, force: true });
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.cpSync(src, dest, {
    recursive: true,
    filter: (file) =>
      !IGNORED.has(path.basename(file)) && !keep.includes(path.relative(src, file)),
  });
}

// Files the build writes next to the folders COPIES takes (a font or an image
// that an SCSS url() pulls in, for example) would reach neither package
function uncopiedBuildOutput() {
  const dist = 'js/dist/shidashi';
  if (!fs.existsSync(path.join(root, dist))) return [];
  const taken = new Set(COPIES.map(({ from }) => from));
  return fs
    .readdirSync(path.join(root, dist))
    .filter((name) => !IGNORED.has(name) && !taken.has(`${dist}/${name}`))
    .sort()
    .map((name) => `${dist}/${name}: built, but no entry in COPIES (js/sync.mjs) copies it`);
}

// Copy every source into its copies, or with `check`, only compare them.
// Without `force`, a source whose copies differ from each other is not
// copied (see the top of this file).
// Returns { ok, problems }: problems lists what is missing or differs.
export function sync({ check = false, force = false } = {}) {
  const problems = [];
  for (const { from, to, built, keep = [] } of COPIES) {
    if (listFiles(from) === null) {
      if (check && built) {
        // Not built yet (a fresh clone): the copies must at least agree
        for (const other of to.slice(1)) problems.push(...compare(to[0], other, keep));
      } else {
        problems.push(
          `${from}: missing` + (built ? '; run `npm run build` in js/ first' : '')
        );
      }
      continue;
    }
    if (check) {
      for (const dest of to) problems.push(...compare(from, dest, keep));
      continue;
    }
    // A copy that does not exist yet holds no change
    const present = to.filter((dest) => listFiles(dest) !== null);
    const drift = present.slice(1).flatMap((other) => compare(present[0], other, keep));
    if (drift.length > 0 && !force) {
      problems.push(
        ...drift,
        `${from}: not copied, because its copies differ from each other. ` +
          `Move the change you want to keep into ${from}, ` +
          'or run `node js/sync.mjs --force` to overwrite the copies'
      );
      continue;
    }
    for (const dest of to) mirror(from, dest, keep);
  }
  problems.push(...uncopiedBuildOutput());
  return { ok: problems.length === 0, problems };
}

// Run as a script (not imported by esbuild.config.mjs)
const isScript =
  process.argv[1] !== undefined &&
  fs.existsSync(process.argv[1]) &&
  fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url));

if (isScript) {
  const check = process.argv.includes('--check');
  const force = process.argv.includes('--force');
  const { ok, problems } = sync({ check, force });
  for (const problem of problems) console.error(`sync: ${problem}`);
  if (!ok) {
    if (check) {
      console.error(
        'sync: the package copies are out of date. If a copy holds a change you ' +
          'want to keep (from a merge, or an edit), move it into its source first. ' +
          'Then run `npm run build` in js/, or `node js/sync.mjs` after editing ' +
          "js/static, mcp-proxy/ or R's bslib-bare pages (index.html, views/, " +
          'modules/page500/module-ui.html)'
      );
    }
    process.exit(1);
  }
  console.log(
    check
      ? 'sync: every package copy matches its source'
      : "sync: copied the bundle, the images and the proxy into pkg-r and pkg-py, and R's " +
          'bslib-bare pages into pkg-py'
  );
}
