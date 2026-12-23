"""Migration tests run entirely in disposable workspaces, without release archives."""

import hashlib
import importlib.util
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from kit_test_support import make_confirmed_intake
from mathagent_kit import gallery, paths, workspace


@pytest.fixture
def project(tmp_path, monkeypatch):
    ws = tmp_path / "legacy"
    answers = make_confirmed_intake(data_source="none")
    utils = ws / "_utils"
    utils.mkdir(parents=True)
    originals = {}
    for name in workspace._LEGACY_GALLERY_SHA256:
        content = f"original: {name}\n".encode()
        (utils / name).write_bytes(content)
        originals[name] = content
        # Small stand-ins exercise the exact-byte check without redistributing old releases.
        monkeypatch.setitem(workspace._LEGACY_GALLERY_SHA256, name, {hashlib.sha256(content).hexdigest()})
    return ws, answers, originals


def test_only_confirmed_reinit_can_upgrade_and_back_up_once(project):
    ws, answers, originals = project
    utils = ws / "_utils"
    fresh = workspace.init_workspace(ws, intake=answers, allow_reinit=True)
    assert fresh["ok"] and not fresh["reinitialized"]
    assert not workspace.init_workspace(ws, intake=dict(answers, confirmed=False, allow_reinit=True))["ok"]
    assert not workspace.init_workspace(ws, intake=dict(answers, allow_reinit="true"))["ok"]
    assert workspace.init_workspace(ws, intake=answers, allow_reinit=True, copy_utils=False)["ok"]
    unchanged = workspace.init_workspace(ws, intake=answers)
    assert unchanged["ok"] and unchanged["reinitialized"]
    assert unchanged["gallery_migration"]["preserved"].keys() == originals.keys()
    assert "allow_reinit=true" in " ".join(unchanged["gallery_migration"]["guidance"])
    assert not list((ws / ".mh").glob("gallery-backup-*"))
    assert all((utils / name).read_bytes() == data for name, data in originals.items())

    result = workspace.init_workspace(ws, intake=dict(answers, allow_reinit=True))
    assert result["ok"]
    report = result["gallery_migration"]
    assert set(report["updated"]) == {
        "plot_utils.py", "gpt_image.py", "figure_recipes_academic.md", "figure_recipes_advanced.md",
        "figure_recipes_competition.md", "figure_recipes_empirical.md",
        "figure_recipes_journal.md", "figure_style_guide.md", "mcm_ai_figures.md",
    }
    assert not report["preserved"]
    assert (utils / "journal_tools.py").read_bytes() == (paths.VENDOR_SCRIPTS_DIR / "journal_tools.py").read_bytes()
    backup = ws / report["backup_dir"]
    assert backup.parent == ws / ".mh"
    for name, data in originals.items():
        assert (backup / name).read_bytes() == data
        canonical = paths.VENDOR_TOOLS_DIR if name == "gpt_image.py" else paths.VENDOR_SCRIPTS_DIR
        assert (utils / name).read_bytes() == (canonical / name).read_bytes()
    again = workspace.init_workspace(ws, intake=answers, allow_reinit=True)
    assert again["ok"]
    assert again["gallery_migration"] == {"updated": [], "backup_dir": "", "preserved": {}, "guidance": []}
    assert list((ws / ".mh").glob("gallery-backup-*")) == [backup]

    # Import the workspace's copy, so a missing publisher_profiles.json cannot be
    # masked by the source module's relative lookup of its neighboring registry.
    assert (utils / "publisher_profiles.json").read_bytes() == paths.PUBLISHER_PROFILES_FILE.read_bytes()
    spec = importlib.util.spec_from_file_location("workspace_plot_utils", utils / "plot_utils.py")
    plot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plot)
    assert len(plot.load_publisher_profiles()) == 8
    widths = gallery.browse("publishers", limit=30)["items"]
    assert len(widths) == 23
    for row in widths:
        assert plot.publisher_width_in(row["id"]) == pytest.approx(row["width_mm"] / 25.4, abs=0.001)


