import { definePlugin } from '../plugin'
import { LlmProviders } from '../providers/service'

export { LlmProviders }
export type { LlmAttachment, LlmConfig, LlmMessage, LlmStreamEvent, LlmToolCall } from '../providers/types'

export const llmProvidersPlugin = definePlugin('plugin-llm-providers', 'providers', [], () => new LlmProviders())
