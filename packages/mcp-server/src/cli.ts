#!/usr/bin/env node
import { parseArgs } from 'node:util'
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js'
import { PythonRuntime } from '@modus/harness-core/kit'
import type { HarnessContext } from '@modus/harness-core'
import { resolveCliOptions } from './paths'
import { createMcpSession } from './session'

async function main() {
  const { values } = parseArgs({
    options: {
      'kit-root': { type: 'string' }, 'data-dir': { type: 'string' }, python: { type: 'string' },
      'server-name': { type: 'string' }, 'config-path': { type: 'string' }, help: { type: 'boolean', short: 'h' },
    },
  })
  const { help, 'server-name': name, ...paths } = values
  if (help) {
    console.error('modus-mcp [--kit-root PATH] [--data-dir PATH] [--python EXE] [--server-name NAME] [--config-path FILE]')
    return
  }
  const options = resolveCliOptions(paths)
  const publish: HarnessContext['publish'] = (channel, payload) => {
    if (channel === 'bridge.stderr' && 'message' in payload) process.stderr.write(String(payload.message))
  }
  const python = new PythonRuntime({ options, publish })
  const session = createMcpSession({ options, python, publish }, 'stdio', name)
  const transport = new StdioServerTransport()
  const ended = new Promise<void>(end => {
    process.stdin.once('end', end).once('close', end).once('error', () => end())
    process.stdout.once('error', () => end())
    process.once('SIGINT', end).once('SIGTERM', end).once('SIGHUP', end)
    session.server.onclose = end
  })
  try {
    await session.server.connect(transport)
    await ended
  } finally {
    await session.server.close()
    await session.dispose()
    await python.dispose()
  }
}

main().catch(error => {
  console.error(error instanceof Error ? error.message : 'MCP server failed')
  process.exitCode = 1
})
