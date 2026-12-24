// @vitest-environment jsdom
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { inferDefaultModelProfile, t, type ProviderStatus } from '@modus/shared'
import { Providers } from '../renderer/Models'
import { ModusContext, type UI } from '../renderer/ui'
import { mockApi } from './mock'

const saved: ProviderStatus = {
  provider: 'openai-compatible', id: 'local', name: 'Example', baseUrl: 'https://example.test/v1',
  enabled: true, models: ['first', 'gpt-5'], hasApiKey: true, apiKeyPreview: 'sk-w••••••••k4r9',
  capabilities: ['streaming'], openaiApi: 'chat-completions',
}
const vision = {
  ...inferDefaultModelProfile('openai', 'gpt-5.4'), displayName: 'Vision Pro', contextWindow: 524288,
}

async function setup(provider?: ProviderStatus) {
  const api = mockApi()
  vi.mocked(api.providers.list).mockResolvedValue(provider ? [provider] : [])
  vi.mocked(api.providers.save).mockImplementation(async (config, key) => {
    const hasApiKey = key ? key.action === 'set' : !!provider?.hasApiKey
    const result: ProviderStatus = { ...config, capabilities: [], hasApiKey, ...(hasApiKey && { apiKeyPreview: '••••' }) }
    vi.mocked(api.providers.list).mockResolvedValue([result])
    return result
  })
  const settings = await api.settings.get()
  const ui: UI = {
    info: await api.app.info(), settings, t: key => t(settings.locale, key), l: zh => zh,
    toast: vi.fn(), report: vi.fn(), update: vi.fn(), workspace: undefined, workspaces: [],
    openWorkspace: vi.fn(), studio: vi.fn(), compose: vi.fn(), home: vi.fn(), configure: vi.fn(),
  }
  render(<ModusContext.Provider value={ui}><Providers/></ModusContext.Provider>)
  await screen.findByText(provider?.name ?? '使用自己的模型')
  return { api: api.providers, ui }
}

const button = (name: string | RegExp) => screen.getByRole('button', { name })
const click = (name: string | RegExp) => fireEvent.click(button(name))
const field = (label: string | RegExp) => screen.getByLabelText(label)
const enter = (label: string | RegExp, value: string) => fireEvent.change(field(label), { target: { value } })
const card = (name: string) => within(screen.getByRole('article', { name }))
const expand = (name: string) => fireEvent.click(card(name).getByRole('button', { name: /^(展开|收起)模型/ }))

