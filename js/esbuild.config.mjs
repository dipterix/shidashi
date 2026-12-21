import * as esbuild from 'esbuild';
import { sassPlugin } from 'esbuild-sass-plugin';
import path from 'path';
import { fileURLToPath } from 'url';
import { sync } from './sync.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const isWatch = process.argv.includes('--watch');

const buildOptions = {
  entryPoints: [
    path.resolve(__dirname, 'src/index.js'),
    path.resolve(__dirname, 'src/shidashi.scss'),
    path.resolve(__dirname, 'src/comments-standalone.js'),
    path.resolve(__dirname, 'src/comments-standalone.scss'),
  ],
  bundle: true,
  // Not committed: sync.mjs copies the build into the R package, and the
  // Python package's build copies it from there
  outdir: path.resolve(__dirname, 'dist/shidashi'),
  // JS goes to js/, CSS goes to css/
  entryNames: '[ext]/[name]',
  format: 'iife',
  globalName: 'Shidashi',
  sourcemap: true,
  minify: !isWatch,
  target: ['es2020'],
  plugins: [
    // jQuery is provided by Shiny at runtime — resolve to window.jQuery
    {
      name: 'jquery-external',
      setup(build) {
        build.onResolve({ filter: /^jquery$/ }, () => ({
          path: 'jquery',
          namespace: 'jquery-external',
        }));
        build.onLoad({ filter: /.*/, namespace: 'jquery-external' }, () => ({
          contents: 'module.exports = window.jQuery',
          loader: 'js',
        }));
      },
    },
    sassPlugin(),
    // After every successful build (and rebuild in watch mode), copy the
    // output into both packages
    {
      name: 'sync-packages',
      setup(build) {
        build.onEnd((result) => {
          if (result.errors.length > 0) return;
          const { ok, problems } = sync();
          for (const problem of problems) console.error(`sync: ${problem}`);
          if (!ok) process.exitCode = 1;
        });
      },
    },
  ],
  loader: {
    '.woff': 'file',
    '.woff2': 'file',
    '.ttf': 'file',
    '.eot': 'file',
    '.svg': 'file',
  },
};

if (isWatch) {
  const ctx = await esbuild.context(buildOptions);
  await ctx.watch();
  console.log('Watching for changes...');
} else {
  await esbuild.build(buildOptions);
  console.log('Build complete.');
}
