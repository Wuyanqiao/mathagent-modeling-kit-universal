import { parse, stringify } from 'smol-toml'
import type { SecretChange } from '@modus/shared'
import type { Storage } from '../plugins/storage'
import { readOptional, writePrivate } from './private-files'

// Only these settings belong to the kit. Leave custom fields in the user's TOML file
// and keep all four credentials in separate SecretStore entries.
const fields = {
  runtime: ['dir', 'prefer_runtime_python_for_compute'],
  image: ['enabled', 'protocol', 'base_url', 'model', 'max_attempts_per_figure', 'max_figures_per_project', 'min_vision_score'],
  vision: ['enabled', 'base_url', 'model', 'inherit_from_reviewer'],
  reviewer: ['enabled', 'base_url', 'model', 'timeout_seconds'],
  scholar: ['enabled', 'aminer_base_url'],
  defaults: ['figure_lang', 'default_preset', 'subagent_mode'],
} as const
type Section = keyof typeof fields
const sections = Object.keys(fields) as Section[]
const secretKeys: Partial<Record<Section, string>> = {
  image: 'api_key', vision: 'api_key', reviewer: 'api_key', scholar: 'aminer_api_key',
}
type Settings = Record<string, unknown>
export type KitSettings = Record<string, Settings>

function parseConfig(text: string): KitSettings {
  // TOML diagnostics can include the offending line, which may contain an API key.
  let parsed: Settings
  try {
    parsed = parse(text)
  } catch {
    throw new Error('Invalid MathAgent config.toml')
  }
  const result: KitSettings = {}
  for (const section of sections) {
    const value = parsed[section]
    if (value === undefined) continue
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
      throw new Error(`Expected a TOML table for [${section}]`)
    }
    result[section] = value as Settings
  }
  return result
}

// Group complete TOML statements, including multiline strings and arrays. The document
// has already passed validation, so incomplete lines can be joined until parse succeeds.
function* statements(text: string) {
  let source = ''
  for (const line of text.match(/[^\n]*\n|[^\n]+$/g) ?? []) {
    source += line
    let parsed: Settings
    try { parsed = parse(source) } catch { continue }
    const key = Object.keys(parsed)[0]
    yield { source, key, value: key ? parsed[key] : undefined }
    source = ''
  }
  if (source) throw new Error('Unsupported TOML syntax')
}

function literal(value: unknown): string {
  if (typeof value !== 'string' && typeof value !== 'boolean' && !Number.isFinite(value)) {
    throw new Error('MathAgent settings must be scalar values')
  }
  return stringify({ value }).replace(/^value\s*=\s*/, '').trimEnd()
}

function replaceValue(source: string, value: string): string {
  const start = source.match(/^[^=]+=\s*/)![0]
  // Only a # following a complete value can start an inline comment.
  let end = source.length
  for (let i = source.indexOf('#'); i !== -1; i = source.indexOf('#', i + 1)) {
    try { parse(source.slice(0, i)) } catch { continue }
    end = i
    break
  }
  return start + value + source.slice(source.slice(0, end).trimEnd().length)
}

function patchConfig(text: string, patch: KitSettings): string {
  const current = parseConfig(text)
  const edits = new Map<string, Map<string, string>>()
  for (const [section, values] of Object.entries(patch)) {
    if (!Object.hasOwn(fields, section)) throw new Error('Unknown MathAgent config section')
    const changes = new Map<string, string>()
    for (const [key, value] of Object.entries(values)) {
      if (!/^[A-Za-z0-9_-]+$/.test(key)) throw new Error('Invalid MathAgent config key')
      if (current[section]?.[key] !== value) changes.set(key, literal(value))
    }
    if (changes.size) edits.set(section, changes)
  }
  if (!edits.size) return text
  const newline = text.includes('\r\n') ? '\r\n' : '\n'
  let result = ''
  let section = ''
  function append(entries: Map<string, string>): void {
    for (const [key, value] of entries) {
      if (result && !result.endsWith('\n')) result += newline
      result += key + ' = ' + value + newline
    }
  }
  function finishSection(): void {
    const changes = edits.get(section)
    if (changes) append(changes)
    edits.delete(section)
  }
  for (const { source, key, value } of statements(text)) {
    if (source.trimStart().startsWith('[')) {
      finishSection()
      section = key && value && typeof value === 'object' && !Object.keys(value).length ? key : ''
    }
    const changes = edits.get(section)
    if (key && changes?.has(key) && !source.trimStart().startsWith('[')) {
      if (typeof value === 'object') throw new Error('Cannot overwrite a structured TOML setting')
      result += replaceValue(source, changes.get(key)!)
      changes.delete(key)
    } else {
      result += source
    }
  }
  finishSection()
  for (const [name, changes] of edits) {
    if (result) result += newline
    result += '[' + name + ']' + newline
    append(changes)
  }
  parseConfig(result)
  return result
}

export class KitConfig {
  constructor(readonly path: string) {}

  private source(): string {
    return readOptional(this.path)?.toString('utf8').replace(/^\uFEFF/, '') ?? ''
  }

  /** Raw values for the local kit bridge only. Never forward this object to a renderer. */
  read(): KitSettings {
    return parseConfig(this.source())
  }

  write(patch: KitSettings): void {
    const text = this.source()
    const result = patchConfig(text, patch)
    if (result !== text) writePrivate(this.path, result)
  }
}

function sectionValues(section: Section, source?: Settings): Settings {
  const values: Settings = {}
  for (const key of fields[section]) {
    const value = source?.[key]
    if (typeof value === 'boolean' || typeof value === 'string' || Number.isFinite(value)) values[key] = value
  }
  return values
}

function* kitImports(file: KitSettings) {
  for (const section of sections) {
    const source = file[section]
    if (!source) continue
    const secretKey = secretKeys[section]
    let change: SecretChange | undefined
    if (secretKey) {
      const secret = source[secretKey]
      change = typeof secret === 'string' && secret.trim() ? { action: 'set', value: secret } : { action: 'clear' }
    }
    yield { id: 'kit:' + section, values: sectionValues(section, source), change }
  }
}

function exportKit(storage: Storage, secrets: Record<string, string | undefined>) {
  const file: KitSettings = {}
  for (const section of sections) {
    const source = storage.getConfig<Settings>('kit:' + section)
    const secretKey = secretKeys[section]
    if (!source && !secrets[section]) continue
    const values = sectionValues(section, source)
    if (secretKey) values[secretKey] = secrets[section] ?? ''
    file[section] = values
  }
  storage.config.write(file)
}

export function syncKitConfig(storage: Storage, direction: 'from-kit' | 'to-kit'): void {
  if (direction === 'to-kit') {
    const secrets: Record<string, string | undefined> = {}
    for (const section of Object.keys(secretKeys)) secrets[section] = storage.secrets.get('kit:' + section)
    return exportKit(storage, secrets)
  }
  for (const { id, values, change } of kitImports(storage.config.read())) {
    if (change?.action === 'set') storage.secrets.set(id, change.value)
    if (change?.action === 'clear') storage.secrets.delete(id)
    storage.saveConfig(id, values)
  }
}

export async function syncKitConfigAsync(storage: Storage, direction: 'from-kit' | 'to-kit'): Promise<void> {
  if (direction === 'to-kit') {
    const secrets: Record<string, string | undefined> = {}
    for (const section of Object.keys(secretKeys)) secrets[section] = await storage.readSecret('kit:' + section)
    return exportKit(storage, secrets)
  }
  for (const { id, values, change } of kitImports(storage.config.read())) {
    if (change) await storage.changeSecret(id, change)
    storage.saveConfig(id, values)
  }
}
