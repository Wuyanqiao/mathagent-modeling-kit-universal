import { spawn } from 'node:child_process'
import { join } from 'node:path'
import { app, clipboard, dialog, nativeTheme, shell, type BrowserWindow } from 'electron'
import { GITHUB_REPO_URL, MODUS_SEMVER, MODUS_VERSION, type AppInfo } from '@modus/shared'
import type { DesktopHost } from './host'
import { launchMacUpdate } from './mac-updater'

function launch(file: string, args: string[], cwd?: string, windowsVerbatimArguments = false) {
  return new Promise<void>((resolve, reject) => {
    const child = spawn(file, args, { cwd, detached: true, stdio: 'ignore', shell: false, windowsVerbatimArguments })
    child.once('error', reject)
    child.once('spawn', () => {
      child.unref()
      resolve()
    })
  })
}

async function open(path: string) {
  const error = await shell.openPath(path)
  if (error) throw new Error(error)
}

export function nativeHost(
  getWindow: () => BrowserWindow, keyring: NonNullable<AppInfo['keyring']>, useChinese: () => boolean,
): DesktopHost {
  const l = (zh: string, en: string) => useChinese() ? zh : en
  return {
    info() {
      const { platform, arch } = process
      if (platform !== 'darwin' && platform !== 'win32' && platform !== 'linux') throw new Error('Unsupported OS')
      if (arch !== 'arm64' && arch !== 'x64') throw new Error('Unsupported architecture')
      return {
        version: MODUS_VERSION, semver: MODUS_SEMVER, platform, arch, keyring,
        prefersDark: nativeTheme.shouldUseDarkColors, isMaximized: getWindow().isMaximized(),
      }
    },
    async window(action) {
      const win = getWindow()
      if (action === 'minimize') win.minimize()
      else if (action === 'toggle-maximize') win.isMaximized() ? win.unmaximize() : win.maximize()
      else if (action === 'close') win.close()
      else throw new Error('Invalid window action')
    },
    async copyText(text) { clipboard.writeText(text) },
    openHelp: () => shell.openExternal(GITHUB_REPO_URL + '#readme'),
    theme(theme) { nativeTheme.themeSource = theme },
    async chooseDirectory() {
      const { filePaths } = await dialog.showOpenDialog(getWindow(), {
        title: l('选择建模工作区', 'Select a modeling workspace'), properties: ['openDirectory', 'createDirectory'],
      })
      return filePaths[0] ?? null
    },
    async chooseFiles() {
      const { filePaths } = await dialog.showOpenDialog(getWindow(), {
        title: l('添加附件', 'Add attachments'), properties: ['openFile', 'multiSelections'],
        filters: [
          { name: l('赛题、数据与图片', 'Documents, data and images'), extensions: [
            'pdf', 'txt', 'md', 'docx', 'xlsx', 'xls', 'xlsm', 'csv', 'json', 'tsv', 'png', 'jpg', 'jpeg', 'gif', 'webp',
          ] },
          { name: l('全部文件', 'All files'), extensions: ['*'] },
        ],
      })
      return filePaths
    },
    async chooseExtension(kind) {
      const { filePaths } = await dialog.showOpenDialog(getWindow(), {
        properties: ['openFile'],
        filters: kind === 'skill' ? [{ name: 'SKILL.md', extensions: ['md'] }] : [{ name: 'Cordis', extensions: ['json'] }],
      })
      return filePaths[0] ?? null
    },
    async authorize(reason, detail) {
      const prompts = {
        workspace: l('允许 Modus 打开此工作区？', 'Allow Modus to open this workspace?'),
        execution: l('允许执行这项操作？', 'Allow this operation?'),
        extension: l('此扩展可使用本机权限运行代码。仅在信任来源时继续。', 'This extension runs local code with your permissions. Only continue if you trust it.'),
      }
      const { response } = await dialog.showMessageBox(getWindow(), {
        type: 'warning', message: prompts[reason], detail, defaultId: 0, cancelId: 0,
        buttons: [l('取消', 'Cancel'), l('允许', 'Allow')],
      })
      if (response !== 1) throw new Error(l('操作已取消', 'Operation cancelled'))
    },
    async reveal(path, file) {
      if (file) shell.showItemInFolder(path)
      else await open(path)
    },
    terminal(path) {
      if (process.platform === 'darwin') return launch('/usr/bin/open', ['-a', 'Terminal', path])
      if (process.platform === 'win32') {
        const exe = join(process.env.SystemRoot ?? 'C:\\Windows', 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
        return launch(exe, ['-NoProfile', '-NoExit'], path)
      }
      return launch('x-terminal-emulator', [], path)
    },
    async saveReport(format) {
      const ext = format === 'json' ? 'json' : 'md'
      const { filePath } = await dialog.showSaveDialog(getWindow(), {
        defaultPath: 'Modus-' + new Date().toISOString().slice(0, 10) + '.' + ext,
        filters: [{ name: ext === 'md' ? 'Markdown' : 'JSON', extensions: [ext] }],
      })
      return filePath || null
    },
    async install(action) {
      if (action.kind === 'launch-installer') {
        // NSIS requires the final /D= path to be unquoted, even when it contains spaces.
        const directory = action.args.find(arg => arg.startsWith('/D='))
        if (!directory && app.isPackaged && process.platform === 'win32') {
          const { response } = await dialog.showMessageBox(getWindow(), {
            type: 'info', message: l('当前为便携版，未检测到安装目录。', 'This portable copy has no installer directory.'),
            detail: l('可启动已校验的安装程序。若要继续使用便携版，请下载并校验新版便携 ZIP，彻底退出后解压到原目录。',
              'Run the verified installer, or download and verify the new portable ZIP. Quit MODUS completely before extracting it into the current folder.'),
            buttons: [l('启动安装程序', 'Run installer'), l('打开所在目录', 'Show current folder'), l('取消', 'Cancel')],
            defaultId: 0, cancelId: 2,
          })
          if (response === 1) shell.showItemInFolder(app.getPath('exe'))
          if (response !== 0) return 'manual'
        }
        const args = directory ? [...action.args.filter(arg => !arg.startsWith('/D=')), directory] : action.args
        await launch(action.path, args, undefined, !!directory)
        app.quit()
      } else if (action.kind === 'replace-mac-app' && await launchMacUpdate(action, launch)) {
        app.quit()
      } else {
        await open(action.path)
        await dialog.showMessageBox(getWindow(), {
          type: 'info', message: l('请将 Modus 拖至应用程序文件夹。', 'Drag Modus to Applications.'),
          detail: l('如系统阻止打开已验证的副本，请在系统设置的「隐私与安全性」中确认。', 'If macOS blocks this verified copy, review it in System Settings → Privacy & Security.'),
        })
        return 'manual'
      }
    },
  }
}
