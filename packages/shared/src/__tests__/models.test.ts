import { describe, expect, it } from 'vitest'
import {
  defaultModelProfile, formatTokenCount, inferDefaultModelProfile, normalizeModelProfiles, normalizeProviderConfig, parseTokenCount,
  type ModelProfile, type ProviderConfig,
} from '../index'

const legacy: ProviderConfig = {
  id: 'relay', name: 'My provider', provider: 'openai-compatible', enabled: true,
  baseUrl: 'https://example.test/v1', models: ['gpt-5', ' custom ', '', 'gpt-5'],
}

describe('model profiles', () => {
  it('expands legacy IDs without mutating the input or sharing defaults between models', () => {
    const first = normalizeModelProfiles(legacy)
    expect(first.map(p => p.id)).toEqual(['gpt-5', 'custom'])
    expect(first[0]).toEqual(defaultModelProfile(legacy.provider, 'gpt-5'))
    first[0]!.reasoning.tiers.length = 0
    expect(normalizeModelProfiles(legacy)[0]!.reasoning.tiers.length).toBeGreaterThan(0)
    expect(legacy).not.toHaveProperty('modelProfiles')
    expect(legacy.models).toHaveLength(4)
  })

  it('keeps custom overrides, appends new profiles and never persists UI or secret fields', () => {
    const custom: ModelProfile = {
      id: 'custom', displayName: 'Research', contextWindow: 524288, maxOutputTokens: 12000,
      inputTypes: ['text', 'pdf'],
      reasoning: { enabled: false, defaultLevel: 'deep', tiers: [{ level: 'deep', apiValue: '16384' }] },
    }
    const input = {
      ...legacy, modelProfiles: [custom, inferDefaultModelProfile('ollama', 'local')],
      apiKey: 'unsafe', apiKeyPreview: 'preview', hasApiKey: true,
    }
    const result = normalizeProviderConfig(input)
    expect(result.models).toEqual(['gpt-5', 'custom', 'local'])
    expect(result.modelProfiles[1]).toEqual(custom)
    expect(result.modelProfiles[1]).not.toBe(custom)
    expect(normalizeProviderConfig(result)).toEqual(result)
    expect(result).not.toHaveProperty('apiKey')
    expect(result).not.toHaveProperty('hasApiKey')
    expect(result).not.toHaveProperty('apiKeyPreview')
  })

  it('repairs invalid limits and missing tiers without enabling unchecked binary inputs', () => {
    const base = defaultModelProfile('openai', 'gpt-5')
    const [fixed] = normalizeModelProfiles({
      ...legacy, models: [], modelProfiles: [{
        ...base, displayName: ' ', inputTypes: ['text', 'text'], contextWindow: -1, maxOutputTokens: NaN,
        reasoning: { enabled: true, defaultLevel: 'removed', tiers: [
          { level: 'a', apiValue: 'low' }, { level: 'a', apiValue: 'high' }, { level: '', apiValue: 'unused' },
        ] },
      }],
    })
    expect(fixed).toEqual({
      ...base, inputTypes: ['text'], reasoning: { enabled: true, defaultLevel: 'a', tiers: [{ level: 'a', apiValue: 'high' }] },
    })
  })

  it.each([
    ['deepseek', 'deepseek-reasoner', false], ['deepseek', 'deepseek-v4-pro', false],
    ['openai-compatible', 'deepseek/deepseek-r1', false], ['openai', 'gpt-5.4', true],
    ['openai', 'gpt-6', true], ['openai', 'o3', true], ['openai', 'o4-mini', true],
    ['anthropic', 'claude-3-7-sonnet', true], ['anthropic-compatible', 'claude-opus-4', true],
    ['gemini', 'models/gemini-2.5-flash', true], ['gemini', 'gemini-3-pro', true],
    ['ollama', 'qwq:32b', false], ['openai-compatible', 'Qwen/Qwen3-VL', true],
  ] as const)('infers editable capabilities for %s %s', (provider, id, image) => {
    const profile = inferDefaultModelProfile(provider, id)
    expect(profile).toMatchObject({ id, displayName: id, reasoning: { enabled: true } })
    expect(profile.inputTypes.includes('image')).toBe(image)
    expect(profile.contextWindow).toBeGreaterThan(profile.maxOutputTokens)
    expect(profile.reasoning.tiers.map(t => t.level)).toContain(profile.reasoning.defaultLevel)
  })
})

describe('token counts', () => {
  it.each([
    ['512K', 524288, '512K'], [' 1m ', 1048576, '1M'], ['1.5 M', 1572864, '1536K'],
    ['8k', 8192, '8K'], ['65536', 65536, '64K'], ['1000000', 1000000, '1000000'],
  ] as const)('round trips %s without rounding', (input, tokens, label) => {
    expect(parseTokenCount(input)).toBe(tokens)
    expect(formatTokenCount(tokens)).toBe(label)
    expect(parseTokenCount(label)).toBe(tokens)
  })
  it.each(['', '0', '1.2', '-1024', '1KB', '1K tokens', '1e6', '9007199254740992'])('rejects %j', input => {
    expect(() => parseTokenCount(input)).toThrow()
  })
})
