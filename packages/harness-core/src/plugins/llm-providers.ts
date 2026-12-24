import { definePlugin } from '../plugin'
import { LlmProviders } from '../providers/service'

export { LlmProviders, maskApiKey } from '../providers/service'
export { discoverModels } from '../providers/discovery'
export { providerOrigin } from '../providers/transport'
export type { LlmAttachment, LlmConfig, LlmMessage, LlmStreamEvent, LlmToolCall } from '../providers/types'

export const llmProvidersPlugin = definePlugin('plugin-llm-providers', 'providers', [], ctx =>
  new LlmProviders(() => ctx.get('storage')))
