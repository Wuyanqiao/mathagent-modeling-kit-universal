import { build } from 'esbuild'
import { isBuiltin } from 'node:module'
import { fileURLToPath } from 'node:url'

const options = {
  absWorkingDir: fileURLToPath(new URL('.', import.meta.url)),
  bundle: true, metafile: true, platform: 'node', external: ['electron'], target: 'node22',
}

const bundles = await Promise.all([
  build({
    ...options, entryPoints: ['src/main/index.ts'], outfile: 'dist/main.mjs', format: 'esm',
    // Some bundled CommonJS libraries require Node builtins at runtime.
    banner: { js: "import { createRequire } from 'node:module'; const require = createRequire(import.meta.url)" },
  }),
  build({
    ...options, entryPoints: ['src/preload/index.ts'], outfile: 'dist/preload.cjs', format: 'cjs',
  }),
])

// app.asar contains no node_modules. Catch optional CommonJS dependencies
// left external by esbuild, including imports hidden behind try/catch.
for (const { metafile } of bundles) {
  for (const [file, { imports }] of Object.entries(metafile.outputs)) {
    for (const { path, external } of imports) {
      if (external && path !== 'electron' && !isBuiltin(path)) {
        throw new Error(`${file} has an unbundled dependency: ${path}`)
      }
    }
  }
}
