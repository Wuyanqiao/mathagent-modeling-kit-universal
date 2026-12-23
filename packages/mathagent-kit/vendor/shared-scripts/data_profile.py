# -*- coding: utf-8 -*-
"""数据建档 — 用户数据的权威台账，第 6 道闸的基准来源。

把"传进来的数据长什么样"从"AI 记在上下文里"变成"机器探测后落盘成 DATA_PROFILE.json"。
后续任何一步要核对行数/sheet 数/列名，一律读这份档，而不是靠上下文记忆（会漂移/被压缩）。
与 PROBLEM_FACTS.json（题面参数权威源）同一套哲学，只是对象换成"数据本身"。

对每个 user_data/*.{csv,xlsx,xls}：逐文件（Excel 逐 sheet）记录行数、列名、每列缺失率、sha256。
大文件用分块计数防 OOM（上传上限 10G，超大 xlsx 用只读流式逐行数）。
图片数据集（≥20 张）另记各目录张数、按子目录分类的类别分布、抽样尺寸和标注文件，写进 images 段。
只 print 摘要，完整结构写进 DATA_PROFILE.json。

用法：
  python _utils/data_profile.py [--datadir user_data] [--out DATA_PROFILE.json]
电脑访问开着、数据留在用户电脑上的数据位置时（没给 --datadir），这些位置一起建档，键用完整路径（D:/比赛/附件1.csv）。
退出码：0=建档成功（含无数据文件的情形） 1=有文件全部读取失败
"""
from __future__ import annotations
import sys
import os
import json
import glob
import hashlib
import argparse

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

try:
    import pandas as pd
except ImportError:
    print("[data_profile] 缺 pandas，跳过建档（不阻断）")
    sys.exit(0)

CSV_ENCODINGS = ["utf-8", "utf-8-sig", "gbk", "gb2312", "latin-1"]
CHUNK = 100_000          # CSV 分块行数，控内存


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def _profile_frame(df) -> dict:
    """从一个 DataFrame 抽字段级摘要（不落原始数据，只落元信息）。"""
    n = int(len(df))
    miss = {}
    for col in df.columns:
        nulls = int(df[col].isnull().sum())
        if nulls:
            miss[str(col)] = round(nulls / n, 4) if n else 1.0
    return {"rows": n, "cols": [str(c) for c in df.columns], "null_rate": miss}


def _profile_csv(path: str) -> dict:
    """分块读 CSV：累计行数、取列名、按块累计每列缺失数（防大文件 OOM）。"""
    for enc in CSV_ENCODINGS:
        try:
            total, cols, null_acc = 0, None, {}
            for chunk in pd.read_csv(path, encoding=enc, chunksize=CHUNK):
                if cols is None:
                    cols = [str(c) for c in chunk.columns]
                    null_acc = {c: 0 for c in cols}
                total += len(chunk)
                for c in chunk.columns:
                    null_acc[str(c)] = null_acc.get(str(c), 0) + int(chunk[c].isnull().sum())
            miss = {c: round(v / total, 4) for c, v in null_acc.items() if v} if total else {}
            return {"encoding": enc, "sheets": {"__csv__": {"rows": total, "cols": cols or [], "null_rate": miss}},
                    "total_rows": total, "n_sheets": 1}
        except UnicodeDecodeError:
            continue
        except Exception as e:                       # 编码对了但解析炸 → 记错误、别再换编码
            return {"error": f"{type(e).__name__}: {e}"}
    return {"error": "所有编码均无法解码"}


BIG_EXCEL_BYTES = 60 * 1024 * 1024   # 超过这个大小的 xlsx 改用只读流式逐行数，防一次读进内存


def _profile_excel_streaming(path: str) -> dict:
    """大 xlsx：openpyxl 只读模式逐行累计行数和各列缺失数，内存恒定。"""
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheets = {}
    try:
        for ws in book.worksheets:
            rows = ws.iter_rows(values_only=True)
            header = next(rows, None)
            cols = [str(c) if c is not None else f"Unnamed: {i}" for i, c in enumerate(header or [])]
            nulls = [0] * len(cols)
            n = 0
            for values in rows:
                if not values or all(v is None or v == "" for v in values):
                    continue
                n += 1
                for i in range(len(cols)):
                    if i >= len(values) or values[i] is None or values[i] == "":
                        nulls[i] += 1
            miss = {c: round(nulls[i] / n, 4) for i, c in enumerate(cols) if n and nulls[i]}
            sheets[str(ws.title)] = {"rows": n, "cols": cols, "null_rate": miss}
    finally:
        book.close()
    total = sum(s["rows"] for s in sheets.values())
    return {"sheets": sheets, "total_rows": total, "n_sheets": len(sheets), "read_mode": "streaming"}


