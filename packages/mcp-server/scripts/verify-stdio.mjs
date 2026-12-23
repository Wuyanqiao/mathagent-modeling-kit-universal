import assert from 'node:assert/strict'
import { mkdir, stat, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js'
import { KIT_TOOLS } from '../../shared/src/kit.ts'

// Use a real client from outside the checkout. The launcher must discover
// both its Electron executable and the kit without any path overrides.
export async function verifyStdio(command, home) {
  const client = new Client({ name: 'modus-package-check', version: '1.0.0' })
  const transport = new StdioClientTransport({
    command, cwd: home,
    env: {
      MODUS_DATA_DIR: join(home, '.modus'),
      MATHAGENT_CONFIG: join(home, 'config.toml'),
      ...(process.env.MODUS_PYTHON && { MODUS_PYTHON: process.env.MODUS_PYTHON }),
    },
  })
  try {
    await client.connect(transport)
    const { tools } = await client.listTools()
    const names = tools.map(tool => tool.name).sort()
    assert.equal(names.length, 38)
    assert.deepEqual(names, [...KIT_TOOLS].sort())
    console.log(`Packaged MCP returned ${names.length} tools: ${names.join(', ')}`)

    // The Python worker must be able to launch Electron as Node again for
    // the vendored Word engine, including its nested dependency distributions.
    const workspace = join(home, 'Word export')
    await mkdir(join(workspace, 'paper'), { recursive: true })
    await writeFile(join(workspace, 'paper/main.md'), '# Model\n\nMinimize $f(x) = x^2 + 1$.\n')
    const result = await client.callTool({ name: 'export_docx', arguments: { workspace } })
    assert.equal(result.isError, false, JSON.stringify(result.content))
    assert.ok((await stat(join(workspace, 'paper/main.docx'))).size > 0)
    console.log('Packaged DOCX export passed')
  } finally {
    await client.close()
  }
}
