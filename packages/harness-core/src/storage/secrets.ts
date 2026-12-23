import { createCipheriv, createDecipheriv, randomBytes } from 'node:crypto'
import { writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { ensurePrivatePath, readOptional, writePrivate } from './private-files'

/** Main-process only. Implementations never expose the full set of keys to IPC. */
export interface SecretStore {
  get(id: string): string | undefined
  getAsync?(id: string): Promise<string | undefined>
  set(id: string, value: string): void
  delete(id: string): void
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
  decryptString(data: Buffer): string
  decryptStringAsync?(data: Buffer): Promise<{ result: string }>
}

export class ElectronSecretStore extends EncryptedFile {
  constructor(dataDir: string, private readonly backend: SafeStorage) {
    super(join(dataDir, 'modus.secrets'))
  }

  private secureBackend(): SafeStorage {
    if (!this.backend.isEncryptionAvailable() || this.backend.getSelectedStorageBackend?.() === 'basic_text') {
      throw new Error('OS credential encryption is unavailable')
    }
    return this.backend
  }

  /** Existing profiles can read credentials at boot without invoking Electron's legacy decryptor. */
  async getAsync(id: string): Promise<string | undefined> {
    const data = readOptional(this.path)
    if (!data) return undefined
    const backend = this.secureBackend()
    const text = backend.decryptStringAsync
      ? (await backend.decryptStringAsync(data)).result
      : backend.decryptString(data)
    return new Map<string, string>(JSON.parse(text)).get(id)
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
