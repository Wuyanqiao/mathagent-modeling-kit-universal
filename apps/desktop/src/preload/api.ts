import type { IpcChannel, IpcEventChannel, IpcHandlers, ModusApi } from '@modus/shared'

export const events = {
  'app.changed': true, 'app.navigate': true, 'settings.changed': true, 'workspace.changed': true,
  'workspace.files': true, 'workspace.progress': true, 'agent.session': true, 'agent.stream': true,
  'runtime.progress': true, 'mcp.status': true, 'mcp.event': true, 'extensions.changed': true,
  'runs.changed': true, 'updater.changed': true,
} satisfies Record<IpcEventChannel, true>

export function createRendererApi(
  invoke: (channel: IpcChannel, args: unknown[]) => Promise<unknown>,
  subscribe: ModusApi['on'],
): ModusApi {
  const call = <K extends IpcChannel>(channel: K) =>
    ((...args: unknown[]) => invoke(channel, args)) as IpcHandlers[K]
  return {
    app: {
      info: call('app.info'), window: call('app.window'), copyText: call('app.copyText'), openHelp: call('app.openHelp'),
    },
    workspace: {
      defaultDir: call('workspace.defaultDir'),
      list: call('workspace.list'), chooseDirectory: call('workspace.chooseDirectory'), open: call('workspace.open'),
      initialize: call('workspace.initialize'), pin: call('workspace.pin'), removeRecent: call('workspace.removeRecent'),
      reveal: call('workspace.reveal'), openTerminal: call('workspace.openTerminal'), progress: call('workspace.progress'),
      entries: call('workspace.entries'), preview: call('workspace.preview'), writeText: call('workspace.writeText'),
    },
    attachments: {
      choose: call('attachments.choose'), add: call('attachments.add'), import: call('attachments.import'),
      remove: call('attachments.remove'),
    },
    kit: { presets: call('kit.presets'), checklist: call('kit.checklist'), tools: call('kit.tools'), call: call('kit.call') },
    agent: {
      list: call('agent.list'), create: call('agent.create'), messages: call('agent.messages'), send: call('agent.send'),
      respond: call('agent.respond'), abort: call('agent.abort'),
    },
    providers: {
      discover: call('providers.discover'), testDraft: call('providers.testDraft'),
      list: call('providers.list'), save: call('providers.save'), remove: call('providers.remove'), test: call('providers.test'),
    },
    credentials: {
      list: call('credentials.list'), save: call('credentials.save'), sync: call('credentials.sync'),
    },
    settings: { get: call('settings.get'), update: call('settings.update') },
    runtime: {
      doctor: call('runtime.doctor'), configure: call('runtime.configure'), setup: call('runtime.setup'), abort: call('runtime.abort'),
    },
    mcp: {
      status: call('mcp.status'), configure: call('mcp.configure'), connectors: call('mcp.connectors'),
      connect: call('mcp.connect'), snippet: call('mcp.snippet'),
    },
    extensions: {
      list: call('extensions.list'), install: call('extensions.install'), importLocal: call('extensions.importLocal'),
      enable: call('extensions.enable'), uninstall: call('extensions.uninstall'), templates: call('extensions.templates'),
      template: call('extensions.template'),
    },
    runs: {
      list: call('runs.list'), get: call('runs.get'), abort: call('runs.abort'), export: call('runs.export'),
    },
    updater: {
      state: call('updater.state'), check: call('updater.check'), download: call('updater.download'),
      cancel: call('updater.cancel'), install: call('updater.install'),
    },
    on(event, listener) {
      if (!Object.hasOwn(events, event) || typeof listener !== 'function') throw new Error('Invalid event subscription')
      return subscribe(event, listener)
    },
  }
}
