import { contextBridge, ipcRenderer } from 'electron'
import type { ModusEvents } from '@modus/shared'
import { createRendererApi } from './api'

if (process.isMainFrame) {
  contextBridge.exposeInMainWorld('modus', createRendererApi(
    (channel, args) => ipcRenderer.invoke('modus:' + channel, ...args),
    (event, listener) => {
      const receive = (_event: Electron.IpcRendererEvent, payload: ModusEvents[typeof event]) => listener(payload)
      const channel = 'modus:event:' + event
      ipcRenderer.on(channel, receive)
      return () => { ipcRenderer.removeListener(channel, receive) }
    },
  ))
}
