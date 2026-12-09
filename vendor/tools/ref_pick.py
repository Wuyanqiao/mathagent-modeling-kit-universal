"""从参考图库里给这张 AI 示意图挑一张构图参考（11-16，美赛和学术论文的 AI 示意图都用）。

用户 11-16 看了美赛三篇的 AI 图说“很像，很容易看出来是我们软件做出来的”，要求“参考图打散”，并且“能不能就是他自己去决定
画什么图……自己去画廊里面挑合适的呢”。以前每种构图固定配一张顶刊参考图（tools/figure_refs 里 7 张），选到粗环、色带就一定是
同一张。现在写规格的 AI 先用这个脚本从参考图库（随软件装在本机的几千张顶会论文主图，CC BY 4.0）里抽几张候选，看过后挑排法
最合这张图的一张；gpt_image 发图时附上它，只借构图骨架，颜色、画风、内容照本篇。

候选怎么抽：按本篇种子（工作区文件夹名的 cksum，和版式风格同一个数）+ 这张图的名字 + 第几轮，从合适的类别里抽 6 张；
本篇已经用过的参考图不再出现。不同论文种子不同，抽到的也不同。

  python _utils/ref_pick.py candidates <图名> --kind architecture|method [--shape wide|square] [--round N]
      → 拼一张编号小图 _mcm_ai/ref_cands/<图名>_r<N>.png，打印 REF_SHEET 那一行和 6 行 CAND <编号> <图号> <会议 年份> <类别> <宽x高>
  python _utils/ref_pick.py use <图名> <图号>
      → 把这张拷成 _mcm_ai/refs/<图号>.png，旁边写 <图号>.json（出处、许可、sha256、像素尺寸），打印 REF_READY 那一行
图库在哪：后端写的环境变量 MODEX_REF_PACK；不在、目录文件 index.json 读不了就打印 REF_PACK_MISSING、退出码 3，这张图不写
layout_ref（工具照旧按构图带固定的那张，或只用文字）。候选小图拼不出来、use 的那张大图读不了打印 REF_NONE、退出码 3
（use 时可以换 CAND 里另一张，或者不写 layout_ref）。同一张参考图本篇只给一张图用：use 别的图用过的那张退回（退出码 2）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACK_ENV = "MODEX_REF_PACK"
OUT_DIR = Path("_mcm_ai")
CAND_DIR = OUT_DIR / "ref_cands"
REFS_DIR = OUT_DIR / "refs"
LEDGERS = (OUT_DIR / "AI_IMAGE_LEDGER.jsonl", Path(".mh") / "ai_figures" / "AI_IMAGE_LEDGER.jsonl")
PER_ROUND = 6
MAX_ROUND = 3
# 图的种类 → 参考图库里合适的类别（总览图偏“开篇主图”，流程/原理图偏“方法流程”“模型结构”）
FITS = {
    "architecture": ("开篇主图", "系统框架", "概念示意"),
    "method": ("方法流程", "模型结构", "系统框架", "概念示意"),
}
# 画幅：环形构图是方图，其余 3:2；太扁、太窄的参考图套不上
SHAPES = {"wide": (1.15, 2.6), "square": (0.75, 1.35)}
_ID = re.compile(r"^[a-z0-9](?:[a-z0-9-]|[.](?![.])){1,46}[a-z0-9]$")       # 和 ref_gallery._ID 一样
_FIG = re.compile(r"^fig_[A-Za-z0-9_]{1,60}$")
LICENSE = "CC BY 4.0"


def _crc_table() -> list:
    table = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
        table.append(c)
    return table


_CRC = _crc_table()


def posix_cksum(data: bytes) -> int:
    """POSIX cksum（和规程 token 块里 printf '%s' "$WFID" | cksum 同一个数）。"""
    crc = 0
    for byte in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC[((crc >> 24) ^ byte) & 0xFF]
    n = len(data)
    while n:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC[((crc >> 24) ^ (n & 0xFF)) & 0xFF]
        n >>= 8
    return (~crc) & 0xFFFFFFFF


def paper_seed() -> int:
    return posix_cksum(Path.cwd().name.encode("utf-8"))


def pack_dir() -> Path | None:
    named = os.environ.get(PACK_ENV, "").strip()
    if not named:
        return None
    root = Path(named)
    try:
        return root if (root / "index.json").is_file() else None
    except OSError:
        return None


def load_items(root: Path) -> list:
    data = json.loads((root / "index.json").read_text(encoding="utf-8"))
    items = data.get("items") if isinstance(data, dict) else None
    return [i for i in (items if isinstance(items, list) else [])
            if isinstance(i, dict) and isinstance(i.get("id"), str) and _ID.fullmatch(i["id"])]


def _items_or_none(root: Path):
    """参考图库的目录：读不了（index.json 坏了、不是图库的格式）打印 REF_PACK_MISSING、返回 None（11-16 复查：以前报错退出 1，
    规程只认得 REF_PACK_MISSING / REF_NONE）。"""
    try:
        return load_items(root)
    except (OSError, ValueError) as exc:
        print(f"REF_PACK_MISSING 参考图库的目录文件读不了（index.json：{type(exc).__name__}）：这张图不写 layout_ref，照常往下")
        return None


def used_by() -> dict:
    """本篇已经用过的参考图 → 给哪几张图用的：拷进 _mcm_ai/refs/ 的看出处登记里的 figure，两本账本里记过的看那一行的 spec_id。"""
    owners = {}
    if REFS_DIR.is_dir():
        for path in REFS_DIR.glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                record = None
            figure = record.get("figure") if isinstance(record, dict) else None
            owners.setdefault(path.stem, set()).add(str(figure or "?"))
    for ledger in LEDGERS:
        try:
            lines = ledger.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                row = json.loads(line)
                ref = row.get("ref")
            except (ValueError, AttributeError):
                continue
            if isinstance(ref, dict) and ref.get("id"):
                owners.setdefault(str(ref["id"]), set()).add(str(row.get("spec_id") or "?"))
    return owners


def used_ids() -> set:
    """本篇已经用过的参考图：拷进 _mcm_ai/refs/ 的，加上两本账本里记过的。"""
    return set(used_by())


_QUERY_SYNONYMS = (
    ("graph", "gnn", "network", "topology", "图论", "网络", "拓扑"),
    ("agent", "multi-agent", "llm", "planning", "智能体", "多智能体", "协同"),
    ("pde", "physics", "multiphysics", "simulation", "dynamics", "物理", "微分方程", "仿真", "动力学"),
    ("optimization", "combinatorial", "routing", "schedule", "pareto", "优化", "调度", "路径", "规划"),
    ("timeseries", "temporal", "forecast", "prediction", "sequence", "时序", "预测", "序列"),
    ("vision", "image", "video", "multimodal", "detection", "图像", "视觉", "多模态", "检测"),
    ("diffusion", "generative", "synthesis", "生成", "扩散"),
    ("reinforcement", "policy", "control", "reward", "强化学习", "控制", "决策"),
    ("medical", "bio", "cancer", "protein", "molecule", "brain", "eeg", "医学", "生物", "分子", "医疗"),
    ("climate", "energy", "environment", "spatial", "geo", "气候", "能源", "环境", "空间"),
    ("compare", "benchmark", "evaluation", "ablation", "对比", "评测", "消融"),
)

_QUERY_SYN_MAP = {}
for _g in _QUERY_SYNONYMS:
    _s = {x.lower() for x in _g}
    for _tok in _s:
        _QUERY_SYN_MAP.setdefault(_tok, set()).update(_s)


def _score_ref_item(item: dict, query: str, layout: str) -> float:
    score = 0.0
    lay_q = (layout or "").strip().lower()
    item_lay = str(item.get("layout") or "").strip().lower()
    if lay_q:
        if item_lay == lay_q:
            score += 8.0
        elif lay_q in item_lay:
            score += 4.5
    q = (query or "").strip().lower()
    if q:
        toks = [t for t in re.split(r"[\s,，、;/|+]+", q) if t]
        syns = set()
        for t in toks:
            if t in _QUERY_SYN_MAP:
                syns.update(_QUERY_SYN_MAP[t])
            else:
                for k, v in _QUERY_SYN_MAP.items():
                    if len(k) >= 2 and (k in t or t in k):
                        syns.update(v)
        syns.difference_update(toks)
        hay_title = str(item.get("title") or "").lower()
        hay_meta = f"{item.get('fit', '')} {item_lay} {item.get('venue', '')}".lower()
        for t in toks:
            if t in hay_title:
                score += 3.0
            if t in hay_meta:
                score += 1.5
        for s in syns:
            if s in hay_title:
                score += 1.4
            if s in hay_meta:
                score += 0.6
    tier = str(item.get("tier") or "")
    if tier in ("口头报告", "亮点论文"):
        score += 1.2
    return score


def pick(
    items: list,
    fig: str,
    kind: str,
    shape: str,
    rnd: int,
    seed: int,
    used: set,
    query: str = "",
    layout: str = "",
) -> list:
    lo, hi = SHAPES[shape]
    pool = [i for i in items if i.get("fit") in FITS[kind] and i["id"] not in used
            and isinstance(i.get("w"), int) and isinstance(i.get("h"), int) and i["h"] > 0 and lo <= i["w"] / i["h"] <= hi]
    if not pool:
        return []
    has_filter = bool((query or "").strip() or (layout or "").strip())
    if has_filter:
        scored = [(_score_ref_item(i, query, layout), i) for i in pool]
        scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        # Keep top relevant pool (at least 30 or enough for requested round), then seed-shuffle inside it
        # so relevance is high while retaining per-workspace anti-fingerprint diversity.
        matched = [i for sc, i in scored if sc > 1.2]
        top_n = max(30, rnd * PER_ROUND)
        subpool = matched[:top_n] if len(matched) >= PER_ROUND else [i for _, i in scored[:top_n]]
        order = random.Random(int(hashlib.sha256(f"ref-pick|{seed}|{fig}|{kind}|{shape}|{query}|{layout}".encode()).hexdigest(), 16))
        order.shuffle(subpool)
        start = (rnd - 1) * PER_ROUND
        return subpool[start:start + PER_ROUND]
    pool.sort(key=lambda i: i["id"])
    order = random.Random(int(hashlib.sha256(f"ref-pick|{seed}|{fig}|{kind}|{shape}".encode()).hexdigest(), 16))
    order.shuffle(pool)
    start = (rnd - 1) * PER_ROUND
    return pool[start:start + PER_ROUND]


def contact_sheet(root: Path, chosen: list, out: Path) -> None:
    """6 张小图拼成 3×2 的编号小图（一次 Read 就能看完）。"""
    from PIL import Image, ImageDraw
    tile_w, tile_h, pad, cols = 440, 300, 16, 3
    rows = (len(chosen) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tile_w + pad) + pad, rows * (tile_h + pad) + pad), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for n, item in enumerate(chosen):
        x, y = pad + (n % cols) * (tile_w + pad), pad + (n // cols) * (tile_h + pad)
        draw.rectangle([x - 1, y - 1, x + tile_w, y + tile_h], outline=(200, 200, 200))
        try:
            with Image.open(root / "thumb" / f"{item['id']}.webp") as im:
                im = im.convert("RGB")
                im.thumbnail((tile_w - 8, tile_h - 30))
                sheet.paste(im, (x + (tile_w - im.width) // 2, y + 26 + (tile_h - 30 - im.height) // 2))
        except OSError:
            draw.text((x + 40, y + 120), "(missing)", fill=(160, 160, 160))
        draw.rectangle([x, y, x + 26, y + 20], fill=(30, 30, 30))
        draw.text((x + 9, y + 4), str(n + 1), fill=(255, 255, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, "PNG", optimize=True)


def cmd_candidates(args) -> int:
    root = pack_dir()
    if root is None:
        print("REF_PACK_MISSING 没找到参考图库（MODEX_REF_PACK 没设或不对）：这张图不写 layout_ref，照常往下")
        return 3
    if not 1 <= args.round <= MAX_ROUND:
        print(f"❌ --round 只能是 1–{MAX_ROUND}：三轮都没有合适的就不用参考图")
        return 2
    items = _items_or_none(root)
    if items is None:
        return 3
    chosen = pick(
        items, args.fig, args.kind, args.shape, args.round, paper_seed(), used_ids(),
        query=getattr(args, "query", "") or "",
        layout=getattr(args, "layout", "") or "",
    )
    if not chosen:
        print("REF_NONE 这一类里没有还没用过的参考图了：这张图不写 layout_ref，照常往下")
        return 3
    sheet = CAND_DIR / f"{args.fig}_r{args.round}.png"
    try:
        contact_sheet(root, chosen, sheet)
    except Exception as exc:          # noqa: BLE001 - 拼不出来不挡流程：这张图不用参考图
        print(f"REF_NONE 候选小图拼不出来（{type(exc).__name__}）：这张图不写 layout_ref，照常往下")
        return 3
    # 第 3 轮是最后一轮（11-16 复查：以前照样说“--round 4”，照做会报错退出 2）
    more = (f"都不合适就 --round {args.round + 1}" if args.round < MAX_ROUND
            else "这是最后一轮：都不合适就不用参考图，这张图不写 layout_ref，照常往下")
    print(f"REF_SHEET {sheet.as_posix()}  （用 Read 看这张编号小图，按排法挑一张；{more}）")
    for n, item in enumerate(chosen, 1):
        lay = f" layout={item['layout']}" if item.get("layout") else ""
        title_short = str(item.get("title") or "")[:55]
        print(f"CAND {n} {item['id']} {item.get('venue', '')} {item.get('year', '')} {item.get('fit', '')} "
              f"{item['w']}x{item['h']}{lay} | {title_short}")
    return 0


def cmd_use(args) -> int:
    root = pack_dir()
    if root is None:
        print("REF_PACK_MISSING 没找到参考图库：这张图不写 layout_ref，照常往下")
        return 3
    if not _ID.fullmatch(args.id):
        print("❌ 图号不对：照 CAND 那一行抄")
        return 2
    items = _items_or_none(root)
    if items is None:
        return 3
    item = next((i for i in items if i["id"] == args.id), None)
    if item is None:
        print("❌ 参考图库里没有这个图号：照 CAND 那一行抄")
        return 2
    # 同一张参考图本篇只给一张图用（11-16 复查：以前不查，抄了别的图那一轮的图号，两张图借同一个骨架）；同一张图重挑同一张照旧
    others = sorted(used_by().get(args.id, set()) - {args.fig})
    if others:
        print(f"❌ 这张参考图本篇已经给 {'、'.join(others)} 用过了：同一张不给两张图用，换 CAND 里另一张（都不合适就再抽一轮）")
        return 2
    png = REFS_DIR / f"{args.id}.png"
    part = REFS_DIR / f".{args.id}.png.part"
    try:
        from PIL import Image
        with Image.open(root / "view" / f"{args.id}.webp") as im:
            picture = im.convert("RGB")
        REFS_DIR.mkdir(parents=True, exist_ok=True)
        picture.save(part, "PNG", optimize=True)
        os.replace(part, png)
    except Exception as exc:          # noqa: BLE001 - 大图缺了、坏了：不挡流程，换一张或不用参考图（11-16 复查：以前报错退出 1）
        try:
            part.unlink()
        except OSError:
            pass
        print(f"REF_NONE 这张参考图的大图读不了（{type(exc).__name__}）：换 CAND 里另一张再跑 use；不换就这张图不写 "
              "layout_ref，照常往下")
        return 3
    authors = ", ".join(str(a) for a in (item.get("authors") or [])[:3]) + (" et al." if item.get("more_authors") else "")
    credit = (f"{authors}. {item.get('title', '')}. {item.get('venue', '')} {item.get('year', '')}, main figure, "
              f"{item.get('paper', '')}. Licensed under {LICENSE} (https://creativecommons.org/licenses/by/4.0/). "
              "Used only as a layout reference; nothing is reproduced.")
    record = {"id": args.id, "figure": args.fig, "file": png.name, "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
              "size": list(picture.size), "license": LICENSE, "credit": credit[:600], "fit": item.get("fit", ""),
              "title": item.get("title", ""), "venue": item.get("venue", ""), "year": item.get("year", ""),
              "paper": item.get("paper", "")}
    (REFS_DIR / f"{args.id}.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"REF_READY {png.as_posix()}  规格里写 \"layout_ref\": {{\"id\": \"{args.id}\", \"borrow\": "
          "\"<英文一句：借它哪种排法>\"}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="从参考图库给 AI 示意图挑一张构图参考")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cand = sub.add_parser("candidates")
    cand.add_argument("fig")
    cand.add_argument("--kind", choices=sorted(FITS), required=True)
    cand.add_argument("--shape", choices=sorted(SHAPES), default="wide")
    cand.add_argument("--round", type=int, default=1)
    cand.add_argument("--query", default="", help="语义关键词（匹配论文 title / 领域同义词，从 Top-30 相关池中去重抽样）")
    cand.add_argument("--layout", default="", help="可选拓扑骨架偏好，如 twin_streams / flow_drilldown / stage_columns / parallel_lanes")
    use = sub.add_parser("use")
    use.add_argument("fig")
    use.add_argument("id")
    args = parser.parse_args(argv)
    if not _FIG.fullmatch(args.fig):
        print("❌ 图名写清单里的图名，例如 fig_flow_q2")
        return 2
    return cmd_candidates(args) if args.cmd == "candidates" else cmd_use(args)


if __name__ == "__main__":
    sys.exit(main())
