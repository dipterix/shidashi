// Runs a command with the repository's Python virtual environment active, so
// the npm scripts in the root package.json work whether or not the shell has
// activated it:
//
//   node devs/tools/venv.mjs <command> [args...]
//
// The environment is the active one ($VIRTUAL_ENV) when there is one, else
// .venv in the repository root. Like the venv's activate script, this puts the
// environment's bin folder first on PATH, so `pyright` also resolves imports
// with this environment's Python.

import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const venv = process.env.VIRTUAL_ENV || path.join(root, '.venv');
const windows = process.platform === 'win32';
const bin = path.join(venv, windows ? 'Scripts' : 'bin');

const [command, ...args] = process.argv.slice(2);
if (!command) {
  console.error('Usage: node devs/tools/venv.mjs <command> [args...]');
  process.exit(2);
}
if (!existsSync(path.join(bin, windows ? 'python.exe' : 'python'))) {
  console.error(
    `No Python virtual environment in ${venv}. From the repository root, run:\n` +
    '  python3 -m venv .venv               (Python 3.11 or newer)\n' +
    '  .venv/bin/pip install -e ".[dev]"   (Windows: .venv\\Scripts\\pip)'
  );
  process.exit(1);
}

const env = { ...process.env, VIRTUAL_ENV: venv };
delete env.PYTHONHOME;
// Windows spells it Path: change the spelling that is there, so the child
// sees one PATH.
const pathKey = Object.keys(env).find((k) => k.toUpperCase() === 'PATH') ?? 'PATH';
env[pathKey] = bin + path.delimiter + (env[pathKey] ?? '');

const result = spawnSync(command, args, { stdio: 'inherit', env });
if (result.error) {
  console.error(`${command}: ${result.error.message}; is it installed in ${venv}?`);
  process.exit(1);
}
process.exit(result.status ?? 1);