describe('model provider drafts', () => {
  it('can probe a custom draft immediately after the URL and password are filled', async () => {
    const { api } = await setup()
    vi.mocked(api.discover).mockResolvedValue([vision])
    vi.mocked(api.testDraft).mockResolvedValue({ ok: true, latencyMs: 15 })
    click('添加模型服务')
    enter(/模型厂商/, 'openai-compatible')
    enter('服务地址', saved.baseUrl)
    enter('API 密钥', 'draft-secret')
    click('测试连接')
    await screen.findByText(/15 ms/)
    expect(api.testDraft).toHaveBeenCalledWith({
      provider: saved.provider, model: vision.id, baseUrl: saved.baseUrl,
      openaiApi: 'chat-completions', apiKey: { action: 'set', value: 'draft-secret' },
    })
    expect(api.save).not.toHaveBeenCalled()
  })
  it('searches across names and IDs, keeps multiple selections and tests the new service before saving', async () => {
    const { api } = await setup()
    const model = inferDefaultModelProfile('openai-compatible', 'qwen3')
    vi.mocked(api.discover).mockResolvedValue([vision, model])
    vi.mocked(api.testDraft).mockResolvedValue({ ok: true, latencyMs: 21 })
    click('添加模型服务')
    enter(/模型厂商/, 'openai-compatible')
    expect(button('获取可用模型')).toBeDisabled()
    enter('服务名称', 'Proxy')
    enter('服务地址', saved.baseUrl)
    enter('API 密钥', 'draft-secret')
    enter('API', 'responses')
    click('获取可用模型')
    const picker = within(await screen.findByRole('dialog', { name: '获取可用模型' }))
    const address = { provider: saved.provider, baseUrl: saved.baseUrl, apiKey: { action: 'set', value: 'draft-secret' } }
    expect(api.discover).toHaveBeenCalledWith(address)
    expect(picker.getByText(/512K/)).toHaveTextContent(/图片.*PDF.*推理/)
    expect(button('添加所选模型')).toBeDisabled()
    enter('搜索模型名称或 ID', 'VISION')
    expect(picker.queryByText('qwen3')).toBeNull()
    fireEvent.click(picker.getByLabelText('gpt-5.4'))
    enter('搜索模型名称或 ID', 'qwen')
    fireEvent.click(picker.getByLabelText('qwen3'))
    enter('搜索模型名称或 ID', 'nothing')
    expect(picker.getByText('没有符合条件的结果')).toBeInTheDocument()
    click('添加所选模型')
    expect(screen.getAllByRole('article')).toHaveLength(2)
    expect(field('测试模型')).toHaveValue('gpt-5.4')
    enter('测试模型', 'qwen3')
    click('测试连接')
    await screen.findByText(/21 ms/)
    expect(api.testDraft).toHaveBeenCalledWith({ ...address, model: 'qwen3', openaiApi: 'responses' })
    expect(api.test).not.toHaveBeenCalled()
    expect(api.save).not.toHaveBeenCalled()
    click('保存')
    await screen.findByText('Proxy')
    const [config, key] = vi.mocked(api.save).mock.calls[0]!
    expect(config).toMatchObject({ models: ['gpt-5.4', 'qwen3'], modelProfiles: [vision, model], openaiApi: 'responses' })
    expect(JSON.stringify(config)).not.toContain('draft-secret')
    expect(key).toEqual(address.apiKey)
  })

  it('uses a saved credential by reference, excludes duplicates and cancels all pending changes', async () => {
    const { api } = await setup(saved)
    vi.mocked(api.discover).mockResolvedValue([inferDefaultModelProfile(saved.provider, 'first'), vision])
    click('获取可用模型')
    const picker = within(await screen.findByRole('dialog'))
    expect(api.discover).toHaveBeenCalledWith({ provider: saved.provider, providerId: saved.id, baseUrl: saved.baseUrl })
    expect(picker.getByLabelText('first')).toBeDisabled()
    expect(picker.getByLabelText('first')).toBeChecked()
    fireEvent.click(picker.getByLabelText('gpt-5.4'))
    click('添加所选模型')
    expand('Vision Pro')
    expect(field('上下文窗口')).toHaveValue('512K')
    click('取消')
    expect(screen.getAllByRole('article')).toHaveLength(2)
    expect(api.save).not.toHaveBeenCalled()
    click('编辑 Example')
    expect(field('API 密钥')).toHaveValue('')
    enter('服务地址', 'https://changed.test/')
    enter('API 密钥', 'new-key')
    const address = { provider: saved.provider, providerId: saved.id, baseUrl: 'https://changed.test/', apiKey: { action: 'set', value: 'new-key' } }
    vi.mocked(api.discover).mockResolvedValue([])
    click('获取可用模型')
    await screen.findByText(/未发现模型/)
    expect(api.discover).toHaveBeenLastCalledWith(address)
    fireEvent.keyDown(screen.getByRole('dialog', { name: '获取可用模型' }), { key: 'Escape' })
    expect(screen.getByRole('dialog', { name: '编辑模型服务' })).toBeInTheDocument()
    vi.mocked(api.testDraft).mockResolvedValue({ ok: false, latencyMs: 83, message: 'connection failed' })
    click('测试连接')
    await screen.findByText(/connection failed/)
    expect(api.testDraft).toHaveBeenCalledWith({ ...address, model: 'first', openaiApi: saved.openaiApi })
    enter('服务地址', saved.baseUrl)
    expect(screen.queryByText(/connection failed/)).toBeNull()
    click('取消')
    expect(screen.getByText(saved.apiKeyPreview!)).toBeInTheDocument()
    expect(api.save).not.toHaveBeenCalled()
  })

  it('keeps password changes transient and never forwards masked status fields in the config', async () => {
    const { api } = await setup(saved)
    click('编辑 API 密钥')
    expect(field('API 密钥')).toHaveAttribute('type', 'password')
    expect(field('API 密钥')).toHaveValue('')
    enter('API 密钥', 'only-for-this-test')
    click('取消')
    click('清除密钥')
    expect(field('清除密钥')).toBeChecked()
    expect(field('API 密钥')).toBeDisabled()
    expect(api.save).not.toHaveBeenCalled()
    click('保存')
    await screen.findByText('未设置密钥')
    expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ id: saved.id }), { action: 'clear' })
    const [config] = vi.mocked(api.save).mock.calls[0]!
    expect(config).not.toHaveProperty('hasApiKey')
    expect(config).not.toHaveProperty('apiKeyPreview')
    expect(config).not.toHaveProperty('capabilities')
    expect(JSON.stringify(config)).not.toContain('only-for-this-test')
  })

  it('supports manual testing and saving after discovery fails without leaking values across provider changes', async () => {
    const { api, ui } = await setup()
    vi.mocked(api.discover).mockRejectedValue(new Error('offline'))
    vi.mocked(api.testDraft).mockResolvedValue({ ok: true, latencyMs: 6 })
    click('添加模型服务')
    enter('API 密钥', 'previous')
    enter(/模型厂商/, 'ollama')
    expect(field('API 密钥')).toHaveValue('')
    expect(button('测试连接')).toBeEnabled()
    click('获取可用模型')
    await waitFor(() => expect(ui.report).toHaveBeenCalled())
    enter('手动添加模型', 'local:latest')
    click('测试连接')
    await screen.findByText(/6 ms/)
    expect(api.testDraft).toHaveBeenCalledWith({ provider: 'ollama', model: 'local:latest', baseUrl: 'http://127.0.0.1:11434' })
    click('保存')
    await waitFor(() => expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ models: ['local:latest'] }), undefined))
  })
})

