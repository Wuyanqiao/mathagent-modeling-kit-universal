import { isDeepStrictEqual } from 'node:util'
import { parse, stringify } from 'smol-toml'
import { isMap, isSeq, parseDocument, type Document, type YAMLMap, type YAMLSeq } from 'yaml'
import { MCP_COMPATIBILITY_ALIAS as server, type ConfigFormat } from '@modus/shared'

type Fields = Record<string, unknown>
export interface Launcher { command: string; args: string[] }
export interface ConfigState {
  present: boolean
  current: boolean
  render(remove: boolean): string
}

function object(value: unknown): value is Fields {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function matches(entry: unknown, launcher: Launcher): boolean {
  return object(entry) && entry.command === launcher.command &&
    isDeepStrictEqual(entry.args === undefined ? [] : entry.args, launcher.args) &&
    entry.enabled !== false && entry.disabled !== true && !entry.url &&
    (!entry.type || entry.type === 'stdio') && (!entry.transport || entry.transport === 'stdio')
}

function servers(value: unknown) {
  if (value === undefined) return {}
  if (!object(value)) throw new Error('Expected an MCP server map')
  return value
}

function jsonConfig(text: string, launcher: Launcher): ConfigState {
  const root: unknown = text.trim() ? JSON.parse(text) : {}
  if (!object(root)) throw new Error('Expected a JSON object')
  const entries = servers(root.mcpServers)
  return {
    present: Object.hasOwn(entries, server),
    current: matches(entries[server], launcher),
    render(remove) {
      if (remove) delete entries[server]
      else entries[server] = launcher
      root.mcpServers = entries
      return JSON.stringify(root, null, 2) + '\n'
    },
  }
}

// Parse complete statements so a header inside a multiline string is never treated as a table.
function* statements(text: string) {
  let source = ''
  for (const line of text.match(/[^\n]*\n|[^\n]+$/g) ?? []) {
    source += line
    let parsed
    try { parsed = parse(source, { integersAsBigInt: true }) } catch { continue }
    yield { source, parsed }
    source = ''
  }
  if (source) throw new Error('Incomplete TOML statement')
}

function trailingComment(source: string) {
  // A '#' inside a quoted value or a key is not a comment.
  for (let i = source.indexOf('#'); i !== -1; i = source.indexOf('#', i + 1)) {
    try { parse(source.slice(0, i)) } catch { continue }
    return source.slice(i)
  }
  return ''
}

function patchToml(text: string, launcher: Launcher, remove: boolean) {
  let section: 'root' | 'servers' | 'ours' | 'other' = 'root'
  let result = ''
  let append: Fields = {}
  for (const { source, parsed } of statements(text)) {
    const line = source.trim()
    if (line === `# BEGIN ${server} MCP` || line === `# END ${server} MCP`) continue
    if (line.startsWith('#') || !line) {
      result += source
      continue
    }
    const table = parsed.mcp_servers
    if (line.startsWith('[')) {
      section = !object(table) ? 'other'
        : Object.hasOwn(table, server) ? 'ours'
        : Object.keys(table).length === 0 ? 'servers' : 'other'
    } else if (section === 'root' && object(table)) {
      // An inline mcp_servers map is sealed. Move its contents to ordinary tables at EOF.
      if (/^(?:mcp_servers|"mcp_servers"|'mcp_servers')\s*=/.test(line)) {
        append = { ...table }
        delete append[server]
        result += trailingComment(source)
        continue
      }
      if (Object.hasOwn(table, server)) {
        result += trailingComment(source)
        continue
      }
    } else if (section === 'servers' && Object.hasOwn(parsed, server)) {
      result += trailingComment(source)
      continue
    }
    result += section === 'ours' ? trailingComment(source) : source
  }
  if (!remove) append[server] = { ...launcher, tool_timeout_sec: 300 }
  if (Object.keys(append).length) {
    if (result && !result.endsWith('\n')) result += '\n'
    result += stringify({ mcp_servers: append })
  }
  // Refuse syntaxes we cannot safely edit instead of silently dropping a neighbouring setting.
  function unrelated(input: string) {
    const root = parse(input, { integersAsBigInt: true })
    const entries = servers(root.mcp_servers)
    delete entries[server]
    if (!Object.keys(entries).length) delete root.mcp_servers
    return root
  }
  if (!isDeepStrictEqual(unrelated(result), unrelated(text))) throw new Error('Unsafe TOML edit')
  return result
}

function tomlConfig(text: string, launcher: Launcher): ConfigState {
  const entries = servers(parse(text, { integersAsBigInt: true }).mcp_servers)
  return {
    present: Object.hasOwn(entries, server),
    current: matches(entries[server], launcher),
    render: remove => patchToml(text, launcher, remove),
  }
}

const client = '@deepseek-ai/dsh-mcp-client'
const id = server + '-mcp'

function withoutKitMarkers(comment: string | null | undefined) {
  return comment?.split('\n').filter(line => line.trim() !== `BEGIN ${server} MCP` &&
    line.trim() !== `END ${server} MCP`).join('\n') || null
}

function yamlConfig(text: string, launcher: Launcher): ConfigState {
  const doc: Document = parseDocument(text, { intAsBigInt: true })
  if (doc.errors.length) throw new Error('Invalid YAML')
  doc.contents ??= doc.createNode([])
  const operations = doc.contents
  if (!isSeq(operations)) throw new Error('Expected a dsh patch sequence')
  const targets: { op: YAMLMap; items: YAMLSeq; item: YAMLMap }[] = []
  for (const op of operations.items) {
    if (!isMap(op)) continue
    const items = op.get('insert')
    if (!isSeq(items)) continue
    for (const item of items.items) {
      if (isMap(item) && (item.get('id') === id ||
        (item.get('name') === client && item.getIn(['config', 'serverName']) === server))) {
        targets.push({ op, items, item })
      }
    }
  }
  const target = targets[0]?.item
  const config = target?.get('config')
  return {
    present: targets.length > 0,
    current: targets.length === 1 && target?.get('name') === client && isMap(config) &&
      config.get('serverName') === server && config.get('transport') === 'stdio' && matches(config.toJSON(), launcher),
    render(remove) {
      const entry = {
        id, name: client,
        config: { serverName: server, transport: 'stdio', ...launcher, toolCallTimeoutMs: 300000, failOnStartupError: false },
      }
      doc.comment = withoutKitMarkers(doc.comment)
      doc.commentBefore = withoutKitMarkers(doc.commentBefore)
      for (const op of operations.items) {
        if (isMap(op)) op.commentBefore = withoutKitMarkers(op.commentBefore)
      }
      // A single insert can also install unrelated plugins. Edit only the matching list items.
      for (const { op, items, item } of targets) {
        const index = items.items.indexOf(item)
        if (!remove && item === target) {
          const replacement = doc.createNode(entry)
          if (item.commentBefore) replacement.commentBefore = item.commentBefore
          items.set(index, replacement)
        } else {
          items.delete(index)
          if (!items.items.length) {
            op.delete('insert')
            if (!op.items.length) {
              if (op.commentBefore) doc.commentBefore = [doc.commentBefore, op.commentBefore].filter(Boolean).join('\n')
              operations.delete(operations.items.indexOf(op))
            }
          }
        }
      }
      if (!remove && !target) operations.add(doc.createNode({ insert: [entry] }))
      return doc.toString({ lineWidth: 0 })
    },
  }
}

/** Keep parser diagnostics private. They can contain a user's API credentials. */
export function inspectConfig(format: ConfigFormat, input: string, launcher: Launcher): ConfigState {
  const text = input.replace(/^\uFEFF/, '')
  const parseConfig = { json: jsonConfig, toml: tomlConfig, yaml: yamlConfig }[format]
  let state
  try { state = parseConfig(text, launcher) } catch { throw new Error(`Invalid ${format} agent configuration`) }
  return {
    ...state,
    render(remove) {
      try {
        const result = state.render(remove)
        const check = parseConfig(result, launcher)
        if (remove ? check.present : !check.current) throw new Error()
        const eol = input.includes('\r\n') ? '\r\n' : '\n'
        return (input.startsWith('\uFEFF') ? '\uFEFF' : '') + result.replace(/\r?\n/g, eol)
      } catch {
        throw new Error(`Cannot safely edit ${format} agent configuration`)
      }
    },
  }
}
