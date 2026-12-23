import { chmod, writeFile } from 'node:fs/promises'
import { build } from 'esbuild'

// The resources/ copy can run without a workspace, TypeScript, or node_modules.
await build({
  entryPoints: ['src/cli.ts'],
  outfile: 'dist/cli.js',
  bundle: true,
  platform: 'node',
  format: 'esm',
  target: 'node20.19',
  banner: { js: "import { createRequire } from 'node:module'; const require = createRequire(import.meta.url)" },
})
await writeFile('dist/package.json', '{"type":"module"}\n')
for (const file of ['bin/modus-mcp', 'dist/cli.js']) await chmod(file, 0o755)
