export type ReleaseAsset = {
  name: string
  size: number
  url: string
  sha256: string
} & (
  | { platform: 'win32'; arch: 'x64'; kind: 'nsis' }
  | { platform: 'win32'; arch: 'x64'; kind: 'portable' }
  | { platform: 'darwin'; arch: 'arm64' | 'x64'; kind: 'dmg' }
  | { platform: 'universal'; arch: 'any'; kind: 'companion' }
)

/** latest.json uses the compact GitHub version and the package SemVer. Sizes are bytes. */
export interface ReleaseManifest {
  version: string
  semver: string
  publishedAt: string
  releaseNotes: string
  assets: ReleaseAsset[]
}

export type InstallerAsset = Extract<ReleaseAsset, { kind: 'nsis' | 'dmg' }>

type UpdateTarget = { manifest: ReleaseManifest; asset: InstallerAsset }
export type UpdaterState =
  | { status: 'idle' | 'checking' }
  | { status: 'up-to-date'; checkedAt: string }
  | ({ status: 'available' } & UpdateTarget)
  | ({ status: 'downloading'; downloadedBytes: number; totalBytes: number } & UpdateTarget)
  | ({ status: 'verifying' } & UpdateTarget)
  | ({ status: 'ready' | 'installing'; path: string; verified: true } & UpdateTarget)
  | { status: 'error'; phase: 'check' | 'download' | 'verify' | 'install'; message: string }
