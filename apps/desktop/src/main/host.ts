import type { InstallAction } from '@modus/harness-core'
import type { AppInfo, ModusApi, Theme } from '@modus/shared'

/** All OS interactions require a narrow main-process capability. */
export interface DesktopHost {
  info(): AppInfo
  window: ModusApi['app']['window']
  copyText: ModusApi['app']['copyText']
  openHelp: ModusApi['app']['openHelp']
  theme(theme: Theme): void
  chooseDirectory: ModusApi['workspace']['chooseDirectory']
  chooseFiles(): Promise<string[]>
  chooseExtension(kind: 'skill' | 'cordis'): Promise<string | null>
  authorize(reason: 'execution' | 'extension' | 'workspace', detail: string): Promise<void>
  reveal(path: string, file: boolean): Promise<void>
  terminal(path: string): Promise<void>
  saveReport(format: 'markdown' | 'json'): Promise<string | null>
  install(action: InstallAction): Promise<void | 'manual'>
}
