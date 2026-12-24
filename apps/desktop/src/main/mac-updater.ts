import { constants } from 'node:fs'
import { access, lstat } from 'node:fs/promises'
import type { InstallAction } from '@modus/harness-core'

type MacUpdate = Extract<InstallAction, { kind: 'replace-mac-app' }>
const standardBundle = '/Applications/Modus.app'

async function writableBundle(target: string) {
  const stat = await lstat(target)
  if (!stat.isDirectory() || stat.isSymbolicLink()) return false
  const write = constants.W_OK | constants.X_OK
  await access(target, write)
  await access('/Applications', write)
  return true
}

// Pass all dynamic values as positional arguments. Stage beside the target so
// both the backup and the promotion are renames on the same filesystem.
const script = String.raw`set -eu
umask 077
pid=$1
dmg=$2
target=$3
expected=$4
[ "$target" = /Applications/Modus.app ] || exit 1
while kill -0 "$pid" 2>/dev/null; do /bin/sleep 1; done
base=''
mounted=no
done_install=no
cleanup() {
  set +e
  if [ "$mounted" = yes ]; then /usr/bin/hdiutil detach -quiet "$base/volume"; fi
  if [ -n "$base" ]; then
    if [ "$done_install" = yes ]; then
      /bin/rm -rf "$base/previous.app"
    elif [ -d "$base/previous.app" ]; then
      if [ -d "$target" ]; then /bin/mv "$target" "$base/failed.app"; fi
      if [ ! -e "$target" ]; then /bin/mv "$base/previous.app" "$target"; fi
    fi
    /bin/rm -rf "$base/new.app" "$base/failed.app"
    /bin/rm -f "$base/update.dmg"
    /bin/rmdir "$base/volume" "$base" 2>/dev/null || :
  fi
  if [ "$done_install" != yes ]; then /usr/bin/open -a "$target"; fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
valid_bundle() {
  [ -d "$1" ] && [ ! -L "$1" ] && [ -x "$1/Contents/MacOS/Modus" ] &&
    [ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$1/Contents/Info.plist")" = io.github.wuyanqiao.modus ]
}
valid_bundle "$target" || exit 1
base=$(/usr/bin/mktemp -d /Applications/.modus-update.XXXXXXXX)
/bin/mkdir "$base/volume"
# Check the exact private copy we will mount, even if the cache changed after quit.
/bin/cp "$dmg" "$base/update.dmg"
digest=$(/usr/bin/shasum -a 256 < "$base/update.dmg")
[ "$digest" = "$expected  -" ] || exit 1
/usr/bin/hdiutil attach -nobrowse -quiet -readonly -mountpoint "$base/volume" "$base/update.dmg"
mounted=yes
source="$base/volume/Modus.app"
valid_bundle "$source" || exit 1
/usr/bin/ditto "$source" "$base/new.app"
valid_bundle "$base/new.app" || exit 1
/usr/bin/xattr -cr "$base/new.app"
/bin/mv "$target" "$base/previous.app"
/bin/mv "$base/new.app" "$target"
/usr/bin/open -a "$target"
done_install=yes`

export function macUpdateArgs(action: MacUpdate, pid: number) {
  if (action.currentInstallDir !== standardBundle || !Number.isSafeInteger(pid) || pid < 1 ||
      !/^\/[^\0]*\.dmg$/i.test(action.path) || !/^[a-f0-9]{64}$/i.test(action.sha256)) {
    throw new Error('Invalid macOS update arguments')
  }
  return ['-c', script, 'modus-update', String(pid), action.path, standardBundle, action.sha256.toLowerCase()]
}

export async function launchMacUpdate(
  action: MacUpdate,
  launch: (file: string, args: string[]) => Promise<void>,
  writable = writableBundle,
) {
  if (action.currentInstallDir !== standardBundle) return false
  try {
    if (!await writable(action.currentInstallDir)) return false
    await launch('/bin/sh', macUpdateArgs(action, process.pid))
    return true
  } catch {
    // A denied permission or failed spawn leaves the current process intact.
    return false
  }
}
