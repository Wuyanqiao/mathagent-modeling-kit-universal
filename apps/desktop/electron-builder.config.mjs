import afterPack from './scripts/after-pack.mjs'

/** @type {import('electron-builder').Configuration} */
export default {
  appId: 'io.github.wuyanqiao.modus',
  productName: 'Modus',
  executableName: 'Modus',
  copyright: 'Copyright (c) 2026 Wu Yanqiao',
  directories: { output: '../../dist/release' },
  forceCodeSigning: false,
  publish: null,
  asar: true,
  // esbuild and Vite own all JS dependencies. Returning false also disables
  // electron-builder's separate production node_modules collection pass.
  beforeBuild: async () => false,
  files: [
    'dist/main.mjs', 'dist/preload.cjs', 'dist/renderer/**',
    'resources/branding/**', 'package.json', '!**/node_modules/**',
  ],
  extraResources: [
    {
      from: '../../packages/mathagent-kit',
      to: 'mathagent-kit',
      filter: [
        'src/**', 'bin/**', 'assets/**', 'templates/**', 'skills/**', 'vendor/**',
        'pyproject.toml', 'requirements.txt', 'config.example.toml', 'CAPABILITIES.md',
        'WORKFLOW.md', 'README.md', 'LICENSE', 'mma.*', 'setup.*', 'mathagent-mcp.cmd',
        '!**/{__pycache__,.pytest_cache,.playwright-cli,.mh}{,/**}', '!**/*.py[co]',
        '!tests/**', '!benchmarks/**', '!runtime/**', '!vendor/archive/**',
      ],
    },
    { from: '../../packages/mcp-server/bin', to: 'mcp-server/bin' },
    { from: '../../packages/mcp-server/dist', to: 'mcp-server/dist' },
  ],
  win: {
    target: [{ target: 'nsis', arch: ['x64'] }, { target: 'zip', arch: ['x64'] }],
    icon: 'build/icon.ico',
    signExecutable: false,
    // ZIP inherits the platform pattern. NSIS has its own override below.
    artifactName: 'Modus-${version}-win-${arch}-portable.${ext}',
  },
  nsis: {
    artifactName: 'Modus-Setup-${version}-win-${arch}.${ext}',
    include: 'build/installer.nsh',
    installerSidebar: 'build/installer-sidebar.bmp',
    uninstallerSidebar: 'build/installer-sidebar.bmp',
    installerHeader: 'build/installer-header.bmp',
    installerLanguages: ['zh_CN', 'en_US'],
    displayLanguageSelector: false,
    oneClick: false,
    allowToChangeInstallationDirectory: true,
    createDesktopShortcut: true,
    createStartMenuShortcut: true,
    shortcutName: 'Modus',
    perMachine: false,
    uninstallDisplayName: 'Modus',
    deleteAppDataOnUninstall: false,
    runAfterFinish: true,
  },
  mac: {
    target: [{ target: 'dmg', arch: ['arm64', 'x64'] }],
    icon: 'build/icon.icns',
    identity: null,
    hardenedRuntime: false,
    gatekeeperAssess: false,
    notarize: false,
    category: 'public.app-category.developer-tools',
  },
  dmg: {
    artifactName: 'Modus-${version}-mac-${arch}.${ext}',
    background: 'build/dmg-background.png',
    iconSize: 108,
    window: { width: 660, height: 420 },
    contents: [
      { x: 180, y: 220, type: 'file' },
      { x: 480, y: 220, type: 'link', path: '/Applications' },
    ],
  },
  afterPack,
}