def test_preserve_local_edits_unrecognized_files_and_hardlinks(project):
    ws, answers, originals = project
    assert workspace.init_workspace(ws, intake=answers, copy_utils=False)["ok"]
    utils = ws / "_utils"
    custom = {
        "plot_utils.py": originals["plot_utils.py"] + b" ",
        "figure_style_guide.md": b"unrecognized edition",
        "publisher_profiles.json": b"{}",
    }
    for name, data in custom.items():
        (utils / name).write_bytes(data)
    shared = ws.parent / "shared.py"
    shared.hardlink_to(utils / "gpt_image.py")
    report = workspace.init_workspace(ws, intake=answers, allow_reinit=True)["gallery_migration"]
    assert set(report["preserved"]) == {"plot_utils.py", "figure_style_guide.md", "gpt_image.py"}
    assert "figure_recipes_journal.md" in report["updated"]
    assert "手动合并" in " ".join(report["guidance"])
    assert shared.samefile(utils / "gpt_image.py") and shared.read_bytes() == originals["gpt_image.py"]
    for name, data in custom.items():
        assert (utils / name).read_bytes() == data
        assert not (ws / report["backup_dir"] / name).exists()


def test_replacement_failure_leaves_original_and_backup(project, monkeypatch):
    ws, answers, originals = project
    assert workspace.init_workspace(ws, intake=answers, copy_utils=False)["ok"]
    target = ws / "_utils" / "plot_utils.py"
    replace = Path.replace

    def fail_one(path, dest):
        if dest == target:
            raise PermissionError("open in editor")
        return replace(path, dest)

    monkeypatch.setattr(Path, "replace", fail_one)
    report = workspace.init_workspace(ws, intake=answers, allow_reinit=True)["gallery_migration"]
    assert "open in editor" in report["preserved"][target.name]
    assert target.read_bytes() == originals[target.name]
    assert (ws / report["backup_dir"] / target.name).read_bytes() == originals[target.name]


def test_refuse_redirected_utils_before_writes(project, monkeypatch):
    ws, answers, _ = project
    assert workspace.init_workspace(ws, intake=answers, copy_utils=False)["ok"]
    before = (ws / ".mh" / "writing_spec.json").read_bytes()
    # Simulate a Windows junction, including on runners without symlink privileges.
    original = Path.lstat
    junction = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
    monkeypatch.setattr(Path, "lstat", lambda path: junction if path == ws / "_utils" else original(path))
    res = workspace.init_workspace(ws, intake=answers, allow_reinit=True)
    assert not res["ok"] and "junction" in res["error"]
    assert (ws / ".mh" / "writing_spec.json").read_bytes() == before
    assert not list((ws / ".mh").glob("gallery-backup-*"))


def test_leave_symlinks_and_dangling_targets_untouched(project, monkeypatch):
    ws, answers, originals = project
    assert workspace.init_workspace(ws, intake=answers, copy_utils=False)["ok"]
    simulated = set()
    for name in ("plot_utils.py", "gpt_image.py"):
        target = ws / "_utils" / name
        external = ws.parent / name
        if name == "plot_utils.py":
            external.write_bytes(originals[name])
        target.unlink()
        try:
            target.symlink_to(external)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            # Non-admin Windows hosts may lack SeCreateSymbolicLinkPrivilege.
            # Supply lstat's symlink flag for a known original and an absent file.
            simulated.add(target)
            if external.exists():
                target.write_bytes(external.read_bytes())
    if simulated:
        original = Path.lstat
        link = SimpleNamespace(st_mode=stat.S_IFLNK)
        monkeypatch.setattr(Path, "lstat", lambda path: link if path in simulated else original(path))
    report = workspace.init_workspace(ws, intake=answers, allow_reinit=True)["gallery_migration"]
    assert set(report["preserved"]) == {"plot_utils.py", "gpt_image.py"}
    assert (ws.parent / "plot_utils.py").read_bytes() == originals["plot_utils.py"]
    assert not (ws.parent / "gpt_image.py").exists()
    assert (ws / "_utils" / "plot_utils.py").read_bytes() == originals["plot_utils.py"]
    assert not (ws / "_utils" / "gpt_image.py").exists()
