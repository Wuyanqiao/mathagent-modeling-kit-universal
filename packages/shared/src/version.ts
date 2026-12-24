export const MODUS_NAME = 'MODUS'
export const MODUS_TAGLINE = 'Math Modeling Harness'
export const MODUS_VERSION = 'v0.0.1rc2'
export const MODUS_SEMVER = '0.0.1-rc.2'
export const GITHUB_REPO = 'Wuyanqiao/mathagent-modeling-kit-universal'
export const GITHUB_REPO_URL = `https://github.com/${GITHUB_REPO}`

const versionPattern = /^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:(alpha|beta|rc)(0|[1-9]\d*)|-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$/

function parseVersion(value: string) {
  const match = versionPattern.exec(value.trim())
  if (!match) throw new TypeError('Invalid Modus version')
  const [, major, minor, patch, label, sequence, suffix] = match
  const prerelease = label ? [label, sequence!] : suffix?.split('.') ?? []
  if (prerelease.some((part) => /^0\d+$/.test(part))) {
    throw new TypeError('Invalid numeric prerelease identifier')
  }
  return { core: [major!, minor!, patch!], prerelease }
}

// Decimal identifiers can exceed the range of exact JavaScript integers.
function compareIdentifier(left: string, right: string) {
  if (left === right) return 0
  const a = /^\d+$/.test(left)
  const b = /^\d+$/.test(right)
  if (a !== b) return a ? -1 : 1
  if (a && left.length !== right.length) return left.length < right.length ? -1 : 1
  return left < right ? -1 : 1
}

function compareParts(a: string[], b: string[]) {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const result = compareIdentifier(a[i]!, b[i]!)
    if (result !== 0) return result
  }
  return a.length === b.length ? 0 : a.length < b.length ? -1 : 1
}

/** SemVer precedence, with compact Modus tags (e.g. v1.2.3rc4) and no build metadata ordering. */
export function compareModusVersions(left: string, right: string): -1 | 0 | 1 {
  const a = parseVersion(left)
  const b = parseVersion(right)
  const core = compareParts(a.core, b.core)
  if (core !== 0) return core
  if (!a.prerelease.length) return b.prerelease.length ? 1 : 0
  if (!b.prerelease.length) return -1
  return compareParts(a.prerelease, b.prerelease)
}
