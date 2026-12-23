# -*- coding: utf-8 -*-
"""深度学习 / 增强机器学习库：检查与按需安装。装在独立文件夹，不装进软件自带的 Python。

软件自带的 Python 通常已带 CPU 版 PyTorch / torchvision、lightgbm、xgboost、catboost、scikit-learn、
opencv、scikit-image（以 `check` 的输出为准）：用 CPU 训练直接用，不用下载。本脚本只在两种情况下下载：
1. 有合适的 NVIDIA 显卡、要用显卡训练：下载与自带版本同号的显卡版 PyTorch / torchvision（约 2 GB），
   放进独立文件夹；计算时 `_utils/run_compute.py` 把它排在自带库前面，于是 `import torch` 拿到显卡版。
2. 自带里没有的库（如 timm）：只装缺的那几个和它们缺的依赖，放进另一个独立文件夹。

为什么不直接 pip install：软件自带的 Python 受完整性校验保护（往里装包会让软件下次启动校验失败），
通常也没有写权限；pip 升级依赖时还可能卸掉自带的库。

用法（在工作区根目录，用本轮检测到的 Python 运行）：
  "$PYTHON" _utils/dl_env.py check                      # 显卡、自带的库、已下载的库：不联网、不安装
  "$PYTHON" _utils/dl_env.py install torch              # 有合适的显卡 → 显卡版；否则直接用自带 CPU 版（不下载）
  "$PYTHON" _utils/dl_env.py install torch --device cpu # 停用已下载的显卡版，回到自带 CPU 版
  "$PYTHON" _utils/dl_env.py install timm               # 自带里没有的库
显卡版选择：50 系等新显卡（算力 ≥12.0）需要驱动 ≥580，用 CUDA 13.0 版；
其他 NVIDIA 显卡驱动 ≥580 用 CUDA 13.0 版、驱动 ≥528 用 CUDA 12.6 版；否则用 CPU 版。
下载期间每 30 秒打印一行进度。

最后一行输出 JSON：{"ok":…, "torch":…, "cuda":…, "device":…, "message":…}
退出码：0=可用 1=安装或导入失败 2=库目录不可写或空间不足
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from importlib import metadata
from importlib.machinery import PathFinder
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except Exception:
    pass

TAG = f"py{sys.version_info.major}{sys.version_info.minor}"
PYPI_MIRRORS = (
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://mirrors.aliyun.com/pypi/simple/",
    "https://pypi.org/simple",
)
# 显卡版 PyTorch 的下载源：国内镜像在前，官方源兜底
TORCH_SOURCES = (
    ("--index-url", "https://mirrors.nju.edu.cn/pytorch/whl/{variant}"),
    ("--index-url", "https://download.pytorch.org/whl/{variant}"),
    ("--no-index", "--find-links", "https://mirrors.aliyun.com/pytorch-wheels/{variant}/"),
)
NEED_GB = {"cpu": 2.0, "cu126": 7.0, "cu130": 7.0}
ALIASES = {"pytorch": "torch", "sklearn": "scikit-learn", "cv2": "opencv-python-headless",
           "opencv": "opencv-python-headless"}
MODULES = {"scikit-learn": "sklearn", "opencv-python": "cv2", "opencv-python-headless": "cv2",
           "opencv-contrib-python": "cv2", "opencv-contrib-python-headless": "cv2", "pillow": "PIL",
           "pyyaml": "yaml", "scikit-image": "skimage", "pytorch-lightning": "pytorch_lightning",
           "huggingface-hub": "huggingface_hub", "segmentation-models-pytorch": "segmentation_models_pytorch"}
BUNDLED_SHOWN = ("torch", "torchvision", "lightgbm", "xgboost", "catboost", "scikit-learn",
                 "opencv-python-headless", "opencv-contrib-python", "scikit-image", "pillow")


def libs_root() -> Path:
    return Path(os.environ.get("MODEX_PYLIBS_DIR") or (Path.home() / ".modex" / "pylibs"))


def _pointer() -> Path:
    return libs_root() / f"active-{TAG}.json"


def read_pointer() -> dict:
    try:
        data = json.loads(_pointer().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def active_dirs(pointer: dict | None = None) -> list[Path]:
    """计算时排在自带库前面的目录：显卡版 PyTorch 在前，其他库在后。"""
    pointer = read_pointer() if pointer is None else pointer
    out = []
    for key in ("torch_dir", "extra_dir"):
        value = pointer.get(key)
        if value and Path(value).is_dir():
            out.append(Path(value))
    return out


def canon(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _site_index(path: list[str]) -> int:
    """第一个 site-packages 的位置：独立文件夹插在它前面（标准库之后、自带库之前）。"""
    for i, entry in enumerate(path):
        if "site-packages" in entry.replace("\\", "/").lower():
            return i
    return len(path)


def _view(dirs: list[Path]) -> list[str]:
    path = list(sys.path)
    index = _site_index(path)
    path[index:index] = [str(d) for d in dirs if str(d) not in path]
    return path


def installed_versions(dirs: list[Path]) -> dict[str, str]:
    """按计算时的导入顺序（独立文件夹在前）列出能找到的发行包版本；同名包取最先找到的。"""
    seen: dict[str, str] = {}
    for entry in _view(dirs):
        if not entry or not os.path.isdir(entry):
            continue
        for dist in metadata.distributions(path=[entry]):
            name = canon(dist.metadata.get("Name") or "")
            if name and name not in seen:
                seen[name] = dist.version
    return seen


def _requirement(text: str):
    """返回 (规范名, 版本约束或 None, 是否适用于本机)。没有 packaging 时只认包名。"""
    try:
        from pip._vendor.packaging.requirements import Requirement
    except Exception:  # pragma: no cover - 自带 Python 都有 pip
        match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", text)
        return (canon(match.group(1)) if match else "", None, ";" not in text)
    try:
        req = Requirement(text)
    except Exception:
        return "", None, False
    applies = req.marker is None or req.marker.evaluate({"extra": ""})
    return canon(req.name), (req.specifier if str(req.specifier) else None), applies


def _satisfied(text: str, have: dict[str, str], dirs: list[Path]) -> bool:
    name, spec, _applies = _requirement(text)
    if not name:
        return False
    version = have.get(name)
    if version is not None:
        return spec is None or spec.contains(version, prereleases=True)
    # 同一个模块常有好几个发行名（opencv-python / -headless / -contrib）：没写版本约束时能导入就算有
    return spec is None and PathFinder.find_spec(MODULES.get(name, name.replace("-", "_")), _view(dirs)) is not None


def unsatisfied_requirements(installed: list[Path], dirs: list[Path]) -> list[str]:
    """installed 里各发行包声明的依赖中，按 dirs 的导入顺序找不到或版本不够的那些。"""
    have = installed_versions(dirs)
    missing: dict[str, str] = {}
    for folder in installed:
        if not folder.is_dir():
            continue
        for dist in metadata.distributions(path=[str(folder)]):
            for raw in dist.requires or []:
                name, spec, applies = _requirement(raw)
                if not name or not applies:
                    continue
                version = have.get(name)
                if version is not None and (spec is None or spec.contains(version, prereleases=True)):
                    continue
                missing[name] = name + (str(spec) if spec is not None else "")
    return sorted(missing.values())


def gpu_info() -> dict:
    """nvidia-smi 查第一张卡：名称、驱动主版本、显存、算力。没有 N 卡返回 {}。"""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        candidate = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
        exe = str(candidate) if candidate.is_file() else None
    if exe is None:
        return {}
    for fields in ("name,driver_version,memory.total,compute_cap", "name,driver_version,memory.total"):
        try:
            out = subprocess.run([exe, f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace")
        except (OSError, subprocess.SubprocessError):
            return {}
        if out.returncode == 0 and out.stdout.strip():
            parts = [p.strip() for p in out.stdout.strip().splitlines()[0].split(",")]
            info = {"name": parts[0], "driver": parts[1] if len(parts) > 1 else ""}
            try:
                info["memory_mb"] = int(float(parts[2]))
            except (IndexError, ValueError):
                pass
            try:
                info["compute_cap"] = float(parts[3])
            except (IndexError, ValueError):
                pass
            return info
    return {}


def choose_variant(gpu: dict, device: str = "auto") -> tuple[str, str]:
    """返回 (variant, 说明)。variant ∈ cpu / cu126 / cu130。"""
    if device == "cpu" or not gpu:
        return "cpu", "没有检测到 NVIDIA 显卡，用 CPU 版" if not gpu else "按要求用 CPU 版"
    try:
        driver = int(str(gpu.get("driver", "0")).split(".")[0])
    except ValueError:
        driver = 0
    cap = gpu.get("compute_cap")
    name = gpu.get("name", "显卡")
    if cap is not None and cap >= 12.0:
        if driver >= 580:
            return "cu130", f"{name}（算力 {cap}）用 CUDA 13.0 显卡版"
        return "cpu", (f"{name} 需要 580 以上的显卡驱动才能用显卡训练（当前 {gpu.get('driver')}），"
                       "先用 CPU 版；更新 NVIDIA 驱动后可重新安装显卡版")
    if driver >= 580 and (cap is None or cap >= 7.5):
        return "cu130", f"{name} 用 CUDA 13.0 显卡版"
    if driver >= 528 and (cap is None or cap >= 5.0):
        return "cu126", f"{name} 用 CUDA 12.6 显卡版"
    return "cpu", f"{name} 的驱动（{gpu.get('driver')}）或算力太旧，用 CPU 版"


def bundled_version(name: str) -> str | None:
    """软件自带的 Python 里的版本（不含独立文件夹）。"""
    return installed_versions([]).get(canon(name))


def _heartbeat(stop: threading.Event, label: str) -> None:
    start = time.time()
    while not stop.wait(30):
        print(f"[dl_env] {label}进行中，已用 {int((time.time() - start) // 60)} 分 {int((time.time() - start) % 60)} 秒…")


def _pip(args: list[str], label: str) -> int:
    command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir",
               "--no-warn-script-location", "--prefer-binary", "--timeout", "60", "--retries", "3", *args]
    print("[dl_env] pip install " + " ".join(args))
    stop = threading.Event()
    watcher = threading.Thread(target=_heartbeat, args=(stop, label), daemon=True)
    watcher.start()
    try:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            if line and not line.startswith("  ") and "━" not in line:
                print(f"[pip] {line[:200]}")
        return proc.wait()
    finally:
        stop.set()


def _verify(dirs: list[Path], modules: list[str]) -> dict:
    """在新进程里按计算时的导入顺序导入，报告版本与显卡是否可用。"""
    code = (
        "import sys, json\n"
        f"dirs = {[str(d) for d in dirs]!r}\n"
        "i = next((k for k, p in enumerate(sys.path) if 'site-packages' in p.replace('\\\\', '/').lower()), len(sys.path))\n"
        "sys.path[i:i] = [d for d in dirs if d not in sys.path]\n"
        "out = {}\n"
        f"for name in {modules!r}:\n"
        "    try:\n"
        "        mod = __import__(name)\n"
        "        out[name] = getattr(mod, '__version__', 'ok')\n"
        "    except Exception as exc:\n"
        "        out[name] = 'ERROR: ' + type(exc).__name__ + ': ' + str(exc)[:160]\n"
        "if 'torch' in out and not str(out['torch']).startswith('ERROR'):\n"
        "    import torch\n"
        "    out['torch_file'] = torch.__file__\n"
        "    out['cuda'] = bool(torch.cuda.is_available())\n"
        "    out['device'] = torch.cuda.get_device_name(0) if out['cuda'] else 'cpu'\n"
        "    if out['cuda']:\n"
        "        x = torch.ones(256, 256, device='cuda'); out['cuda_check'] = float((x @ x).sum().item())\n"
        "print(json.dumps(out, ensure_ascii=False))\n"
    )
    try:
        proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600,
                              encoding="utf-8", errors="replace")
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def _write_pointer(pointer: dict) -> None:
    pointer = {**pointer, "python": TAG, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    _pointer().write_text(json.dumps(pointer, ensure_ascii=False, indent=2), encoding="utf-8")


def _module_name(requirement: str) -> str:
    name = _requirement(requirement)[0] or requirement.lower()
    return MODULES.get(name, name.replace("-", "_"))


def _broken(checked: dict) -> dict:
    if "error" in checked:
        return {"error": checked["error"]}
    return {k: v for k, v in checked.items() if isinstance(v, str) and v.startswith("ERROR")}


def _try_sources(base: list[str], attempts: list[list[str]], packages: list[str], label: str) -> bool:
    for attempt in attempts:
        if _pip(base + attempt + packages, label) == 0:
            return True
        print("[dl_env] 这个下载源没成功，换下一个…")
    return False


def _pypi_sources() -> list[list[str]]:
    return [["--index-url", mirror] for mirror in PYPI_MIRRORS]


def _install_with_missing_deps(target: Path, packages: list[str], sources: list[list[str]], label: str,
                               dirs: list[Path]) -> tuple[bool, list[str]]:
    """只装点名的包（--no-deps），再一轮轮补它们缺的依赖；自带里已满足的依赖一律不重装。"""
    base = ["--target", str(target), "--upgrade", "--no-deps"]
    if not _try_sources(base, sources, packages, label):
        return False, packages
    for _ in range(8):
        missing = unsatisfied_requirements([target], dirs)
        if not missing:
            return True, []
        print("[dl_env] 补装缺的依赖：" + "、".join(missing))
        if not _try_sources(base, _pypi_sources(), missing, "补装依赖 "):
            return False, missing
    missing = unsatisfied_requirements([target], dirs)
    return not missing, missing


def _writable_root() -> tuple[Path | None, str]:
    root = libs_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return None, f"库目录不可写：{root}（{type(exc).__name__}）"
    return root, ""


def _space_ok(root: Path, need: float) -> str:
    free_gb = shutil.disk_usage(root).free / 1024 ** 3
    return "" if free_gb >= need else f"{root} 所在磁盘只剩 {free_gb:.1f} GB，至少需要 {need:.0f} GB"


def _emit(payload: dict) -> int:
    rc = 0 if payload.get("ok") else int(payload.pop("_rc", 1) or 1)
    payload.pop("_rc", None)
    print(json.dumps(payload, ensure_ascii=False))
    return rc


def cmd_check() -> int:
    gpu = gpu_info()
    variant, why = choose_variant(gpu)
    pointer = read_pointer()
    dirs = active_dirs(pointer)
    have = installed_versions([])
    bundled = {name: have[name] for name in BUNDLED_SHOWN if name in have}
    checked = _verify(dirs, ["torch", "torchvision"]) if (dirs or "torch" in bundled) else {}
    if gpu:
        detail = "，".join(x for x in (f"显存 {round(gpu['memory_mb'] / 1024)} GB" if gpu.get("memory_mb") else "",
                                       f"算力 {gpu['compute_cap']}" if gpu.get("compute_cap") else "",
                                       f"驱动 {gpu.get('driver')}") if x)
        print(f"[dl_env] 显卡：{gpu.get('name')}（{detail}）")
    else:
        print("[dl_env] 显卡：没有检测到 NVIDIA 显卡")
    print("[dl_env] 软件自带：" + ("、".join(f"{k} {v}" for k, v in bundled.items()) or "没有深度学习/增强学习库"))
    for d in dirs:
        print(f"[dl_env] 已启用的独立文件夹：{d}")
    if checked.get("torch") and not str(checked["torch"]).startswith("ERROR"):
        where = "显卡 " + str(checked.get("device")) if checked.get("cuda") else "CPU"
        print(f"[dl_env] 计算时 import torch 得到 {checked['torch']}，用 {where} 计算")
    if variant != "cpu" and not checked.get("cuda"):
        print(f"[dl_env] 建议：{why}，要用显卡训练先运行 install torch（下载约 2 GB）")
    elif variant == "cpu":
        print(f"[dl_env] 建议：{why}；软件自带 CPU 版可直接训练" if "torch" in bundled else f"[dl_env] 建议：{why}")
    return _emit({"ok": True, "gpu": gpu, "suggested": variant, "why": why, "bundled": bundled,
                  "active_dirs": [str(d) for d in dirs], "torch": checked.get("torch"),
                  "cuda": checked.get("cuda"), "device": checked.get("device")})


def _torch_pins(variant: str) -> list[str]:
    """与自带 CPU 版同号的显卡版（依赖与自带的完全一致）。自带里 torch、torchvision 不全时两个都不限版本，
    让下载源给出配套的一对（只钉一个会让另一个的依赖去 PyPI 拉 CPU 版，把显卡版覆盖掉）。"""
    have = installed_versions([])
    versions = [have.get(name) for name in ("torch", "torchvision")]
    if variant == "cpu" or not all(versions):
        return ["torch", "torchvision"]
    return [f"{name}=={version.split('+', 1)[0]}+{variant}" for name, version in zip(("torch", "torchvision"), versions)]


def install_torch(device: str) -> int:
    root, error = _writable_root()
    if root is None:
        return _emit({"ok": False, "message": error, "_rc": 2})
    pointer = read_pointer()
    variant, why = choose_variant(gpu_info(), device)
    if device == "gpu" and variant == "cpu":
        return _emit({"ok": False, "message": "要求显卡版但不满足条件：" + why})
    print(f"[dl_env] {why}")
    bundled = bundled_version("torch")
    if variant == "cpu" and bundled:
        pointer["torch_dir"], pointer["variant"] = None, "bundled-cpu"
        checked = _verify(active_dirs(pointer), ["torch", "torchvision"])
        if _broken(checked):
            return _emit({"ok": False, "checked": checked, "message": "软件自带的 PyTorch 导入失败，看 checked 里的报错"})
        _write_pointer(pointer)
        return _emit({"ok": True, "variant": "bundled-cpu", "torch": checked.get("torch"), "cuda": False,
                      "device": "cpu", "message": f"用软件自带的 CPU 版 PyTorch {bundled}，不用下载"})
    target = root / f"{TAG}-{variant}"
    others = [d for d in active_dirs(pointer) if d != target and str(d) != pointer.get("torch_dir")]
    if pointer.get("torch_dir") == str(target) and target.is_dir():
        checked = _verify([target, *others], ["torch", "torchvision"])
        if not _broken(checked) and (variant == "cpu" or checked.get("cuda")):
            return _emit({"ok": True, "variant": variant, "dir": str(target), "torch": checked.get("torch"),
                          "cuda": checked.get("cuda"), "device": checked.get("device"),
                          "message": "已经装好，不用重复下载"})
    space = _space_ok(root, NEED_GB.get(variant, 2.0))
    if space:
        return _emit({"ok": False, "message": space, "_rc": 2})
    target.mkdir(parents=True, exist_ok=True)
    pins = _torch_pins(variant)
    if variant == "cpu":
        sources = _pypi_sources()
    else:
        sources = [[part.format(variant=variant) for part in attempt] for attempt in TORCH_SOURCES]
    ok, missing = _install_with_missing_deps(target, pins, sources, "下载并安装 PyTorch ", [target, *others])
    if not ok and missing == pins and pins != ["torch", "torchvision"]:
        print("[dl_env] 与自带同号的版本没下载到，改装最新版…")
        ok, missing = _install_with_missing_deps(target, ["torch", "torchvision"], sources,
                                                 "下载并安装 PyTorch ", [target, *others])
    if not ok:
        return _emit({"ok": False, "dir": str(target), "missing": missing,
                      "message": "PyTorch 安装失败：所有下载源都没成功，看上方 [pip] 输出；可先用软件自带的 CPU 版"})
    checked = _verify([target, *others], ["torch", "torchvision"])
    if _broken(checked):
        return _emit({"ok": False, "dir": str(target), "checked": checked,
                      "message": "装好了但导入失败，看 checked 里的报错；可先用软件自带的 CPU 版"})
    pointer.update(torch_dir=str(target), variant=variant, torch=checked.get("torch"), cuda=checked.get("cuda"))
    _write_pointer(pointer)
    message = "可以用了：计算脚本请用 _utils/run_compute.py 启动（会自动用上这个显卡版）"
    if variant != "cpu" and not checked.get("cuda"):
        message += "；注意：显卡版装好了但 CUDA 不可用，会退回 CPU 计算"
    return _emit({"ok": True, "dir": str(target), "variant": variant, "torch": checked.get("torch"),
                  "cuda": checked.get("cuda"), "device": checked.get("device"), "message": message})


def install_packages(packages: list[str]) -> int:
    root, error = _writable_root()
    if root is None:
        return _emit({"ok": False, "message": error, "_rc": 2})
    pointer = read_pointer()
    dirs = active_dirs(pointer)
    have = installed_versions(dirs)
    present = [p for p in packages if _satisfied(p, have, dirs)]
    todo = [p for p in packages if p not in present]
    if present:
        print("[dl_env] 已经有了，不用装：" + "、".join(present))
    if not todo:
        checked = _verify(dirs, sorted({_module_name(p) for p in packages}))
        if _broken(checked):
            return _emit({"ok": False, "checked": checked, "message": "库在但导入失败，看 checked 里的报错"})
        return _emit({"ok": True, "checked": checked, "message": "都已经有了：" + "、".join(packages)})
    space = _space_ok(root, 1.0)
    if space:
        return _emit({"ok": False, "message": space, "_rc": 2})
    target = Path(pointer["extra_dir"]) if pointer.get("extra_dir") else root / f"{TAG}-extra"
    target.mkdir(parents=True, exist_ok=True)
    order = [d for d in dirs if d != target] + [target]
    ok, missing = _install_with_missing_deps(target, todo, _pypi_sources(), "下载并安装 " + "、".join(todo) + " ",
                                             order)
    if not ok:
        return _emit({"ok": False, "dir": str(target), "missing": missing,
                      "message": "安装失败：所有下载源都没成功，看上方 [pip] 输出"})
    checked = _verify(order, sorted({_module_name(p) for p in packages}))
    if _broken(checked):
        return _emit({"ok": False, "dir": str(target), "checked": checked,
                      "message": "装好了但导入失败，看 checked 里的报错"})
    pointer["extra_dir"] = str(target)
    _write_pointer(pointer)
    return _emit({"ok": True, "dir": str(target), "checked": checked,
                  "message": "可以用了：计算脚本请用 _utils/run_compute.py 启动（会自动用上这些库）"})


def cmd_install(packages: list[str], device: str) -> int:
    packages = [ALIASES.get(p.lower(), p) for p in packages]
    wants_torch = any(_requirement(p)[0] in ("torch", "torchvision") for p in packages)
    others = [p for p in packages if _requirement(p)[0] not in ("torch", "torchvision")]
    if wants_torch:
        rc = install_torch(device)
        if rc != 0 or not others:
            return rc
    return install_packages(others)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="检查与按需安装深度学习库（独立文件夹）")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    install = sub.add_parser("install")
    install.add_argument("packages", nargs="+")
    install.add_argument("--device", choices=("auto", "cpu", "gpu"), default="auto")
    args = parser.parse_args(argv)
    if args.cmd == "check":
        return cmd_check()
    return cmd_install(args.packages, args.device)


if __name__ == "__main__":
    raise SystemExit(main())
