import { createCipheriv, createDecipheriv, randomBytes } from 'node:crypto'
import { writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { ensurePrivatePath, readOptional, writePrivate } from './private-files'

/** Main-process only. Implementations never expose the full set of keys to IPC. */
export interface SecretStore {
  get(id: string): string | undefined
  getAsync?(id: string): Promise<string | undefined>
  set(id: string, value: string): void
  setAsync?(id: string, value: string): Promise<void>
  delete(id: string): void
  deleteAsync?(id: string): Promise<void>
}

export class MemorySecretStore extends Map<string, string> implements SecretStore {}

abstract class EncryptedFile implements SecretStore {
  constructor(protected readonly path: string) {}

  protected abstract encrypt(text: string): Buffer
  protected abstract decrypt(data: Buffer): string

  private read(): Map<string, string> {
    const data = readOptional(this.path)
    return new Map(data ? JSON.parse(this.decrypt(data)) : [])
  }

  get(id: string): string | undefined {
    return this.read().get(id)
  }

  set(id: string, value: string): void {
    const entries = this.read()
    entries.set(id, value)
    writePrivate(this.path, this.encrypt(JSON.stringify([...entries])))
  }

  delete(id: string): void {
    const entries = this.read()
    if (entries.delete(id)) writePrivate(this.path, this.encrypt(JSON.stringify([...entries])))
  }
}

/** Structural type so plain Node and tests don't have to import Electron. */
export interface SafeStorage {
  isEncryptionAvailable(): boolean
  getSelectedStorageBackend?(): string
  encryptString(text: string): Buffer
  encryptStringAsync?(text: string): Promise<{ result: Buffer } | Buffer>
  decryptString(data: Buffer): string
  decryptStringAsync?(data: Buffer): Promise<{ result: string }>
}

export class ElectronSecretStore extends EncryptedFile {
  // Multiple harnesses in the main process can open the same profile.
  private static readonly pending = new Map<string, Promise<void>>()

  constructor(dataDir: string, private readonly backend: SafeStorage) {
    super(resolve(dataDir, 'modus.secrets'))
  }

  private secureBackend(): SafeStorage {
    if (!this.backend.isEncryptionAvailable() || this.backend.getSelectedStorageBackend?.() === 'basic_text') {
      throw new Error('OS credential encryption is unavailable')
    }
    return this.backend
  }

  private async readAsync(): Promise<Map<string, string>> {
    const data = readOptional(this.path)
    if (!data) return new Map()
    const backend = this.secureBackend()
    const text = backend.decryptStringAsync
      ? (await backend.decryptStringAsync(data)).result
      : backend.decryptString(data)
    return new Map(JSON.parse(text))
  }

  async getAsync(id: string): Promise<string | undefined> {
    await ElectronSecretStore.pending.get(this.path)
    return (await this.readAsync()).get(id)
  }

  private updateAsync(id: string, value?: string): Promise<void> {
    // Every mutation replaces the entire file. Serialize the read as well as the write.
    const { pending } = ElectronSecretStore
    const previous = pending.get(this.path) ?? Promise.resolve()
    const update = previous.then(async () => {
      const entries = await this.readAsync()
      if (value !== undefined) entries.set(id, value)
      else if (!entries.delete(id)) return

      const backend = this.secureBackend()
      const text = JSON.stringify([...entries])
      const encrypted = backend.encryptStringAsync
        ? await backend.encryptStringAsync(text)
        : backend.encryptString(text)
      writePrivate(this.path, Buffer.isBuffer(encrypted) ? encrypted : encrypted.result)
    })
    // Propagate failures to this caller without poisoning subsequent writes.
    const finish = () => {
      if (pending.get(this.path) === tail) pending.delete(this.path)
    }
    const tail = update.then(finish, finish)
    pending.set(this.path, tail)
    return update
  }

  setAsync(id: string, value: string): Promise<void> {
    return this.updateAsync(id, value)
  }

  deleteAsync(id: string): Promise<void> {
    return this.updateAsync(id)
  }

  protected encrypt(text: string): Buffer {
    return this.secureBackend().encryptString(text)
  }

  protected decrypt(data: Buffer): string {
    return this.secureBackend().decryptString(data)
  }
}

/** For headless Node. The owner-only key file relies on local filesystem permissions. */
export class LocalSecretStore extends EncryptedFile {
  private readonly keyPath: string

  constructor(dataDir: string) {
    super(join(dataDir, 'modus.secrets.local'))
    this.keyPath = join(dataDir, 'modus.key')
  }

  private key(create: boolean): Buffer {
    ensurePrivatePath(this.keyPath)
    const key = readOptional(this.keyPath)
    if (key) return key
    if (!create) throw new Error('Missing local credential encryption key')
    const fresh = randomBytes(32)
    writeFileSync(this.keyPath, fresh, { flag: 'wx', mode: 0o600, flush: true })
    return fresh
  }

  protected encrypt(text: string): Buffer {
    const nonce = randomBytes(12)
    const cipher = createCipheriv('aes-256-gcm', this.key(true), nonce)
    const ciphertext = Buffer.concat([cipher.update(text, 'utf8'), cipher.final()])
    return Buffer.concat([nonce, cipher.getAuthTag(), ciphertext])
  }

  protected decrypt(data: Buffer): string {
    const decipher = createDecipheriv('aes-256-gcm', this.key(false), data.subarray(0, 12))
    decipher.setAuthTag(data.subarray(12, 28))
    return Buffer.concat([decipher.update(data.subarray(28)), decipher.final()]).toString('utf8')
  }
}
