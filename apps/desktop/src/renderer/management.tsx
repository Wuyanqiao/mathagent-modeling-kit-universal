import { useCallback, useEffect, useRef, useState } from 'react'
import { KeyRound, LockKeyhole, ShieldAlert } from 'lucide-react'
import type { SecretChange } from '@modus/shared'
import { useModus } from './ui'
import './management.css'

/** Keep rejected IPC promises out of event handlers, and visibly lock in-flight actions. */
export function useAction() {
  const { report } = useModus()
  const [busy, setBusy] = useState(false)
  const active = useRef(false)
  async function run(action: () => Promise<unknown>) {
    if (active.current) return
    active.current = true
    setBusy(true)
    try { await action() } catch (error) { report(error) }
    finally {
      active.current = false
      setBusy(false)
    }
  }
  return { busy, run }
}

/** An event or later refresh always takes precedence over an earlier IPC response. */
export function useSnapshot<T>(load: () => Promise<T>) {
  const { report } = useModus()
  const [value, setValue] = useState<T>()
  const [loading, setLoading] = useState(true)
  const revision = useRef(0)
  const accept = useCallback((next: T) => {
    revision.current++
    setValue(next)
    setLoading(false)
  }, [])
  const refresh = useCallback(async () => {
    const id = ++revision.current
    setLoading(true)
    try {
      const result = await load()
      if (id === revision.current) accept(result)
    } catch (error) {
      if (id === revision.current) {
        setLoading(false)
        report(error)
      }
    }
  }, [accept, load, report])
  useEffect(() => {
    void refresh()
    return () => { revision.current++ }
  }, [refresh])
  return { value, refresh, accept, loading }
}

export function KeyringNotice() {
  const { info, t, l } = useModus()
  return info.keyring === 'system'
    ? <small className="row muted"><LockKeyhole size={15}/>{t('settings.secureStorage')}</small>
    : <small className="row mg-warning"><ShieldAlert size={15}/>{l('系统钥匙串不可用，使用本机密钥文件加密。', 'System keychain unavailable. Encryption uses a local key file.')}</small>
}

export function KeyBadge({ saved }: { saved: boolean }) {
  const { l } = useModus()
  return <small className={saved ? 'row success' : 'row muted'}>
    <KeyRound size={14}/>{saved ? l('已保存密钥', 'Key saved') : l('未设置密钥', 'No key')}
  </small>
}

export function SecretField({ saved, change, onChange, bearer = false }: {
  saved: boolean
  change: SecretChange | undefined
  onChange: (change?: SecretChange) => void
  bearer?: boolean
}) {
  const { t, l } = useModus()
  return <div className="mg-secret">
    <label>{bearer ? t('plugins.bearerToken') : t('settings.apiKey')}
      <input type="password" autoComplete="new-password" disabled={change?.action === 'clear'}
        placeholder={saved ? l('留空保留现有密钥', 'Leave blank to keep the current key') : t('common.optional')}
        value={change?.action === 'set' ? change.value : ''}
        onChange={e => onChange(e.target.value ? { action: 'set', value: e.target.value } : undefined)}/>
    </label>
    {saved && <label className="row"><input type="checkbox" checked={change?.action === 'clear'}
      onChange={e => onChange(e.target.checked ? { action: 'clear' } : undefined)}/>
      {bearer ? l('清除令牌', 'Clear token') : t('settings.clearKey')}</label>}
  </div>
}
