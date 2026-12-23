import { describe, expect, it } from 'vitest'
import {
  compareModusVersions, GITHUB_REPO, GITHUB_REPO_URL,
  MODUS_NAME, MODUS_SEMVER, MODUS_TAGLINE, MODUS_VERSION,
} from '../index'

describe('Modus release identity', () => {
  it('resolves the compact release tag and package version to the same build', () => {
    expect(MODUS_NAME).toBe('MODUS')
    expect(MODUS_TAGLINE).toBe('Math Modeling Harness')
    expect(MODUS_VERSION).toBe('v0.0.1rc1')
    expect(MODUS_SEMVER).toBe('0.0.1-rc.1')
    expect(GITHUB_REPO).toBe('Wuyanqiao/mathagent-modeling-kit-universal')
    expect(GITHUB_REPO_URL).toBe(`https://github.com/${GITHUB_REPO}`)
    expect(compareModusVersions(MODUS_VERSION, MODUS_SEMVER)).toBe(0)
  })
})

describe('compareModusVersions', () => {
  it.each([
    ['0.0.1rc1', 'v0.0.1-rc.1'],
    [' v1.2.3beta12 ', '1.2.3-beta.12+dev'],
    ['1.0.0alpha0', '1.0.0-alpha.0'],
    ['1.0.0-rc.1+win-x64', '1.0.0-rc.1+mac.arm64'],
    ['v1.0.0+build.01', '1.0.0'],
  ])('treats %s and %s as equal', (a, b) => {
    expect(compareModusVersions(a, b)).toBe(0)
    expect(compareModusVersions(b, a)).toBe(0)
  })

  it('compares all pairs of prereleases, stable versions and subsequent releases', () => {
    const versions = [
      '1.0.0-alpha', '1.0.0-alpha.1', '1.0.0-alpha.beta', '1.0.0-beta',
      '1.0.0-beta.2', '1.0.0-beta.11', '1.0.0-rc.1', '1.0.0', '1.0.1alpha1',
      '1.0.2', '1.0.10', '1.1.0', '2.0.0rc1', '2.0.0rc2', '2.0.0rc10', '2.0.0',
      '10.0.0',
    ]
    versions.forEach((a, i) => {
      versions.forEach((b, j) => {
        expect(compareModusVersions(a, b), `${a} vs ${b}`).toBe(Math.sign(i - j))
      })
    })
  })

  it.each([
    ['2.0.0-1', '2.0.0-a'],
    ['2.0.0-BETA', '2.0.0-alpha'],
    ['2.0.0-rc.1', '2.0.0-rc.1.1'],
    ['2.0.0-rc.9007199254740992', '2.0.0-rc.9007199254740993'],
    ['1.9007199254740992.9', '1.9007199254740993.0'],
  ])('orders %s below %s without coercing labels or losing integer precision', (a, b) => {
    expect(compareModusVersions(a, b)).toBe(-1)
    expect(compareModusVersions(b, a)).toBe(1)
  })

  it.each([
    '', 'v', 'latest', '1.0', '1.2.3.4', 'v01.2.3', '1.02.3', '1.2.03', '1.2.3rc',
    '1.2.3rc01', '1.2.3-rc.01', '1.2.3--4..1', '1.2.3-', '1.2.3+', '1.2.3+dev+dev',
    '1.2.3+bad..id', '1.2.3+bad_id', '1.2.3/../setup.exe', 'v1.0.0\nv2.0.0',
  ])('rejects invalid version %j on either side', (value) => {
    expect(() => compareModusVersions(value, MODUS_VERSION)).toThrow(TypeError)
    expect(() => compareModusVersions(MODUS_VERSION, value)).toThrow(TypeError)
  })
})
