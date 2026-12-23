"""Write the standalone layout directly, without expanding fonts in the checkout."""

from pathlib import Path
import sys
import zipfile


def build(kit: Path, destination: Path, original_workspace: bytes) -> None:
    sys.path.insert(0, str(kit / "src"))
    from mathagent_kit import release_guard, template_fonts

    latex = kit / "templates" / "latex"
    pool = latex / "_shared_fonts"
    if not (pool / "font_manifest.json").is_file():
        raise FileNotFoundError("Missing font manifest. Run pnpm sync:kit first.")

    files = {}
    for name, path in release_guard.collect(kit):
        if path.is_relative_to(pool) or name == "src/mathagent_kit/template_fonts.py":
            continue
        if any(p == ".playwright-cli" or p.endswith(".egg-info") for p in path.relative_to(kit).parts):
            continue
        files[name] = path
    for font, relative in template_fonts.shared_fonts(latex, latex):
        name = (latex / relative).relative_to(kit).as_posix()
        if name in files:
            raise ValueError(f"Duplicate font path: {name}")
        files[name] = font

    # Stable order, dates and Unix executable permissions even on Windows.
    with zipfile.ZipFile(destination, "x") as archive:
        for name, path in sorted(files.items()):
            data = original_workspace if name == "src/mathagent_kit/workspace.py" else path.read_bytes()
            release_guard.member(name, data)
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    count = release_guard.inspect_zip(destination)
    if count != len(files):
        raise ValueError("ZIP membership changed")
    print(f"Verified {count} files with the kit release guard.")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]), sys.stdin.buffer.read())
