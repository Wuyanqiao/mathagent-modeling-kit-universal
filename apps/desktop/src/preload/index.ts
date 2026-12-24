import { contextBridge, ipcRenderer } from 'electron'
import type { ModusEvents } from '@modus/shared'
import { createRendererApi } from './api'

if (process.isMainFrame) {
  // A tray-created window can finish loading before React subscribes.
  const navigation = 'modus:event:app.navigate'
  let pending: ModusEvents['app.navigate'] | undefined
  function buffer(_event: Electron.IpcRendererEvent, target: ModusEvents['app.navigate']) { pending = target }
  ipcRenderer.on(navigation, buffer)
  contextBridge.exposeInMainWorld('modus', createRendererApi(
    (channel, args) => ipcRenderer.invoke('modus:' + channel, ...args),
    (event, listener) => {
      const receive = (_event: Electron.IpcRendererEvent, payload: ModusEvents[typeof event]) => listener(payload)
      const channel = 'modus:event:' + event
      ipcRenderer.on(channel, receive)
      if (channel === navigation) {
        ipcRenderer.removeListener(navigation, buffer)
        if (pending) {
          listener(pending as ModusEvents[typeof event])
          pending = undefined
        }
      }
      return () => { ipcRenderer.removeListener(channel, receive) }
    },
  ))
}
