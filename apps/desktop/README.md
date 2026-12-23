# MODUS desktop

Run these from the repository root with the workspace dependencies installed.

```sh
pnpm --filter @modus/desktop build
pnpm --filter @modus/desktop start
```

The build creates `dist/main.mjs`, `dist/preload.cjs`, and `dist/renderer/index.html` with its local assets. It also builds the standalone MCP CLI. Electron starts the bundled entrypoints directly. Development resolves the kit and server under `packages/`. The [builder configuration](electron-builder.config.mjs) copies `mathagent-kit/` and `mcp-server/{bin,dist}/` into Electron's resources directory outside the ASAR. The application icon stays inside the app under `resources/branding/`.

## Data and permissions

MODUS stores SQLite history, settings, projects created from chat, and encrypted secrets in `~/.modus`. Set `MODUS_DATA_DIR` to use another directory. Set `MODUS_PYTHON` to select a Python interpreter for automatic detection. Select a custom interpreter in Settings to override automatic detection. The embedded kit imports Matplotlib during discovery.

The renderer receives only `window.modus` over an isolated preload. The main process restricts requests to its top frame on the `modus://app` origin and validates paths against the active workspace. OS-backed key storage is preferred. The fallback uses an encryption key stored on the local filesystem. Settings displays which storage is active. Explicit credential synchronization can write the separate MathAgent TOML file.

## Verification

```sh
pnpm -r build
pnpm -r typecheck
pnpm -r test
pnpm --filter @modus/desktop smoke
pnpm --filter @modus/desktop test:bundle
```

The native smoke command opens a hidden sandboxed window, checks the renderer bridge and shuts down the harness. It uses a temporary profile. Leave `MODUS_DATA_DIR` unset to keep the harness data temporary too. Set `MODUS_SCREENSHOTS` to an absolute directory to capture all six pages in light and dark mode. This requires a Windows or macOS session that can start sandboxed Chromium.

The separate bundle check runs the built application on Electron's Node runtime. It simulates the native window and dialogs in JSDOM, uses the real IPC handlers, confirms a competition intake, checks a six-stage project, visits both themes and all pages, and exports Word with the embedded kit. It cannot validate native sandbox startup, OS key storage, window controls or pixel layout.

The single-figure studio renders eight quick chart families from local data. Specialized recipes can be sent to an agent for adaptation. Standalone drafts export a selected chart without editing competition records. The project variant picker uses the kit's confirmed figure targets. Quick-chart PowerPoint slides contain a high-resolution image. HTML diagram templates use the editable PowerPoint exporter.