describe('model profiles', () => {
  it('upgrades legacy IDs, validates token counts and edits tiers, modality and display name together', async () => {
    const { api } = await setup(saved)
    const first = card('first')
    const id = first.getByLabelText('模型 ID')
    const display = first.getByLabelText('显示名称')
    expand('first')
    expect(field('文本')).toBeChecked()
    expect(field('文本')).toBeDisabled()
    expect(field('图片')).not.toBeChecked()
    expect(field('上下文窗口')).toHaveValue('128K')
    fireEvent.change(id, { target: { value: ' gpt-5 ' } })
    expect(button('保存')).toBeDisabled()
    expect(first.getByRole('alert')).toHaveTextContent('模型 ID')
    fireEvent.change(id, { target: { value: 'new-model' } })
    expect(display).toHaveValue('new-model')
    fireEvent.change(display, { target: { value: 'Custom model' } })
    enter('上下文窗口', '2KB')
    expect(button('保存')).toBeDisabled()
    expect(field('上下文窗口')).toHaveAttribute('aria-invalid', 'true')
    enter('上下文窗口', '1m')
    enter('最大输出 token 数', '0')
    expect(button('保存')).toBeDisabled()
    enter('最大输出 token 数', '64K')
    fireEvent.click(field('图片'))
    fireEvent.click(field('PDF 文档'))
    fireEvent.click(screen.getByRole('switch'))
    expect(field('默认思考档位')).toHaveValue('medium')
    click('添加档位')
    expect(button('保存')).toBeDisabled()
    enter('档位 4', ' high ')
    enter('API 参数值 4', '4096')
    expect(button('保存')).toBeDisabled()
    enter('档位 4', 'custom')
    enter('默认思考档位', 'custom')
    enter('档位 4', '')
    enter('档位 4', 'renamed')
    expect(field('默认思考档位')).toHaveValue('renamed')
    click('移除档位 2')
    fireEvent.click(screen.getByRole('switch'))
    expect(screen.queryByLabelText('默认思考档位')).toBeNull()
    fireEvent.click(screen.getByRole('switch'))
    expect(field('API 参数值 3')).toHaveValue('4096')
    expand('Custom model')
    expect(screen.queryByLabelText('上下文窗口')).toBeNull()
    click('保存')
    await waitFor(() => expect(api.save).toHaveBeenCalled())
    const [config, key] = vi.mocked(api.save).mock.calls[0]!
    expect(key).toBeUndefined()
    expect(config.models).toEqual(['new-model', 'gpt-5'])
    expect(config.modelProfiles).toEqual([{
      id: 'new-model', displayName: 'Custom model', contextWindow: 1048576, maxOutputTokens: 65536, inputTypes: ['text', 'image', 'pdf'],
      reasoning: { enabled: true, defaultLevel: 'renamed', tiers: [
        { level: 'low', apiValue: 'low' }, { level: 'high', apiValue: 'high' }, { level: 'renamed', apiValue: '4096' },
      ] },
    }, inferDefaultModelProfile(saved.provider, 'gpt-5')])
  })

  it('removes models, skips duplicates, restores inferred profiles and keeps a valid default after tier deletion', async () => {
    const { api } = await setup(saved)
    click('移除模型 first')
    enter('手动添加模型', 'gpt-5, qwen3，qwen3')
    click('手动添加模型')
    expect(screen.getAllByRole('article')).toHaveLength(2)
    expand('gpt-5')
    click('移除档位 2')
    expect(field('默认思考档位')).toHaveValue('low')
    enter('上下文窗口', '12345')
    fireEvent.click(field('图片'))
    click('恢复默认')
    expect(field('上下文窗口')).toHaveValue('400K')
    expect(field('默认思考档位')).toHaveValue('medium')
    expect(field('图片')).toBeChecked()
    enter('最大输出 token 数', '16384')
    click('保存')
    await waitFor(() => expect(api.save).toHaveBeenCalled())
    const [config] = vi.mocked(api.save).mock.calls[0]!
    expect(config.models).toEqual(['gpt-5', 'qwen3'])
    expect(config.modelProfiles?.[0]?.maxOutputTokens).toBe(16384)
  })
})