def _profile_excel(path: str) -> dict:
    """读全部 sheet（sheet_name=None），逐张记录。绝不默认只读首表。"""
    if path.lower().endswith(".xlsx") and os.path.getsize(path) > BIG_EXCEL_BYTES:
        try:
            return _profile_excel_streaming(path)
        except Exception:
            pass  # 只读模式不认的文件再按普通方式读
    try:
        all_sheets = pd.read_excel(path, sheet_name=None)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    sheets = {str(name): _profile_frame(df) for name, df in all_sheets.items()}
    total = sum(s["rows"] for s in sheets.values())
    return {"sheets": sheets, "total_rows": total, "n_sheets": len(sheets)}


IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".dcm")
IMAGE_SAMPLE = 40       # 抽样读图片尺寸的张数（只读文件头）
UNPROFILED_LIST_CAP = 200


def _profile_images(datadir: str) -> dict:
    """图片数据集建档：每个含图片的目录有多少张、按子目录分类的类别分布、抽样尺寸、标注文件。

    只统计和读文件头，不解码像素；几万张图也只是一次目录遍历。
    """
    per_dir: dict[str, dict] = {}
    labels = {"yolo_txt": 0, "voc_xml": 0, "coco_json": []}
    samples: list[str] = []
    for root, dirs, names in os.walk(datadir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not d.endswith("_media")]
        rel = os.path.relpath(root, datadir).replace(os.sep, "/")
        rel = "" if rel == "." else rel
        for name in names:
            low = name.lower()
            if low.endswith(IMAGE_SUFFIXES) and not name.startswith("."):
                entry = per_dir.setdefault(rel, {"n_images": 0, "exts": {}})
                entry["n_images"] += 1
                ext = os.path.splitext(low)[1]
                entry["exts"][ext] = entry["exts"].get(ext, 0) + 1
                if len(samples) < IMAGE_SAMPLE * 50:
                    samples.append(os.path.join(root, name))
            elif low.endswith(".txt") and os.path.basename(root).lower() in ("labels", "label", "annotations"):
                labels["yolo_txt"] += 1
            elif low.endswith(".xml"):
                labels["voc_xml"] += 1
            elif low.endswith(".json") and ("annotation" in low or low.startswith("instances")):
                labels["coco_json"].append(f"{rel}/{name}".lstrip("/"))
    # 只有顶层零星几张图（题面插图、示意图）不算数据集
    total = sum(v["n_images"] for v in per_dir.values())
    if total < 20:
        return {}
    classes: dict[str, dict] = {}
    for rel, entry in per_dir.items():
        parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
        if rel:
            classes.setdefault(parent, {})[rel.rsplit("/", 1)[-1]] = entry["n_images"]
    class_sets = {parent: kids for parent, kids in classes.items() if len(kids) >= 2}
    step = max(1, len(samples) // IMAGE_SAMPLE)
    sizes: dict[str, int] = {}
    modes: dict[str, int] = {}
    unreadable = 0
    try:
        from PIL import Image
        for path in samples[::step][:IMAGE_SAMPLE]:
            try:
                with Image.open(path) as img:
                    key = f"{img.size[0]}x{img.size[1]}"
                    sizes[key] = sizes.get(key, 0) + 1
                    modes[img.mode] = modes.get(img.mode, 0) + 1
            except Exception:
                unreadable += 1
    except ImportError:
        pass
    dirs_sorted = sorted(per_dir.items(), key=lambda kv: -kv[1]["n_images"])
    return {
        "n_images": total,
        "dirs": {rel or ".": v for rel, v in dirs_sorted[:60]},
        "n_dirs": len(per_dir),
        "class_layouts": {parent or ".": kids for parent, kids in list(class_sets.items())[:10]},
        "sample_sizes": dict(sorted(sizes.items(), key=lambda kv: -kv[1])[:8]),
        "sample_modes": modes,
        "sample_unreadable": unreadable,
        "annotations": {"yolo_txt": labels["yolo_txt"], "voc_xml": labels["voc_xml"],
                        "coco_json": labels["coco_json"][:10]},
    }


_UNPROFILED_SUFFIXES = (".txt", ".dat", ".mat", ".json", ".tsv", ".xlsm", ".parquet", ".npy", ".npz",
                        ".h5", ".hdf5", ".nc", ".sav", ".dta", ".shp", ".geojson", ".tif", ".tiff")


def _data_files(datadir: str, suffixes) -> list[str]:
    """datadir 下（含子目录）指定后缀的文件；跳过点开头的目录/文件、docx 的 _media 目录和系统提取结果。"""
    found = []
    for root, dirs, names in os.walk(datadir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not d.endswith("_media")]
        for name in names:
            low = name.lower()
            if name.startswith(".") or not low.endswith(tuple(suffixes)):
                continue
            stem = os.path.splitext(name)[0]
            if stem.endswith(("_extracted", "_textlayer", "_doc_extracted", "_paged")) or stem.endswith("_extracted_check"):
                continue
            found.append(os.path.join(root, name))
    return found


def _computer_places() -> list:
    """电脑访问开着时用户电脑上的数据位置（[{path, kind}]）。跑步骤时从环境变量 MH_COMPUTER_ACCESS 读；
    后台另起进程跑检查时读工作区的 .mh/computer_access.json。只用来找数据，不放宽任何写入。"""
    raw = os.environ.get("MH_COMPUTER_ACCESS") or ""
    if not raw:
        try:
            with open(os.path.join(".mh", "computer_access.json"), encoding="utf-8") as handle:
                raw = handle.read()
        except OSError:
            return []
    try:
        policy = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(policy, dict) or policy.get("enabled") is not True:
        return []
    return [p for p in policy.get("places") or []
            if isinstance(p, dict) and isinstance(p.get("path"), str) and p.get("kind") in ("dir", "file")]


def _print_images(where: str, images: dict) -> None:
    print(f"[data_profile] 图片数据集{where}：共 {images['n_images']} 张，分布在 {images['n_dirs']} 个目录；"
          + ("按子目录分类：" + "；".join(f"{p}→{len(k)} 类" for p, k in images["class_layouts"].items())
             if images["class_layouts"] else "未见按子目录分类的结构")
          + (f"；抽样尺寸 {', '.join(list(images['sample_sizes'])[:3])}" if images["sample_sizes"] else ""))
    ann = images["annotations"]
    if ann["yolo_txt"] or ann["voc_xml"] or ann["coco_json"]:
        print(f"[data_profile] 标注文件：YOLO txt {ann['yolo_txt']} 个，VOC xml {ann['voc_xml']} 个，"
              f"COCO json {len(ann['coco_json'])} 个")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datadir", default=None,
                    help="默认 user_data；没给时电脑访问的数据位置也一起建档")
    ap.add_argument("--out", default="DATA_PROFILE.json")
    args = ap.parse_args()
    if args.datadir:
        datadir = args.datadir
    else:
        # 自动探测 data/ 与 user_data/：优先选有数据文件的目录，避免 mma init(data/) 与旧 Skill(user_data/) 口径割裂
        has_data = os.path.isdir("data") and any(os.scandir("data"))
        has_ud = os.path.isdir("user_data") and any(os.scandir("user_data"))
        if has_data and not has_ud:
            datadir = "data"
        elif has_ud:
            datadir = "user_data"
        elif os.path.isdir("data"):
            datadir = "data"
        else:
            datadir = "user_data"
    places = [] if args.datadir else _computer_places()
    if not args.datadir and datadir == "user_data" and os.path.isdir("data") and any(os.scandir("data")):
        places = [{"path": "data", "kind": "dir"}] + places

    # ⛔ 递归找：附件常放在子目录（压缩包解压、"数据/附件1.xlsx"），旧写法只看顶层，
    #    附件全在子目录时报"纯建模题"，下游就被引导去"自行构造参数"。
    keyed = [(os.path.relpath(f, datadir).replace(os.sep, "/"), f)
             for f in sorted(_data_files(datadir, (".csv", ".xlsx", ".xls")))]
    user_images = _profile_images(datadir) if os.path.isdir(datadir) else {}
    image_exts = (".tif", ".tiff") if user_images else ()
    unprofiled_all = sorted(os.path.relpath(f, datadir).replace(os.sep, "/")
                            for f in _data_files(datadir, _UNPROFILED_SUFFIXES)
                            if not f.lower().endswith(image_exts))
    images_by_place: dict = {}
    for place in places:
        root = place["path"]
        if place["kind"] == "file":
            if root.lower().endswith((".csv", ".xlsx", ".xls")):
                keyed.append((root, root))
            elif root.lower().endswith(_UNPROFILED_SUFFIXES):
                unprofiled_all.append(root)
            continue
        prefix = root.rstrip("/") + "/"
        keyed += [(prefix + os.path.relpath(f, root).replace(os.sep, "/"), f)
                  for f in sorted(_data_files(root, (".csv", ".xlsx", ".xls")))]
        place_images = _profile_images(root)
        if place_images:
            images_by_place[root] = place_images
        skip = (".tif", ".tiff") if place_images else ()
        unprofiled_all += sorted(prefix + os.path.relpath(f, root).replace(os.sep, "/")
                                 for f in _data_files(root, _UNPROFILED_SUFFIXES) if not f.lower().endswith(skip))
    images = user_images or (max(images_by_place.values(), key=lambda v: v["n_images"]) if images_by_place else {})
    n_images = user_images.get("n_images", 0) + sum(v["n_images"] for v in images_by_place.values())
    # 图像/传感器数据集可能有上万个文件：台账只留前 200 个名字和总数，防 JSON 和上下文被撑爆
    unprofiled = unprofiled_all[:UNPROFILED_LIST_CAP]
    if places:
        print("[data_profile] 电脑上的数据位置一起建档（就地读取；DATA_PROFILE.json 里这些文件的键是完整路径）："
              + "、".join(p["path"] for p in places))
    if user_images:
        _print_images("（user_data）" if images_by_place else "", user_images)
    for root, place_images in images_by_place.items():
        _print_images(f"（{root}）", place_images)
    if not keyed:
        if unprofiled or images:
            if unprofiled:
                print(f"[data_profile] {'数据' if places else datadir + '/ 下'}没有 csv/xlsx/xls，但有未建档的疑似数据文件："
                      + "、".join(unprofiled[:12]) + ("…" if len(unprofiled_all) > 12 else "")
                      + "。这不是纯建模题：读这些文件前先确认格式与字段含义。")
            if images:
                print("[data_profile] 有图片数据集，这不是纯建模题：先确认训练/测试划分、类别与标注格式。")
        else:
            where = f"{datadir}/ 和电脑上的数据位置里都" if places else f"{datadir}/ 下"
            print(f"[data_profile] {where}无 csv/xlsx/xls，无需建档（纯建模题）")
        # 仍写一份空档，让下游"有没有数据"这件事也有据可查
        empty = {"_meta": {"n_files": 0, "unprofiled": unprofiled, "n_unprofiled": len(unprofiled_all),
                           "n_images": n_images}, "files": {}}
        if places:
            empty["_meta"]["places"] = [p["path"] for p in places]
        if images:
            empty["images"] = images
        if images_by_place:
            empty["images_by_place"] = images_by_place
        json.dump(empty, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        return 0

    profile, n_err = {}, 0
    # 键：user_data 里的用相对 datadir 的路径（不同子目录的同名文件不能互相覆盖，顶层文件仍是文件名本身）；
    # 电脑上数据位置里的用完整路径
    for base, f in keyed:
        try:
            info = _profile_csv(f) if f.lower().endswith(".csv") else _profile_excel(f)
            info["sha256"] = _sha256(f)
            info["bytes"] = os.path.getsize(f)
        except Exception as e:
            info = {"error": f"{type(e).__name__}: {e}"}
        if "error" in info:
            n_err += 1
        profile[base] = info

    out = {"_meta": {"n_files": len(keyed), "n_error": n_err, "unprofiled": unprofiled,
                     "n_unprofiled": len(unprofiled_all), "n_images": n_images},
           "files": profile}
    if places:
        out["_meta"]["places"] = [p["path"] for p in places]
    if images:
        out["images"] = images
    if images_by_place:
        out["images_by_place"] = images_by_place
    if unprofiled:
        print("[data_profile] 另有未建档的疑似数据文件（格式不在 csv/xlsx/xls 内）："
              + "、".join(unprofiled[:12]) + ("…" if len(unprofiled_all) > 12 else ""))
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # 只 print 人看的摘要，完整结构在 JSON 里
    print(f"[data_profile] 已建档 {len(keyed)} 个数据文件 → {args.out}")
    for base, info in profile.items():
        if "error" in info:
            print(f"  ✗ {base}: 读取失败 {info['error']}")
            continue
        sheet_desc = ", ".join(f"{n}({s['rows']}行)" for n, s in info["sheets"].items())
        tag = "" if info["n_sheets"] == 1 else f"{info['n_sheets']} sheet · "
        print(f"  ✓ {base}: {tag}共 {info['total_rows']} 行 [{sheet_desc}]")
    if n_err == len(keyed):
        print("❌ 所有数据文件都读取失败——请先解决编码/格式问题再继续。")
        return 1
    if n_err:
        print(f"⚠ {n_err} 个文件读取失败，其余已建档；确认失败文件是否建模必需。")
    print("→ 后续所有'该有多少行/几张 sheet'的核对，一律读 DATA_PROFILE.json，勿凭记忆。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
