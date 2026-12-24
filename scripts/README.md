# Modus build and verification

Run commands from the repository root with Node.js 24 and the pnpm version pinned in `package.json`.
Use Python 3.11+ with Pillow for the icons. The kit tests also need pytest and the scientific
dependencies listed in the kit's [requirements](../packages/mathagent-kit/requirements.txt)
and [optional dependency groups](../packages/mathagent-kit/pyproject.toml).
Use a separate Python environment with those dependencies. XeLaTeX and pdfLaTeX
enable the live paper compilation tests.

```sh
pnpm install --frozen-lockfile
pnpm -r typecheck
pnpm -r test
python scripts/generate-icons.py
python scripts/generate-installer-art.py
python packages/mathagent-kit/bin/mma_entry.py --version
python packages/mathagent-kit/bin/mma_entry.py capabilities --check
python -B -m pytest -q scripts/tests
python -B -m pytest -q packages/mathagent-kit/tests
node scripts/build-companion-zip.mjs
```

## Desktop releases

The installer art generator reads `logo/` and writes two 24-bit NSIS bitmaps and both Finder
backgrounds to `apps/desktop/build/`. Use `--output-dir` to preview a new set. It checks the
installation hints against the available fonts before rendering. This release uses Microsoft
YaHei. Keep the two PNGs together so dmg-builder can combine them into a Retina background.

Run `pnpm package:win:dir` for an unpacked Windows x64 build or `pnpm package:win` for NSIS and portable ZIP output. On macOS, `pnpm package:mac` builds both DMGs. Use `pnpm package:mac:arm64` or `pnpm package:mac:x64` for one architecture. Each command rebuilds the app and CLI first. The macOS hook applies an ad hoc signature, which requires the system codesign tool.

Run `pnpm verify:packaged` on the build host. It checks the native architecture under `dist/release/win-unpacked`, `dist/release/mac-arm64` or `dist/release/mac`. Pass `--dir` with the absolute path of a different release directory if needed. Verification checks the macOS signature, exercises the ASAR in Electron's Node engine, checks all 38 tools over stdio, exports a Word document and launches a sandboxed Chromium window with `--smoke-test`. Use `MODUS_PYTHON` to select a prepared Python environment.

Collect the four desktop artifacts and the companion ZIP in a single directory. Run the following from the repository root to test the updater and write the release metadata. `pnpm build:manifest` uses the same defaults from `package.json` and `CHANGELOG.md`.

```sh
pnpm --filter @modus/harness-core test release-manifest updater
node scripts/build-release-manifest.mjs --dir dist/release --version v0.0.1rc2 --semver 0.0.1-rc.2 --repo Wuyanqiao/mathagent-modeling-kit-universal --tag v0.0.1rc2 --notes-file CHANGELOG.md
```

The generator requires all five exact, nonempty asset names for the requested version. It streams each file into SHA-256 and writes `latest.json` and `SHA256SUMS.txt`. The compact tag must match the manifest version because the updater validates each GitHub download URL.

## Refreshing the embedded kit

The checked-in kit works without an external checkout. To import a new snapshot, run
`node scripts/sync-kit.mjs`. It reads `../mathagent-MCP/mathagent-modeling-kit` by default.
You can supply a different read-only kit directory as the first argument.
The script replaces the entire embedded directory after staging a successful copy.
Keep local integration changes in `scripts/kit/` so they survive subsequent imports.

Identical template fonts share one file per SHA-256 digest. Keys in
`packages/mathagent-kit/templates/latex/_shared_fonts/font_manifest.json` are relative to
`templates/latex/`. The embedded workspace copy routine verifies and restores each
required font, preserving existing files. After refreshing the kit, rerun the checks above.

## Standalone release

The ZIP builder reads the embedded snapshot alone. It calls the kit's Python release guard,
expands the font paths directly into the archive and restores the upstream copy routine.
Set `PYTHON` to override the Python executable used by the builder.
The ZIP and its SHA-256 sidecar land in `dist/release/`. To inspect an archive separately, run
`python -B packages/mathagent-kit/scripts/check_release.py --inspect dist/release/mathagent-modeling-kit-universal-v0.0.1rc2.zip`.
