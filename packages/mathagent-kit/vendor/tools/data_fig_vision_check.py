#!/usr/bin/env python3
"""数据图视觉自检 — 调 vision LLM 检查 matplotlib 数据图（柱状/折线/散点/热力/箱线等）
是否有坐标轴标签截断、图例压数据、刻度重叠等【影响阅读的硬伤】。

⛔ 与 tikz_vision_check.py（查流程/架构图布局）的区别：数据图关心的是坐标系可读性
   （轴标签/刻度/图例/子图挤压），而非节点连线布局。PROMPT 专为数据图定制，且刻意
   宽容——只报明确影响阅读的硬伤，不挑审美、不对 Sankey/3D/热力图等非常规图型苛求，
   把误报压到最低（数据图形态千奇百怪，误报会白烧额度、逼出无谓的重跑）。

用法:
  python _utils/data_fig_vision_check.py <image.png> [--source fig.pdf]
  python _utils/data_fig_vision_check.py <image.png> --ai-figure-spec SPEC.json [--report OUT.json]
      美赛 AI 生图核对：看图模型逐字转写 → 与图规格 strings 确定性比对（缺字/多字/写坏字/
      数值坐标轴/AI 感渲染）。看图模型不可用时可加 --transcription T.json，用执行模型亲眼
      看图抄下的文字走同一套比对。

环境变量（按优先级）:
  EDITOR_AI_API_KEY + EDITOR_AI_BASE_URL  (editor_ai 配置)
  OPENAI_API_KEY + OPENAI_BASE_URL        (reviewer 配置)

退出码（三个看图脚本一致，判定与记账在 vision_ledger.py）:
  0 = 通过（明确回答 PASS 且没有列出问题）
  1 = 有问题（输出具体问题描述，skill 端据此修复重画）
  2 = 没审成：未配置视觉模型、转换/读图失败、调用失败、空回复或看不懂的回复、同一版本已看满次数。
      记为“视觉审查未完成”，绝不当作通过；不要为此改图或反复手动重试。
同一版图（按文件内容）审过就沿用上次结论、不再付费；传 --source 原图.pdf 时按原图记账。
"""
from __future__ import annotations

import base64
import http.client
import json
import os
import re
import ssl
import unicodedata
from trusted_gateway_config import verified_tls_context
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

# 打包运行时是嵌入版 Python（带 ._pth），不会把脚本所在目录放进导入路径：
# 同目录的 vision_ledger 要自己加上，否则每张图都会被记成"没审成"。
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

# 长任务里网关/网络偶发 502、超时、断连很常见。旧逻辑一次失败就退出 2，
# 这张图的视觉审查从此跳过，还被误报成"未配置视觉模型"。
_TRANSIENT_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529})
_RETRY_DELAYS = (4, 12)        # 最多 3 次尝试
_REQUEST_TIMEOUT = 90          # 非流式回复要等整段生成完，60 秒对慢视觉模型偏紧
_TOTAL_BUDGET = 200            # 远小于调用它的 Bash 工具时限，重试不会把整个 bash 块拖超时
# A vision check is a quick look at one figure.  At a reasoning model's default
# (high) effort it can think for minutes and outrun the timeout above (measured on
# Opus 5: >120 s and cut by the provider, versus 15 s at low effort with the same
# findings).  A provider that does not take the field refuses it with 400 before
# generating anything; _call_with_retry then asks once more without it.
_REASONING_EFFORT = "low"
_effort_refused = False


class VisionHTTPError(Exception):
    def __init__(self, status: int, body: str, retry_after: str = ""):
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.status, self.body, self.retry_after = status, body, retry_after


class VisionUnavailable(Exception):
    def __init__(self, error: Exception, attempts: int):
        super().__init__(f"{error}（共尝试 {attempts} 次）")
        self.error, self.attempts = error, attempts


def _retry_safe(exc: Exception, account_mode: bool) -> bool:
    """Key mode retries transient failures of this cheap, read-only check.

    Account mode never replays a POST whose dispatch is unknown: the local
    proxy already retried every provably undispatched attempt, so only a
    refused connection or an explicit not-dispatched / rate-limit rejection
    may be sent again there.
    """
    if isinstance(exc, ConnectionRefusedError):
        return True
    if isinstance(exc, VisionHTTPError):
        if account_mode:
            return exc.status == 429 or "not_dispatched" in exc.body
        return exc.status in _TRANSIENT_STATUS
    if account_mode:
        return False
    # socket timeout / reset / TLS hiccup / truncated body
    return isinstance(exc, (OSError, http.client.HTTPException))


def _call_with_retry(api_base: str, api_key: str, model: str, image_b64: str, mime: str,
                     deadline: float, prompt: str | None = None) -> str:
    global _effort_refused
    account_mode = "MODEX_ACCOUNT_DIRECT" in os.environ
    attempts = 0
    while True:
        attempts += 1
        try:
            if prompt is None:
                return _call_vision(api_base, api_key, model, image_b64, mime, timeout=_REQUEST_TIMEOUT)
            return _call_vision(api_base, api_key, model, image_b64, mime, timeout=_REQUEST_TIMEOUT,
                                prompt=prompt)
        except Exception as exc:
            if (not _effort_refused and isinstance(exc, VisionHTTPError) and exc.status == 400
                    and "reasoning" in exc.body.lower()):
                # Refused before any generation: this provider does not take the field.
                _effort_refused = True
                attempts -= 1
                continue
            if attempts > len(_RETRY_DELAYS) or not _retry_safe(exc, account_mode):
                raise VisionUnavailable(exc, attempts) from exc
            delay = _RETRY_DELAYS[attempts - 1]
            retry_after = getattr(exc, "retry_after", "")
            if retry_after.isdigit():
                delay = max(delay, min(int(retry_after), 60))
            if time.monotonic() + delay + _REQUEST_TIMEOUT > deadline:
                raise VisionUnavailable(exc, attempts) from exc
            print(f"Vision API 暂时失败（第 {attempts} 次）：{exc}；{delay} 秒后自动重试",
                  file=sys.stderr, flush=True)
            time.sleep(delay)


PROMPT = (
    "这是一张学术论文里的【数据图】（柱状图/折线图/散点图/热力图/箱线图/子图组合等，由 "
    "matplotlib/seaborn 生成）。请只检查【明确影响阅读的硬伤】，不要挑审美，也不要对 "
    "Sankey/3D/网络图/自定义布局等非常规图型苛求。逐项核对：\n"
    "1. 坐标轴标签、刻度数字是否被截断、超出画布、或被裁掉一半？\n"
    "2. 图例（legend）是否压住了数据（曲线/柱子/散点）、panel 编号、短注释或统计框，"
    "或者跑到画布外被截断？即使角落没有数据点，盖住文字也算硬伤。\n"
    "3. x/y 轴刻度标签是否互相重叠、叠成一团看不清（尤其长文字或日期）？\n"
    "4. 多子图之间是否严重挤压、子图标题与相邻子图内容重叠？\n"
    "5. 数据在灰度打印下是否完全无法区分（多条同色系曲线且无不同线型/marker）？\n"
    "6. 任意数字、短注释或阈值标签是否被曲线、边框、柱子边缘穿过，或压在数据点上而难以辨认？"
    "不透明白底若盖住了曲线/数据也算遮挡，不能当作已经修好。\n"
    "7. 文字（尤其柱顶数字、容差带标签、浅色系列旁的注释）与其实际背景是否对比不足，"
    "看起来发白、融入色块或无法稳定辨认？白字放在深色块上不算问题。\n"
    "8. inset/局部放大图、统计框、图例是否在同一 panel 叠成多层，遮住主图关键数据、刻度，"
    "或跨到相邻 panel？顶部/右侧边际分布若压在主图上也算硬伤。\n"
    "9. 对数轴的次刻度是否密集到连成黑色梳齿，或双 y 轴两侧刻度/标签挤成一团？"
    "普通且可分辨的刻度密度不算问题。\n"
    "10. panel 编号是否压在坐标轴脊线/图例上；柱顶值、容差值或底部 callout 是否挤在边界而互相覆盖？\n"
    "11. 是否是空图、纯白图、或明显的渲染异常（大片乱码/黑块/报错文字）？\n\n"
    "⛔ 判定从宽：只要图能正常读懂、上述硬伤都没有，就判通过。轻微留白、配色偏好、"
    "一般刻度密度等【不影响读懂】的都不算问题；但已经形成黑梳子、文字互盖或关键数据被遮住时"
    "必须报出。不确定算不算硬伤时，一律判通过。\n\n"
    "如果没有上述硬伤，第一行只回答一个词：PASS\n"
    "如果确有硬伤，逐条列出，每条以 ISSUE 开头，给出具体位置和该怎么改：\n"
    "ISSUE 1: [位置] [问题描述] [修复建议]\n"
    "ISSUE 2: [位置] [问题描述] [修复建议]\n"
)

def _load_image_b64(img_path: Path):
    """读取图片→(base64, mime)。超过阈值时用 PIL 等比压缩，避免超 vision API 单图限制；
    PIL 缺失或压缩失败则回退原图。返回 None 表示无法读取（调用方据此跳过）。"""
    # vision API 单图通常限制 ~5MB；base64 放大约 33%，原图阈值留到 3.5MB
    _MAX_IMG_BYTES = 3_500_000
    try:
        data = img_path.read_bytes()
    except Exception:
        return None
    ext = img_path.suffix.lower().lstrip(".")
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}.get(ext, "image/png")

    if len(data) > _MAX_IMG_BYTES:
        try:
            import io
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                max_side = max(im.size)
                if max_side > 2200:
                    ratio = 2200.0 / max_side
                    im = im.resize((max(1, int(im.size[0] * ratio)),
                                    max(1, int(im.size[1] * ratio))))
                buf = io.BytesIO()
                q = 85
                while q >= 50:
                    buf.seek(0); buf.truncate()
                    im.save(buf, format="JPEG", quality=q, optimize=True)
                    if buf.tell() <= _MAX_IMG_BYTES:
                        break
                    q -= 10
                data = buf.getvalue()
                mime = "image/jpeg"
        except Exception:
            pass  # PIL 不可用/压缩失败 → 用原图，由上层调用的 try 兜底跳过

    return base64.b64encode(data).decode("ascii"), mime


def _call_vision(api_base: str, api_key: str, model: str,
                 image_b64: str, mime: str, timeout: int = _REQUEST_TIMEOUT,
                 prompt: str | None = None) -> str:
    if api_key.startswith(("mxtp_", "mxcp_")):
        from trusted_gateway_config import local_model_proxy_url
        parsed = urlparse(local_model_proxy_url("/v1/chat/completions", api_key))
    else:
        from trusted_gateway_config import api_url
        # Account mode can supply a per-user provider credential plus a loopback
        # base instead of a short mxtp_ ticket; it has no signed gateway document,
        # so the signed-config path would fail with "签名配置缺失".  Older embedded
        # copies of this module lack the helper, so fall back to signed routing.
        try:
            from trusted_gateway_config import backend_loopback_url
        except ImportError:
            backend_loopback_url = lambda *_a, **_k: None
        direct = backend_loopback_url(api_base, "/v1/chat/completions")
        parsed = urlparse(direct or api_url("/v1/chat/completions"))
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if not host:
        raise ValueError(f"Bad API base URL: {api_base}")

    path = parsed.path

    payload = json.dumps({
        "model": model or "gpt-4o",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt or PROMPT},
                {"type": "image_url", "image_url": {
                    "url": f"data:{mime};base64,{image_b64}"
                }},
            ],
        }],
        "max_tokens": 2000,
        "stream": False,
        **({} if _effort_refused else {"reasoning_effort": _REASONING_EFFORT}),
    })

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Content-Length": str(len(payload)),
    }

    conn = None
    try:
        if parsed.scheme == "https":
            # 默认 CERT_REQUIRED + check_hostname，防 MITM（端点已锁定且持有效证书）
            ctx = verified_tls_context()
            conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)

        conn.request("POST", path, payload, headers)
        res = conn.getresponse()
        data = res.read()

        if res.status != 200:
            raise VisionHTTPError(res.status, data.decode("utf-8", errors="replace"),
                                  res.getheader("Retry-After", "") or "")

        result = json.loads(data.decode("utf-8"))
        if "choices" in result and len(result["choices"]) > 0:
            return result["choices"][0]["message"]["content"]
        raise Exception("No choices in response")
    finally:
        if conn:
            conn.close()


AI_FIGURE_PROMPT = (
    "This image is a schematic or architecture figure for an academic paper. Answer ONLY with one "
    "JSON object, no other text.\n"
    '- "texts": every piece of visible text in reading order, one string per label or line, transcribed '
    "exactly as drawn (keep math symbols as you see them; do not fix spelling).\n"
    '- "garbled": characters or words that look malformed, misspelled, accidentally duplicated or '
    "unreadable (empty list if none).\n"
    '- "data_axes": true only if the image shows numbers as data: tick values or other digits along an axis, '
    "a colour bar with values, or numeric data labels; labels that are years, stage numbers or parts of formulas "
    "are not data; small schematic plots whose axes carry only text labels (no digits) count as false.\n"
    '- "rendering": any of "3d", "texture", "photorealistic", "watercolor", "hand-drawn" that clearly apply '
    '(empty list if none).\n'
    '- "double_headed": every arrow or connector line that has an arrowhead at BOTH ends, named by the labels '
    'it joins (empty list if none).\n'
    'Format: {"texts": [...], "garbled": [...], "data_axes": false, "rendering": [...], "double_headed": [...]}'
)
# 中文图（图规格 "lang": "zh"，10-30）的转写要求：插在 Format 前面
_ZH_TRANSCRIBE = (
    "- Chinese characters: copy every Chinese character exactly as drawn, character by character, even when it looks "
    "wrong or like a look-alike character (已/己, 未/末, 入/人); never correct, complete, translate or convert it to a "
    "traditional form; write ※ in place of a malformed glyph that is not a real character, and list it in "
    '"garbled".\n'
)


# "seen" 写在 "holds" 前面：先描述再下结论。10-10 第二次出图实测 claude-sonnet-5 先给结论时，常写出
# "seen: 阴影在上限线上方" 却配 holds=false 这种自相矛盾的回答。
_RELATION_RULE = (
    'one item per numbered statement below, {"n": <number>, "seen": "<what the image actually shows there, at most '
    '15 words>", "holds": true or false}; write "seen" first, looking at the elements the statement names, then set '
    '"holds" from what you wrote; judge only what is visibly drawn (which labels an arrow joins and which way it '
    'points, order, crossings, relative sizes); when unsure, answer false.'
)


def _numbered(relations: list) -> str:
    return "Statements:\n" + "\n".join(f"{i}. {statement}" for i, statement in enumerate(relations, 1))


def ai_figure_prompt(relations: list | None = None, lang: str = "en") -> str:
    """看图转写提示词。图规格带关系断言（箭头从哪到哪、哪两条线交叉、哪根柱子最短……）时，把 "relations"
    作为与 texts 并列的一项写进同一个 JSON 的格式里，让看图模型逐条判。

    10-10 实验里文字全对、却画错关系的图（α 的箭头指向不该指的存量、连线两头都有箭头、台阶和柱子
    对不上），文字比对一张都抓不到。实测把关系问题附在末尾时，claude-sonnet-5 有时拆成几段 JSON、
    有时干脆不答，所以做成正式的一项；仍没答的由 main_ai_figure 单独追问一次。
    lang="zh"（中文图）另加一条：汉字逐字照抄、不替它改对（看图转写爱把形近字、写坏的字"改对"）；英文图不变。
    """
    base = AI_FIGURE_PROMPT if lang != "zh" else AI_FIGURE_PROMPT.replace("Format:", _ZH_TRANSCRIBE + "Format:", 1)
    if not relations:
        return base
    head = base.rsplit("Format:", 1)[0]
    return (head + '- "relations": ' + _RELATION_RULE + "\n" + _numbered(relations) + "\n"
            'Format: {"texts": [...], "garbled": [...], "data_axes": false, "rendering": [...], '
            '"double_headed": [...], "relations": [{"n": 1, "seen": "...", "holds": true}]}')


def relations_only_prompt(relations: list) -> str:
    """第一次回答漏了关系时的单独追问：只问关系，只要一个 JSON。"""
    return ("This image is a schematic figure for an academic paper. Answer ONLY with one JSON object "
            '{"relations": [...]}, no other text. "relations": ' + _RELATION_RULE + "\n" + _numbered(relations))


def relations_recheck_prompt(numbered: list) -> str:
    """第一遍判不成立的关系单独复核：只问这几条（保留原编号），先描述再下结论，看不清的小出入不算错。

    10-10 第二次出图 6 张全部因关系不成立被拦。逐张人工看，多数是看图模型一次读 30 条文字加 6 条关系时判错：
    写着阴影在上限线上方却判不成立、箭头头部离卡片边差一点就判没到、箭头只指进上排五格却说也指进了下排。
    复核只给看图惯例，不许往"成立"上偏：试过加一句"只有明显不符才判不成立"，复核就把画反的箭头
    （seen 写着从年卡片指向日卡片）判成了成立。
    10-31 第 4 版加两条惯例（方向照样要对）：粗环带、色带自己带箭头时它本身就是连线（en2 的环、zh4 的色带两遍
    结论不同）；箭头落到包着那个元素的标题、弧段上，算到了那个元素（en2 箭头指到环段标题，元素就在那段弧里）。
    """
    return ("This image is a schematic figure for an academic paper. Check the numbered statements below carefully, "
            "one at a time. For each, first find the elements it names in quotes and describe exactly what is drawn "
            "there: which element each arrow starts at and which element its arrowhead points at, the order, the "
            "relative sizes. Then compare your description with the statement: holds is true only if they agree, "
            "including the direction of every arrow. Reading conventions: an arrow whose head points at a box and "
            "stops at or near its edge ends at that box; a region drawn against a line lies on the side of the line "
            "where it is drawn; a thick ring band or ribbon with arrowheads is itself a connector, and its arrowheads "
            "give the direction; an arrow that ends at the title, arc or segment that contains the named element ends "
            "at that element. Answer ONLY with one JSON object "
            '{"relations": [{"n": <number>, "seen": "<what is drawn, at most 20 words>", "holds": true or false}]}, '
            "no other text.\nStatements:\n" + "\n".join(f"{n}. {statement}" for n, statement in numbered))


def glyph_recheck_prompt(items: list) -> str:
    """形近字母复核：把规格里可能读混的希腊字母遮成 ?，让看图模型自己认图里画的是希腊字母还是拉丁字母。
    不把答案递给它——递了它会照抄（看图转写本来就爱把字"改对"）。"""
    masked = ["".join("?" if ch in _GREEK_LOOKALIKE else ch for ch in item) for item in items]
    return ("This image is a schematic figure for an academic paper. Find each label below in the image; each ? hides "
            "one letter. Copy the whole label exactly as drawn, character by character. The hidden letters are easy to "
            "confuse in italic serif type (Greek α ν ρ χ ω κ ι ο υ γ versus Latin a v p x w k i o u y): look closely "
            "and write a Greek letter only if the glyph is drawn as that Greek letter. Answer ONLY with one JSON object "
            '{"labels": [{"n": <number>, "text": "<the label exactly as drawn>"}]}, no other text.\nLabels:\n'
            + "\n".join(f'{n}. "{m}"' for n, m in enumerate(masked, 1)))


def read_glyph_answers(items: list, reply: str) -> dict:
    """形近字母复核的回答 → {规格文字: {"ok": 第二遍是否读出了规格里的希腊字母, "seen": 第二遍抄的原文}}。没答的不列。"""
    decoder, labels, i = json.JSONDecoder(), None, 0
    while labels is None:
        i = reply.find("{", i)
        if i < 0:
            break
        try:
            obj, end = decoder.raw_decode(reply, i)
        except json.JSONDecodeError:
            i += 1
            continue
        if isinstance(obj, dict) and isinstance(obj.get("labels"), list):
            labels = obj["labels"]
        i = end
    out = {}
    for entry in labels or []:
        if not isinstance(entry, dict):
            continue
        try:
            n = int(entry.get("n"))
        except (TypeError, ValueError):
            continue
        if not 1 <= n <= len(items):
            continue
        item, text = items[n - 1], str(entry.get("text") or "")[:200]
        sk, got = _skeleton(item), _skeleton(text)
        out[item] = {"ok": bool(got) and (sk in got or bool(_MATH_HINT.search(item) and _contains_all(sk, got))),
                     "seen": text}
    return out

_GREEK_NAMES = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω", "Delta": "Δ", "Gamma": "Γ", "Lambda": "Λ",
    "Sigma": "Σ", "Phi": "Φ", "Omega": "Ω", "sum": "Σ",
}
# 手绘线描感只提醒、不退回（用户 10-09 定）：美赛真实试跑里背景图两次都只因 hand-drawn 被退成程序画，
# AI 图内容和文字全对，退回的程序画反而更粗糙。立体、纹理、照片感、水彩仍判不通过。
_FAIL_RENDERING = {"3d", "texture", "photorealistic", "watercolor"}
# 渐变、阴影不再问也不再提醒（10-15）：看图模型几乎张张都报（第四轮 20 次核对 18 次），按框下边缘量真带投影的只有 2%；
# 生图提示词已明令不画，留着这条提醒只会让人以为每张都有问题。万一还报了（旧提示词、亲眼转写）也不出提醒。
_IGNORED_RENDERING = {"gradient", "shadow"}
_MATH_HINT = re.compile(r"[=~^_/(){}\\]|[^\x00-\x7f]")
# 骨架最后统一小写，所以英文名一律按小写查：Delta / delta / DELTA 都是 δ
_GREEK_LOWER = {name.lower(): letter.lower() for name, letter in _GREEK_NAMES.items()}
_BARE_GREEK = re.compile(r"(?<![A-Za-z])(" + "|".join(sorted(_GREEK_LOWER, key=len, reverse=True))
                         + r")(?![A-Za-z])", re.I)
# 转写偶尔用 LaTeX：算子名保留成字母，\mathcal \left \frac 这类排版命令只丢命令名、保留花括号里的内容
_LATEX_KEEP = {"ln", "log", "exp", "sin", "cos", "tan", "max", "min", "arg", "lim", "det", "sup", "inf", "mod", "Pr"}


def _skeleton(text: str) -> str:
    """只留字母、数字、希腊字母，统一大小写与写法：'σ_j²' / '\\sigma_j^2' / 'sigma_j^2' 都成 'σj2'，
    'ΔV' / 'Delta V' / '\\Delta V' 都成 'δv'（转写常把希腊字母拼成英文名）。"""
    t = unicodedata.normalize("NFKC", str(text)).replace("∑", "Σ").replace("∼", "~")
    t = re.sub(r"\\([A-Za-z]+)", lambda m: _GREEK_NAMES.get(m.group(1))
               or (m.group(1) if m.group(1) in _LATEX_KEEP else " "), t)
    t = _BARE_GREEK.sub(lambda m: _GREEK_LOWER[m.group(1).lower()], t)
    # str.lower() 会把词尾的 Σ 变成 ς（如 "xΣ_j"），统一回 σ
    return "".join(ch for ch in t.lower().replace("ς", "σ") if ch.isalnum())


def _words(text: str) -> set[str]:
    plain = re.sub(r"\\[A-Za-z]+", " ", unicodedata.normalize("NFKC", str(text)))   # \mathcal \left 不是图里的字
    return {w for w in re.findall(r"[A-Za-z]{3,}", plain.lower())}


_GREEK_WORDS = {name.lower() for name in _GREEK_NAMES}


def _contains_all(sk: str, corpus: str) -> bool:
    """数学式近似：转写里某一小段含有 sk 的全部字符，只多出求和下标之类、或上下标换了顺序。
    少字、换字都不算——写坏的字形（10-08 实验 S1 公式里的 k）在转写里就是"换字"。"""
    from collections import Counter
    need = Counter(sk)
    if need - Counter(corpus):
        return False
    n = len(sk)
    for width in range(n, min(len(corpus), n + max(2, n // 3)) + 1):
        for i in range(len(corpus) - width + 1):
            if not need - Counter(corpus[i:i + width]):
                return True
    return False


def _assembled(sk: str, pieces: list) -> bool:
    """一条规格文字被转写拆成 2–3 行、且这几行没挨着读出来：能用完整的转写条目拼出来也算有。"""
    pieces = [p for p in pieces if p]

    def walk(rest: str, depth: int, used: frozenset) -> bool:
        if not rest:
            return depth >= 2
        if depth == 3:
            return False
        return any(rest.startswith(p) and walk(rest[len(p):], depth + 1, used | {i})
                   for i, p in enumerate(pieces) if i not in used)
    return walk(sk, 0, frozenset())


# 求和、极值这类运算符的下标在行间公式里写在符号正下方（如 max 下面的 j），看图转写常漏读这一个字母
# （10-10 实测 "min max_j V_j / K_j" 转成 "min max V_j / K_j"）。去掉这类下标后能对上，就降为近似（人工看），不判缺字。
_OP_LIMIT = re.compile(r"(?<![A-Za-z])(argmax|argmin|max|min|sup|inf|lim|sum|prod|Σ|∑|Π|∏)_(\{[^{}]*\}|[^\s{}/()=+\-·,]+)")


def _matches(sk: str, item: str, corpus: str, pieces: list) -> bool:
    return sk in corpus or _assembled(sk, pieces) or bool(_MATH_HINT.search(item) and _contains_all(sk, corpus))


_BRACKET_PAIRS = {")": "(", "]": "["}


def _brackets_ok(text) -> bool:
    """() 和 [] 成对、不交错（NFKC 先把全角括号归一；LaTeX 的 left( 和 right) 照样算一对）。"""
    stack = []
    for ch in unicodedata.normalize("NFKC", str(text)):
        if ch in "([":
            stack.append(ch)
        elif ch in _BRACKET_PAIRS and (not stack or stack.pop() != _BRACKET_PAIRS[ch]):
            return False
    return not stack


# 形近字母：斜体衬线里 α/a、ν/v、ρ/p、χ/x、ω/w、κ/k、ι/i、ο/o、υ/u、γ/y 几乎一样。生图真写错过
# （10-08 ρ 画成 p、10-10 第一轮 α 写成 a），看图转写也读错过（10-10 第三轮 "x = (C, τ, h, a, α)" 写对了，
# 转写成 "a, a"）。所以只差这类字母的仍算缺字，但另列 lookalike，主流程把这几个字母遮住单独再认一次：
# 两遍都读成拉丁字母才拦，第二遍认出希腊字母就降为 WARN、交给人放大看。
_LOOKALIKE = str.maketrans({"α": "a", "ν": "v", "ρ": "p", "χ": "x", "ω": "w", "κ": "k", "ι": "i", "ο": "o",
                            "υ": "u", "γ": "y"})
_GREEK_LOOKALIKE = frozenset("ανρχωκιουγ")
# 印出来就是同一个字形的两对：ν/v、ο/o。只差它们的算对上，列进 approx 提醒，不拦、也不用再问一次看图模型。
# 11-18 小白真跑美赛，三篇规划的 10 张 AI 图有 3 张被核对拦成 HTML，其中一张闭环图两次都只因“f′ = f cos θ + ν sin θ”
# 的 ν 读成 v（第二次的复核还超时了，积分模式下超时不重发，只能按第一遍判）；另一张反过来——规格写的是拉丁 v
# （"v = softmax(η) on kept set"），转写读成了 ν，直接算缺字。示意图的字体里这两对读者分不出，转写两头都会读，
# 不值得赔上一张图。α/a、ρ/p、χ/x、ω/w、κ/k、ι/i、υ/u、γ/y 看得出差别（真写错过），照旧遮住再认。
_SAME_GLYPH = str.maketrans({"ν": "v", "ο": "o"})


def compare_ai_figure_text(expected: list, found: list, lang: str = "en", brackets: bool = True) -> dict:
    """确定性比对：expected=图规格 strings，found=看图模型转写的文字。

    - 缺字：expected 的骨架在全部转写拼接后的骨架里找不到，也拼不出来（拆成几行分开读出也算有）。
      数学式另允许"近似"（见 _contains_all）：只容忍转写多出字符或换序，少字、换字都算缺。
      骨架少于 2 个字符的单字母变量不核（转写不稳）。
    - 多字：转写里出现、但任何 expected 都没有的英文单词（≥3 字母；希腊字母的英文名不算）。
    - 形近字母：规格里的希腊字母只被读成形近的拉丁字母（见 _LOOKALIKE）时仍算缺字，另列进 lookalike 供复核。
    - 盲区：骨架不分大小写（k 与 K 分不出）；标签指的位置对不对比不出来，靠看图模型报 garbled。
    - 括号（11-03）：骨架只留字母和数字，括号、正负号丢了。公式类的规格文字（_MATH_HINT）自己的 () [] 成对、骨架也对上了，
      可转写里含它的那一行括号不成对（11-01 实测 "i = 2P_b / (V_e + √Δ)" 画成少了右括号，核对判了通过），也列进 approx
      （“数学式近似匹配”提醒，判定不变），交给人放大看。拆成几行读出来的不查；brackets=False 不查（中文图的公式部分照旧）。
    lang="zh"（中文图）走 _compare_zh：汉字逐字比；英文图（默认）一字不改。
    """
    if lang == "zh":
        return _compare_zh(expected, found)
    pieces = [_skeleton(x) for x in found]
    corpus = _skeleton(" ".join(str(x) for x in found))
    folded_pieces = [p.translate(_LOOKALIKE) for p in pieces]
    folded_corpus = corpus.translate(_LOOKALIKE)
    same_pieces = [p.translate(_SAME_GLYPH) for p in pieces]
    same_corpus = corpus.translate(_SAME_GLYPH)
    missing, approx, lookalike = [], [], []
    for item in expected:
        sk = _skeleton(item)
        if len(sk) < 2:
            continue
        if sk in corpus or _assembled(sk, pieces):
            if brackets and _MATH_HINT.search(item) and _brackets_ok(item) and any(
                    sk in piece and not _brackets_ok(text) for piece, text in zip(pieces, found)):
                approx.append(item)
            continue
        if _MATH_HINT.search(item) and _contains_all(sk, corpus):
            approx.append(item)
            continue
        bare = _OP_LIMIT.sub(lambda m: m.group(1), item)
        if bare != item and len(_skeleton(bare)) >= 2 and _matches(_skeleton(bare), bare, corpus, pieces):
            approx.append(item)
            continue
        same = sk.translate(_SAME_GLYPH)
        if (same != sk or same_corpus != corpus) and _matches(same, item, same_corpus, same_pieces):
            approx.append(item)      # 只差 ν/v、ο/o（哪一头写的希腊字母都算）
            continue
        if (any(ch in _GREEK_LOOKALIKE for ch in sk)
                and _matches(sk.translate(_LOOKALIKE), item, folded_corpus, folded_pieces)):
            lookalike.append(item)
        missing.append(item)
    vocab = set()
    for item in expected:
        vocab |= _words(item)
    extras = sorted({w for x in found for w in _words(x)} - vocab - _GREEK_WORDS)
    return {"missing": missing, "approx": approx, "lookalike": lookalike, "extras": extras}


# ── 中文图的确定性比对（图规格 "lang": "zh"，10-30 对话 / 画廊的规格生图）──
# 英文按词比，中文按字比：每条规格文字的汉字串要在转写里原样、按顺序出现，几条规格共用的那段字不重复算（规格里有
# "灰色预测"和"预测"两条、图里只画了"灰色预测"时，"预测"算缺）；公式、英文缩写那部分照英文的骨架规则比。
# 10-29 调研离线实测：旧比对能把"整数视划"判成缺字，但多出的"结论与产出""额外的说明文字"一个都不报（_words 只认
# 英文单词），所以另算多出的汉字。形近字（已/己、未/末、入/人……）写错照样算缺字；读对了的还要遮住再认一次（看图
# 转写爱把字"改对"），两遍不一样按写错算——中文论文里错一个字评委一眼就看到，图里的字又改不了。
_HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
_ZH_LOOKALIKE_GROUPS = (
    "已己巳", "未末", "土士", "日曰", "入人", "天夭", "刀力", "千干", "戊戌戍", "拨拔", "析折拆", "侯候", "辨辩辫",
    "迭选", "治冶", "免兔", "鸟乌", "爪瓜", "午牛", "今令", "失矢", "准淮", "历厉", "设没", "测侧则", "值植",
    "模摸", "优忧", "束柬", "体休", "问间", "往住", "待侍", "汩汨", "壁璧", "账帐",
)
_ZH_LOOK = {ch: group for group in _ZH_LOOKALIKE_GROUPS for ch in group}
_ZH_RECHECK_MAX = 12          # 一次复核最多问这么多条（含形近字、第一遍读对了的）


def _han(text) -> str:
    return "".join(_HAN.findall(unicodedata.normalize("NFKC", str(text))))


def _non_han(text) -> str:
    """去掉汉字以后的骨架（公式、英文缩写、数字）。"""
    return _skeleton(_HAN.sub(" ", unicodedata.normalize("NFKC", str(text))))


def _take(text: str, owner: list, used: list, han: str) -> bool:
    """在转写的汉字串 text 里找一处还没被别的规格文字占用的 han，找到就占上。owner[i] 是 text 第 i 个字在全部转写
    汉字里的位置（分隔符是 -1），used 按这个位置记，两种拼法（按条目分开 / 连起来）共用一份占用。"""
    start = text.find(han)
    while start >= 0:
        spots = owner[start:start + len(han)]
        if all(k >= 0 and not used[k] for k in spots):
            for k in spots:
                used[k] = True
            return True
        start = text.find(han, start + 1)
    return False


def _edits(a: str, b: str) -> int:
    """编辑距离（改一个字、多一个字、少一个字各算 1）。"""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _near_han(han: str, pieces: list, used=None) -> str:
    """转写里和规格汉字串只差一两个字（写错、多写、漏写）的那一段；没有是空串。一样近时取和规格一样长的那段。
    used（按全部转写汉字连起来的位置，见 _compare_zh）：已经逐字对上别的规格文字的字。整段都是这种字的不算（那是画对了的
    另一条，不是这条写错的样子，10-30 审查：规格「模型一」「模型二」、图里画成「模型一」「模型三」时以前报成「模型二」
    读作「模型一」）；一样近时先取没碰到这种字的那段。"""
    limit = 1 if len(han) <= 4 else 2
    best, best_key = "", None
    widths = sorted(range(max(1, len(han) - limit), len(han) + limit + 1), key=lambda w: abs(w - len(han)))
    if len(han) <= 2:          # 两个字的只认换了一个字（多一个、少一个字的太容易撞上别的标签）
        widths = [len(han)]
    starts = [sum(len(p) for p in pieces[:n]) for n in range(len(pieces))]
    for rank, width in enumerate(widths):
        for n, piece in enumerate(pieces):
            for i in range(len(piece) - width + 1):
                window = piece[i:i + width]
                if window == han:
                    continue
                taken = [bool(used and used[starts[n] + i + k]) for k in range(width)]
                if all(taken):
                    continue
                d = _edits(window, han)
                key = (d, any(taken), rank)
                if d <= limit and (best_key is None or key < best_key):
                    best, best_key = window, key
    return best


def _extra_han(pieces: list, expected_han: list) -> list:
    """转写里规格之外的汉字：规格汉字串的片段（两个字以上，或者一整条）盖不住的那几段，按出现先后。"""
    known = {h for h in expected_han if h}
    for h in expected_han:
        for i in range(len(h)):
            for j in range(i + 2, len(h) + 1):
                known.add(h[i:j])
    longest = max((len(k) for k in known), default=0)
    text = "".join(pieces)            # 不加分隔：竖排的字、拆成几行读出的字连起来也认得
    owner = [n for n, piece in enumerate(pieces) for _ in piece]
    covered = [False] * len(text)
    for i in range(len(text)):
        for width in range(min(longest, len(text) - i), 0, -1):
            if text[i:i + width] in known:
                covered[i:i + width] = [True] * width
                break
    runs, run = [], ""
    for i, ch in enumerate(text):
        if run and (covered[i] or owner[i] != owner[i - 1]):     # 多出的字按转写的条目分段
            runs.append(run)
            run = ""
        if not covered[i]:
            run += ch
    if run:
        runs.append(run)
    return list(dict.fromkeys(runs))


def _compare_zh(expected: list, found: list) -> dict:
    """中文图的比对。返回英文那四项，另加 extras_zh（多出的汉字段）、wrong_zh（缺的那条在图里像是读成了什么）、
    lookalike_zh（逐字对上、但含形近字的条目，交给 zh_glyph_recheck_prompt 遮住再认）。"""
    found = [str(x) for x in found]
    plain = compare_ai_figure_text([e for e in expected if not _han(e)], found,   # 不含汉字的（公式、缩写）照英文规则
                                   brackets=False)
    missing, approx, lookalike = list(plain["missing"]), list(plain["approx"]), list(plain["lookalike"])
    han_pieces = [_han(x) for x in found]
    # 按条目分开（\x00 隔开）找；找不到再连起来找（竖排、一字一行读出来的）。占用记在同一份 used 上
    flat = "".join(han_pieces)
    joined, joined_owner, k = "", [], 0
    for n, piece in enumerate(han_pieces):
        if n:
            joined += "\x00"
            joined_owner.append(-1)
        joined += piece
        joined_owner.extend(range(k, k + len(piece)))
        k += len(piece)
    flat_owner = list(range(len(flat)))
    used = [False] * len(flat)
    rest_corpus = _non_han(" ".join(found))
    wrong, recheck, absent = [], [], []
    for item in sorted((e for e in expected if _han(e)), key=lambda e: -len(_han(e))):
        han, rest = _han(item), _non_han(item)
        if not (_take(joined, joined_owner, used, han) or _take(flat, flat_owner, used, han)
                or _assembled(han, han_pieces)):
            missing.append(item)
            absent.append(item)
            continue
        if len(rest) >= 2 and rest not in rest_corpus:
            if _MATH_HINT.search(_HAN.sub("", item)) and _contains_all(rest, rest_corpus):
                approx.append(item)
            else:
                missing.append(item)
            continue
        if any(ch in _ZH_LOOK for ch in han):
            recheck.append(item)
    # 缺的那几条在图里像是读成了什么：等别的条目都逐字对上、占好位置再找，不把画对了的另一条当成这条写错的样子
    for item in absent:
        seen = _near_han(_han(item), han_pieces, used) if len(_han(item)) >= 2 else ""
        if seen:
            wrong.append({"expected": item, "seen": seen})
    order = {item: n for n, item in enumerate(expected)}
    vocab = set()
    for item in expected:
        vocab |= _words(item)
    return {"missing": sorted(missing, key=order.get), "approx": sorted(approx, key=order.get),
            "lookalike": lookalike,
            "extras": sorted({w for x in found for w in _words(x)} - vocab - _GREEK_WORDS),
            "extras_zh": _extra_han(han_pieces, [_han(e) for e in expected]),
            "wrong_zh": sorted(wrong, key=lambda w: order[w["expected"]]),
            "lookalike_zh": sorted(recheck, key=order.get)[:_ZH_RECHECK_MAX]}


def zh_glyph_recheck_prompt(items: list) -> str:
    """中文形近字复核：把规格里容易认混的字遮成 □，每条附上那几组形近字，让看图模型照图里画的认——不把答案递给它
    （递了它会照抄）。"""
    lines = []
    for n, item in enumerate(items, 1):
        text = unicodedata.normalize("NFKC", str(item))
        masked = "".join("□" if ch in _ZH_LOOK else ch for ch in text)
        groups = " ; ".join(dict.fromkeys("/".join(_ZH_LOOK[ch]) for ch in text if ch in _ZH_LOOK))
        lines.append(f'{n}. "{masked}" (each □ is one of: {groups})')
    return ("This image is a figure for an academic paper with Simplified Chinese labels. Find each label below in the "
            "image; each □ hides one Chinese character. Copy the whole label exactly as drawn, character by character. "
            "Each hidden character is one of the look-alike characters listed after the label: look closely at its "
            "strokes and write the one that is actually drawn, even if that makes the label wrong; write ※ if it is "
            "none of them or not a real character. Answer ONLY with one JSON object "
            '{"labels": [{"n": <number>, "text": "<the label exactly as drawn>"}]}, no other text.\nLabels:\n'
            + "\n".join(lines))


def read_zh_glyph_answers(items: list, reply: str) -> dict:
    """中文形近字复核的回答 → {规格文字: {"ok": 汉字和规格逐字一样（True）/ 不一样（False）/ 没答（None）, "seen": 抄的原文}}。"""
    decoder, labels, i = json.JSONDecoder(), None, 0
    while labels is None:
        i = reply.find("{", i)
        if i < 0:
            break
        try:
            obj, end = decoder.raw_decode(reply, i)
        except json.JSONDecodeError:
            i += 1
            continue
        if isinstance(obj, dict) and isinstance(obj.get("labels"), list):
            labels = obj["labels"]
        i = end
    out = {item: {"ok": None, "seen": ""} for item in items}
    for entry in labels or []:
        if not isinstance(entry, dict):
            continue
        try:
            n = int(entry.get("n"))
        except (TypeError, ValueError):
            continue
        if 1 <= n <= len(items):
            text = str(entry.get("text") or "")[:200]
            out[items[n - 1]] = {"ok": _zh_second_read(items[n - 1], text), "seen": text}
    return out


def _zh_second_read(item: str, text: str):
    """遮住的那几个形近字第二遍读成了什么：和规格一样 True、读成同组的别的字（或 ※）False、对不上位置说不清 None。
    只看遮住的字：别的字抄漏、抄错是转写噪声，第一遍已经逐字比过。"""
    want, seen = _han(item), _han(text)
    if "※" in text:
        return False
    if seen == want or (want and want in seen):
        return True
    masked = [i for i, ch in enumerate(want) if ch in _ZH_LOOK]
    if len(seen) == len(want):
        return all(seen[i] == want[i] for i in masked)
    got = [ch for ch in seen if ch in _ZH_LOOK]           # 长度不同：按出现先后对同组的字
    wanted = [want[i] for i in masked]
    if not got:
        return None
    if len(got) == len(wanted):
        return all(g == w for g, w in zip(got, wanted))
    return None if all(g in wanted for g in got) else False


def _merge_split_reply(reply: str) -> dict | None:
    """看图模型偶尔把一个回答拆成几段 JSON（10-10 实测 claude-sonnet-5：主体一段、relations 另起一段，
    或者把每条关系各写成一个对象）。逐段解码后合并：texts 取第一段带 texts 的，relations 收齐各段。"""
    decoder = json.JSONDecoder()
    objects, i = [], 0
    while True:
        i = reply.find("{", i)
        if i < 0:
            break
        try:
            obj, end = decoder.raw_decode(reply, i)
        except json.JSONDecodeError:
            i += 1
            continue
        if isinstance(obj, dict):
            objects.append(obj)
        i = end
    main = next((o for o in objects if isinstance(o.get("texts"), list)), None)
    if main is None:
        return None
    merged = dict(main)
    relations = list(main["relations"]) if isinstance(main.get("relations"), list) else []
    for obj in objects:
        if obj is main:
            continue
        if isinstance(obj.get("relations"), list):
            relations += obj["relations"]
        elif "n" in obj and "holds" in obj:
            relations.append(obj)
    merged["relations"] = relations
    return merged


def _near_word(word: str, vocab: set) -> bool:
    """转写里多出的词和规格里的某个词只差一两个字母（插字、少字、换一个字），多半是图里写坏了。"""
    for v in vocab:
        short, long_ = sorted((word, v), key=len)
        if len(long_) - len(short) <= 2 and short in long_:
            return True
        if len(word) == len(v) and sum(a != b for a, b in zip(word, v)) == 1:
            return True
    return False


def parse_ai_figure_reply(reply: str) -> dict | None:
    """从看图模型回复里取出第一个 JSON 对象；格式不对返回 None（按"无法判定"处理）。"""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(reply[start:end + 1])
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("texts"), list):
        data = _merge_split_reply(reply)
    if data is None:
        return None

    def _list(key):
        value = data.get(key, [])
        return value if isinstance(value, list) else []

    relations = []
    for item in _list("relations"):
        if not isinstance(item, dict):
            continue
        try:
            n = int(item.get("n"))
        except (TypeError, ValueError):
            continue
        relations.append({"n": n, "holds": item.get("holds") is True, "seen": str(item.get("seen") or "")[:200]})
    return {
        "texts": [str(x) for x in _list("texts") if isinstance(x, (str, int, float))],
        "garbled": [str(x) for x in _list("garbled") if isinstance(x, (str, int, float))],
        "data_axes": data.get("data_axes") is True,
        "rendering": [str(x).strip().lower() for x in _list("rendering") if isinstance(x, str)],
        "double_headed": [str(x) for x in _list("double_headed") if isinstance(x, (str, int, float))],
        "relations": relations,
    }


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text) -> set:
    """一段字里的数（NFKC 先把下标、上标、全角数字归一：m₁ → m1）。"""
    return set(_NUMBER.findall(unicodedata.normalize("NFKC", str(text))))


def numbers_off_spec(expected: list, found: list) -> list:
    """转写里带数字、但数字对不上规格 strings 的那几条（时间脊柱的图用：年份刻度、公式里的数都写在 strings 里）。"""
    allowed = set()
    for item in expected:
        allowed |= _numbers(item)
    return [str(text) for text in found if _numbers(text) - allowed]


def ai_figure_verdict(expected: list, parsed: dict, relations: list | None = None,
                      allow_two_way: bool = False, recheck: dict | None = None, glyphs: dict | None = None,
                      lang: str = "en", zh_glyphs: dict | None = None, time_axis: bool = False,
                      look: bool = False) -> dict:
    """合并比对结果与看图模型的标记，给出 PASS/FAIL 和逐条原因。

    relations：图规格里的关系断言，看图模型（或执行模型亲自看图）要逐条答 holds；缺答或不成立都判不通过。
    allow_two_way：图规格明确要双向箭头时才放行两头都有箭头的连线。
    recheck：第一遍判不成立的关系单独复核的回答 {n: {"holds", "seen"}}。复核仍不成立（或没答）才判不通过；
    复核判成立的不拦，写成 WARN 交给执行模型亲自看图定夺。
    glyphs：形近字母复核的回答（见 read_glyph_answers）。第二遍认出了规格里的希腊字母的，不再算缺字，写成 WARN。
    lang="zh"：中文图另判写错 / 多写 / 漏写的字、多出的汉字（≥2 个字判不通过），zh_glyphs 是形近字遮住再认的回答
    （read_zh_glyph_answers）：第二遍读出别的字按写错算，没答的写成 WARN。英文图（默认）不变。
    time_axis：图规格有 time_ticks（或 grammar 是 time_spine，10-31 第 4 版）。看图模型报了数值坐标轴，但转写里带数字的
    字全都对得上规格 strings（年份刻度、公式里的数）：降成提醒；有一条对不上才判不通过。别的图照旧报了就判不通过。
    look：照用户挑的参考图画的图（11-15 晚）。立体、质感这类渲染跟着参考图来，只提醒、不拦；数值坐标轴照 time_axis 的办法判。
    """
    cmp = compare_ai_figure_text(expected, parsed["texts"], lang)
    reasons, warnings = [], []
    checked = glyphs or {}
    cleared = [item for item in cmp["lookalike"] if checked.get(item, {}).get("ok")]
    if cleared:
        cmp["missing"] = [item for item in cmp["missing"] if item not in cleared]
        warnings.append("形近字母两遍读法不同（请放大看）: "
                        + " | ".join(f"{item}（复核读作：{checked[item]['seen']}）" for item in cleared))
    vocab = set()
    for item in expected:
        vocab |= _words(item)
    near = [w for w in cmp["extras"] if _near_word(w, vocab)]
    if near:   # 公式近似匹配会放过插进去的字母（10-10 实测 A^alt 画成 A^xalt），这里补上
        reasons.append("疑似写坏的字（和规格里的词只差一两个字母）: " + ", ".join(near))
    double_headed = parsed.get("double_headed") or []
    if double_headed and not allow_two_way:
        reasons.append("连线两头都有箭头、方向说不清: " + " | ".join(double_headed[:6]))
    answered = {item["n"]: item for item in parsed.get("relations") or []}
    rechecked = recheck or {}
    for n, statement in enumerate(relations or [], 1):
        item = answered.get(n)
        second = rechecked.get(n)
        if item is None:
            reasons.append(f"关系没有核对: {n}. {statement}")
        elif item["holds"]:
            continue
        elif second is not None and second["holds"]:
            warnings.append(f"关系两遍核对结论不同（请亲自看图确认）: {n}. {statement}"
                            f"（第一遍：{item['seen'] or '未说明'}；复核：{second['seen'] or '未说明'}）")
        else:
            again = f"；复核：{second['seen'] or '未说明'}" if second is not None else ""
            reasons.append(f"关系不成立: {n}. {statement}（图中：{item['seen'] or '未说明'}{again}）")
    if cmp["missing"]:
        reasons.append("图中缺少或写错规格文字: " + " | ".join(cmp["missing"]))
    if lang == "zh":
        if cmp["wrong_zh"]:
            reasons.append("疑似写错、多写或漏写的字（和规格只差一两个字）: " + " | ".join(
                f"「{w['expected']}」图中读作「{w['seen']}」" for w in cmp["wrong_zh"]))
        extra_han = cmp["extras_zh"]
        if sum(len(run) for run in extra_han) >= 2:
            reasons.append("图中多出规格之外的汉字: " + "、".join(extra_han[:12]))
        elif extra_han:
            warnings.append("可能多出的汉字（转写噪声或 AI 自加）: " + "、".join(extra_han))
        second_read = zh_glyphs or {}
        differ = [f"{item}（复核读作：{seen['seen']}）" for item, seen in second_read.items() if seen.get("ok") is False]
        if differ:
            reasons.append("形近字遮住再认，读出来和规格不一样（按写错算）: " + " | ".join(differ))
        unread = [item for item, seen in second_read.items() if seen.get("ok") is None]
        if unread:
            warnings.append("形近字没复核上（请放大看）: " + " | ".join(unread))
    if len(cmp["extras"]) >= 3:
        reasons.append("图中多出规格之外的文字: " + ", ".join(cmp["extras"][:12]))
    elif cmp["extras"]:
        warnings.append("可能多出的文字（转写噪声或 AI 自加）: " + ", ".join(cmp["extras"]))
    if parsed["garbled"]:
        reasons.append("看图模型报告写坏或重复的字: " + " | ".join(parsed["garbled"][:8]))
    if parsed["data_axes"]:
        tolerant = time_axis or look
        stray = numbers_off_spec(expected, parsed["texts"]) if tolerant else None
        if tolerant and not stray:
            warnings.append("数字都在规格里（时间刻度、公式），不算数据")
        elif stray:
            reasons.append("示意图里出现了数值坐标轴或数据（像结果，禁止）：规格 strings 里没有的数字 "
                           + " | ".join(stray[:6]))
        else:
            reasons.append("示意图里出现了数值坐标轴或数据（像结果，禁止）")
    bad_render = sorted(set(parsed["rendering"]) & _FAIL_RENDERING)
    if bad_render and look:
        warnings.append("渲染提示（照参考图画，参考图本来就这样的不算错）: " + ", ".join(bad_render))
    elif bad_render:
        reasons.append("出现 AI 感渲染: " + ", ".join(bad_render))
    soft = sorted(set(parsed["rendering"]) - _FAIL_RENDERING - _IGNORED_RENDERING)
    if soft:
        warnings.append("渲染提示: " + ", ".join(soft))
    if cmp["approx"]:
        warnings.append("数学式近似匹配（请人工留意）: " + " | ".join(cmp["approx"]))
    return {"verdict": "FAIL" if reasons else "PASS", "reasons": reasons, "warnings": warnings,
            **cmp, "garbled": parsed["garbled"], "data_axes": parsed["data_axes"],
            "rendering": parsed["rendering"], "double_headed": double_headed,
            "relations": [{"statement": s, **answered.get(n, {"n": n, "holds": None, "seen": ""}),
                           **({"recheck": {"holds": rechecked[n]["holds"], "seen": rechecked[n]["seen"]}}
                              if n in rechecked else {})}
                          for n, s in enumerate(relations or [], 1)],
            **({"glyph_recheck": checked} if glyphs is not None else {}),
            **({"zh_glyph_recheck": zh_glyphs} if zh_glyphs is not None else {}),
            "transcription": parsed["texts"]}


def review_ai_figure(reply: str, expected: list, relations: list, ask, *, allow_two_way: bool = False,
                     model: str = "", lang: str = "en", say=None, time_axis: bool = False,
                     look: bool = False) -> dict:
    """看图模型第一遍的回答 → 漏答关系的单独追问、判不成立的关系复核、形近字母（中文图另加形近字）遮住再认 → 报告。

    命令行 main_ai_figure 和后端的规格生图（web/backend/services/spec_figures.py，10-30）共用这一段：
    ask(prompt) 用同一个模型、同一张图再问一次，调不通抛 VisionUnavailable；say(line, err) 收要打印的那几行
    （命令行照原样打印，后端只要报告）。返回报告的 verdict 是 PASS / FAIL；没审成是 UNAVAILABLE（reasons 写原因）。
    time_axis：时间脊柱一类的图（规格有 time_ticks），见 ai_figure_verdict；look：照参考图画的图，同上。
    """
    say = say or (lambda line, err=False: None)
    relations = list(relations or [])
    parsed = parse_ai_figure_reply(reply)
    if parsed is None:
        say("VISION_UNPARSABLE: 看图模型没有按 JSON 回复，本图无法判定")
        return {"verdict": "UNAVAILABLE", "reasons": ["看图模型回复不是 JSON"], "raw": reply[:2000]}
    if relations and not parsed["relations"]:
        # 漏答关系：单独追问一次（同一个模型、同一张图，只问关系）。追问也失败就交给执行模型亲眼核对。
        try:
            follow = ask(relations_only_prompt(relations))
        except VisionUnavailable as e:
            say(f"VISION_UNAVAILABLE: 关系核对的追问没有完成（{e}）")
            return {"verdict": "UNAVAILABLE", "reasons": ["关系核对的追问没有完成"], "raw": reply[:2000]}
        merged = _merge_split_reply('{"texts": []} ' + follow) or {}
        parsed["relations"] = parse_ai_figure_reply(json.dumps(
            {"texts": [], "relations": merged.get("relations", [])}))["relations"]
        reply = reply + "\n\n[relations follow-up]\n" + follow
    recheck, recheck_note = None, ""
    first = {item["n"]: item for item in parsed["relations"]}
    failed = sorted(n for n, item in first.items() if not item["holds"] and 1 <= n <= len(relations))
    if failed:
        # 第一遍判不成立的关系单独复核一次（同一个模型、同一张图，只问这几条）。两遍都不成立才算不通过，
        # 结论不同的写成 WARN 交给执行模型亲自看图；复核调不通就按第一遍判。
        try:
            second = ask(relations_recheck_prompt([(n, relations[n - 1]) for n in failed]))
        except VisionUnavailable as e:
            say(f"Vision API error: {e}", True)
            recheck_note = f"关系复核没有完成（{e}），按第一遍判"
        else:
            merged = _merge_split_reply('{"texts": []} ' + second) or {}
            answers = parse_ai_figure_reply(json.dumps(
                {"texts": [], "relations": merged.get("relations", [])}))["relations"]
            recheck = {item["n"]: item for item in answers if item["n"] in failed}
            reply = reply + "\n\n[relations recheck]\n" + second
    glyphs, glyph_note = None, ""
    cmp = compare_ai_figure_text(expected, parsed["texts"], lang)
    suspects = cmp["lookalike"]
    if suspects:
        # 只差形近字母（α 读成 a 这类）的文字：遮住这几个字母单独再认一次，两遍都读成拉丁字母才拦。
        try:
            answer = ask(glyph_recheck_prompt(suspects))
        except VisionUnavailable as e:
            say(f"Vision API error: {e}", True)
            glyph_note = f"形近字母复核没有完成（{e}），按第一遍判"
        else:
            glyphs = read_glyph_answers(suspects, answer)
            reply = reply + "\n\n[glyph recheck]\n" + answer
    zh_glyphs, zh_note = None, ""
    if lang == "zh" and cmp.get("lookalike_zh"):
        # 中文图：逐字对上、但含形近字的条目遮住那几个字再认一次（第一遍可能是转写替它"改对"了）
        items = cmp["lookalike_zh"]
        try:
            answer = ask(zh_glyph_recheck_prompt(items))
        except VisionUnavailable as e:
            say(f"Vision API error: {e}", True)
            zh_note = f"形近字复核没有完成（{e}），按第一遍判"
        else:
            zh_glyphs = read_zh_glyph_answers(items, answer)
            reply = reply + "\n\n[zh glyph recheck]\n" + answer
    axis = {**({"time_axis": True} if time_axis else {}), **({"look": True} if look else {})}
    if lang == "zh":
        verdict = ai_figure_verdict(expected, parsed, relations, allow_two_way, recheck, glyphs,
                                    lang=lang, zh_glyphs=zh_glyphs, **axis)
    else:
        verdict = ai_figure_verdict(expected, parsed, relations, allow_two_way, recheck, glyphs, **axis)
    report = {**verdict, "transcriber": "vision_model", "model": model, "raw": reply[:6000]}
    for note in (recheck_note, glyph_note, zh_note):
        if note:
            report["warnings"].append(note)
    return report


def read_colour_audit(img_path: Path):
    """gpt_image 出图时写在图旁边的量色结果 <图去掉 .png>.colour.json（10-31 第 4 版）。没有、是第 3 版的 SKIPPED 都返回
    None；读不了返回 {"verdict": "UNREADABLE"}（只提醒，不拦）。文件里写了图的 sha256 而对不上（旧的量色结果）也只提醒。"""
    path = Path(img_path).with_suffix(".colour.json")
    try:
        if not path.is_file() or path.is_symlink():
            return None
        if path.stat().st_size > 256 * 1024:
            return {"verdict": "UNREADABLE"}
        audit = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"verdict": "UNREADABLE"}
    if not isinstance(audit, dict):
        return {"verdict": "UNREADABLE"}
    verdict = str(audit.get("verdict") or "").upper()
    if verdict not in ("PASS", "FAIL"):
        return None if verdict == "SKIPPED" else {"verdict": "UNREADABLE"}
    digest = audit.get("image_sha256") or audit.get("sha256")
    if isinstance(digest, str) and digest:
        import hashlib
        try:
            actual = hashlib.sha256(Path(img_path).read_bytes()).hexdigest()
        except OSError:
            actual = ""
        if actual != digest.lower():
            return {"verdict": "STALE"}
    return {"verdict": verdict,
            "reasons": [str(r) for r in audit.get("reasons") or [] if isinstance(r, (str, int, float))][:8],
            "warnings": [str(w) for w in audit.get("warnings") or [] if isinstance(w, (str, int, float))][:8]}


def merge_colour_audit(report: dict, audit) -> dict:
    """量色结果并进看图核对的报告：FAIL 的原因写成“量色核对没过”的 ISSUE（判不通过），提醒照抄。"""
    if not audit:
        return report
    report.setdefault("reasons", [])
    report.setdefault("warnings", [])
    verdict = audit.get("verdict")
    if verdict == "FAIL":
        report["reasons"].extend("量色核对没过：" + r for r in (audit.get("reasons") or ["大块彩色淡底超限"]))
        report["verdict"] = "FAIL"
    elif verdict == "UNREADABLE":
        report["warnings"].append("量色结果（.colour.json）读不了，没并进来")
    elif verdict == "STALE":
        # 11-03 审查：以前说“可能是上一张的”，等于引着人删掉它——它记的是出图那一刻的指纹，是采用时认图的凭据
        report["warnings"].append("量色结果（.colour.json）和这张图对不上：出图以后图被改过或换过，没并进来"
                                  "（这样的图采用、登记都会被拒；AI 图不改像素，改规格重画）")
    report["warnings"].extend("量色提醒：" + w for w in audit.get("warnings") or [])
    report["colour_audit"] = verdict
    return report


def _time_axis(spec: dict) -> bool:
    """时间脊柱一类的图：规格写了 time_ticks，或构图是 time_spine。"""
    return bool(spec.get("time_ticks")) or spec.get("grammar") == "time_spine"


def _vision_configs():
    configs = [
        (os.environ.get("EDITOR_AI_API_KEY", ""),
         os.environ.get("EDITOR_AI_BASE_URL", ""),
         os.environ.get("EDITOR_AI_MODEL_ID", "gpt-4o")),
        (os.environ.get("OPENAI_API_KEY", ""),
         os.environ.get("OPENAI_BASE_URL", ""),
         os.environ.get("REVIEWER_MODEL_ID", "gpt-4o")),
    ]
    # 账号模式下这是同一付费方的两张票，不是两个可安全重试的供应商。
    if configs[0][0].startswith(("mxtp_", "mxcp_")):
        configs = configs[:1]
    return configs


def _image_marks(img_path) -> dict:
    """送去核对的这张图的指纹（11-03）：PNG 的 image_sha256（和量色结果 .colour.json 里的同名同义）、同名 PDF 的
    pdf_sha256，读不到的不写。命令行核对把它写进报告，美赛规程的 _mcm_ai/status.py 和后台完成检查采用时逐个比：采用的
    必须正是核对判过的那张。11-01 实测执行模型核对通过以后用 PIL 擦掉了公式里一个括号、没再核对就采用了，下游看图审查
    又凭采用标记跳过它。"""
    import hashlib
    marks = {}
    png = Path(img_path)
    for key, path in (("image_sha256", png), ("pdf_sha256", png.with_suffix(".pdf"))):
        try:
            if path.is_file():
                marks[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            pass
    return marks


def main_ai_figure(argv: list) -> int:
    """python data_fig_vision_check.py IMAGE --ai-figure-spec SPEC.json [--report OUT.json]

    退出码：0 = PASS；1 = FAIL（调用方退回底稿）；2 = 无法判定（视觉模型不可用/回复不是 JSON）。
    报告另记送去核对的图的指纹 image_sha256 / pdf_sha256（见 _image_marks；判定、退出码不受影响）。
    """
    import argparse
    parser = argparse.ArgumentParser(prog="data_fig_vision_check.py")
    parser.add_argument("image")
    parser.add_argument("--ai-figure-spec", required=True)
    parser.add_argument("--report", default=None)
    parser.add_argument("--transcription", default=None,
                        help="看图模型不可用时，执行模型亲自看图抄下的文字 JSON；比对仍由本脚本确定性完成")
    args = parser.parse_args(argv)
    marks = _image_marks(args.image)        # 开始核对时就记：之后图再被改，比得出来

    def _write(report: dict) -> None:
        if args.report:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(json.dumps({**report, **marks}, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

    try:
        spec = json.loads(Path(args.ai_figure_spec).read_text(encoding="utf-8"))
        expected = [str(s) for s in spec.get("strings", []) if isinstance(s, str) and s.strip()]
        relations = [str(s).strip() for s in (spec.get("relations") or []) if isinstance(s, str) and s.strip()]
        allow_two_way = spec.get("allow_two_way") is True
        lang = "zh" if spec.get("lang") == "zh" else "en"     # 中文图（10-30）；美赛规格不写 lang，按英文
        axis = {"time_axis": True} if _time_axis(spec) else {}
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        print(f"SPEC_INVALID: {exc}")
        return 2
    if not expected:
        print("SPEC_INVALID: 图规格没有 strings")
        return 2
    prompt = ai_figure_prompt(relations, lang)
    if args.transcription:
        try:
            parsed = parse_ai_figure_reply(Path(args.transcription).read_text(encoding="utf-8"))
        except OSError as exc:
            print(f"TRANSCRIPTION_INVALID: {exc}")
            return 2
        if parsed is None or not parsed["texts"]:
            print("TRANSCRIPTION_INVALID: 需要 {\"texts\": [...], \"garbled\": [...], ...}")
            _write({"verdict": "UNAVAILABLE", "reasons": ["转写文件格式不对或为空"]})
            return 2
        report = {**ai_figure_verdict(expected, parsed, relations, allow_two_way, lang=lang, **axis),
                  "transcriber": "executor"}
        merge_colour_audit(report, read_colour_audit(Path(args.image)))
        _write(report)
        print(report["verdict"])
        for line in report["reasons"]:
            print(f"ISSUE: {line}")
        for line in report["warnings"]:
            print(f"WARN: {line}")
        return 0 if report["verdict"] == "PASS" else 1
    img_path = Path(args.image)
    colour = read_colour_audit(img_path) if img_path.exists() else None
    loaded = _load_image_b64(img_path) if img_path.exists() else None
    if loaded is None:
        print("READ_FAIL: cannot read image")
        _write({"verdict": "UNAVAILABLE", "reasons": ["图片读不了"]})
        return 2
    img_b64, mime = loaded
    failures = []
    deadline = time.monotonic() + _TOTAL_BUDGET
    for api_key, api_base, model in _vision_configs():
        if not api_key:
            continue
        if failures and time.monotonic() + _REQUEST_TIMEOUT > deadline:
            break
        try:
            reply = _call_with_retry(api_base, api_key, model, img_b64, mime, deadline, prompt=prompt)
        except VisionUnavailable as e:
            failures.append(e)
            print(f"Vision API error: {e}", file=sys.stderr)
            continue
        def ask(text: str, _base=api_base, _key=api_key, _model=model) -> str:
            return _call_with_retry(_base, _key, _model, img_b64, mime, deadline, prompt=text)

        def say(line: str, err: bool = False) -> None:
            print(line, file=sys.stderr) if err else print(line)
        report = review_ai_figure(reply, expected, relations, ask, allow_two_way=allow_two_way, model=model,
                                  lang=lang, say=say, **axis)
        if report["verdict"] == "UNAVAILABLE":
            if colour and colour.get("verdict") == "FAIL":
                break            # 文字没审成，但量色已经判了不通过：照不通过报（反正不能采用）
            _write(report)
            return 2
        merge_colour_audit(report, colour)
        _write(report)
        print(report["verdict"])
        for line in report["reasons"]:
            print(f"ISSUE: {line}")
        for line in report["warnings"]:
            print(f"WARN: {line}")
        return 0 if report["verdict"] == "PASS" else 1
    if colour and colour.get("verdict") == "FAIL":
        # 看图模型没审成，但量色核对已经没过：这张反正不能采用，直接按不通过报（退回重画），不必再亲眼转写
        report = merge_colour_audit({"verdict": "FAIL", "reasons": [], "warnings": [
            "看图模型没审成，文字和关系没核对（量色核对已经没过）"]}, colour)
        _write(report)
        print(report["verdict"])
        for line in report["reasons"]:
            print(f"ISSUE: {line}")
        for line in report["warnings"]:
            print(f"WARN: {line}")
        return 1
    _write({"verdict": "UNAVAILABLE", "reasons": [str(failures[-1]) if failures else "未配置视觉模型"]})
    if failures:
        print(f"VISION_UNAVAILABLE: 视觉模型已配置但暂时调用失败（{failures[-1]}）")
    else:
        print("NO_VISION_API: No vision-capable LLM configured (need EDITOR_AI_API_KEY or OPENAI_API_KEY)")
    return 2


_DOC_TYPE_THRESHOLDS = {
    "competition": 8.5,
    "journal": 8.5,
    "conference": 8.0,
    "thesis": 8.0,
    "report": 8.0,
    "poster": 7.0,
    "slides": 6.5,
    "presentation": 6.5,
    "draft": 6.5,
}


def _build_scored_prompt(doc_type: str, threshold: float) -> str:
    return (
        f"You are auditing a publication figure for target document type '{doc_type}' "
        f"(passing score threshold >= {threshold:.1f}/10, zero severe text/layout defects).\n"
        "Inspect carefully for: (1) clipped/truncated text or axis labels; (2) overlapping text, "
        "garbled/misspelled characters, or legends covering curves/bars; (3) unreadable low-contrast "
        "or grayscale-indistinguishable colors; (4) broken arrows, misaligned boxes, or empty panels.\n"
        "Respond STRICTLY with one JSON object (no markdown fences) containing:\n"
        '{"score": <0.0-10.0>, "verdict": "PASS"|"ISSUE", "issues": ["..."], "prompt_patch": "..."}\n'
        "Set verdict='PASS' ONLY if score >= threshold and issues is empty."
    )


def _parse_scored_reply(reply: str, threshold: float) -> dict:
    raw = (reply or "").strip()
    m = re.search(r"\{[\s\S]*\}", raw)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                score = float(obj.get("score", 0.0))
                score = max(0.0, min(10.0, score))
                issues = [str(x).strip() for x in (obj.get("issues") or []) if str(x).strip()]
                patch = str(obj.get("prompt_patch") or "").strip()
                if not patch and issues:
                    patch = "\n".join(f"- Fix: {iss}" for iss in issues[:6])
                verdict = "PASS" if (score >= threshold and not issues and str(obj.get("verdict", "PASS")).upper() == "PASS") else "ISSUE"
                return {"score": round(score, 2), "verdict": verdict, "issues": issues, "prompt_patch": patch}
        except Exception:
            pass
    # Fallback text parsing
    m_sc = re.search(r"(?:SCORE|评分|得分)\s*[:：=]\s*([0-9]+(?:\.[0-9]+)?)", raw, re.I)
    issues = [ln.strip() for ln in raw.splitlines() if re.match(r"^(?:ISSUE\s*\d*|问题\s*\d*)\s*[:：-]", ln.strip(), re.I)]
    if m_sc:
        score = max(0.0, min(10.0, float(m_sc.group(1))))
    else:
        score = 9.0 if (raw.upper().startswith("PASS") and not issues) else max(4.0, 8.0 - 1.2 * max(1, len(issues)))
    verdict = "PASS" if (score >= threshold and not issues) else "ISSUE"
    patch = "\n".join(f"- Fix: {iss}" for iss in issues[:6])
    return {"score": round(score, 2), "verdict": verdict, "issues": issues, "prompt_patch": patch}


def _review(img_b64: str, mime: str, prompt: str | None = None) -> str:
    """Call the configured vision model once (with transport retries); raise Unreviewable otherwise."""
    from vision_ledger import Unreviewable
    configs = [
        (os.environ.get("EDITOR_AI_API_KEY", ""),
         os.environ.get("EDITOR_AI_BASE_URL", ""),
         os.environ.get("EDITOR_AI_MODEL_ID", "gpt-4o")),
        (os.environ.get("OPENAI_API_KEY", ""),
         os.environ.get("OPENAI_BASE_URL", ""),
         os.environ.get("REVIEWER_MODEL_ID", "gpt-4o")),
    ]
    # Account-mode tickets are two route-scoped credentials for the same
    # payer/model, not independent providers.  Retrying the same image with
    # the second ticket after a transport/refusal error could create a second
    # paid request.  Key mode keeps its historical independent fallback.
    if configs[0][0].startswith(("mxtp_", "mxcp_")):
        configs = configs[:1]

    failures = []
    deadline = time.monotonic() + _TOTAL_BUDGET
    for api_key, api_base, model in configs:
        if not api_key:
            continue
        if failures and time.monotonic() + _REQUEST_TIMEOUT > deadline:
            break  # a slow first provider already used the time budget
        try:
            return _call_with_retry(api_base, api_key, model, img_b64, mime, deadline, prompt=prompt)
        except VisionUnavailable as e:
            failures.append(e)
            print(f"Vision API error: {e}", file=sys.stderr)
    if failures:
        raise Unreviewable(
            f"视觉服务暂时不可用（{failures[-1]}）",
            f"VISION_UNAVAILABLE: 视觉模型已配置但暂时调用失败（{failures[-1]}）。"
            "本图记为“视觉审查未完成”（不是通过）；网络或模型服务恢复后重跑本脚本即可，"
            "不要为此修改图或反复手动重试。",
            outage=True,
        )
    raise Unreviewable("未配置视觉模型", "NO_VISION_API: No vision-capable LLM configured (need EDITOR_AI_API_KEY or OPENAI_API_KEY) - figure NOT reviewed (recorded as unreviewed)")


def _args() -> tuple[Path | None, Path | None, str | None, str | None, bool]:
    """image [--source 原图] [--source-sha256 sha] [--doc-type competition|...] [--scored-json]."""
    args = list(sys.argv[1:])
    values = {}
    scored_json = False
    if "--scored-json" in args:
        args.remove("--scored-json")
        scored_json = True
    for flag in ("--source-sha256", "--source", "--doc-type"):
        if flag in args:
            at = args.index(flag)
            values[flag] = args[at + 1] if at + 1 < len(args) else None
            del args[at:at + 2]
    source = Path(values["--source"]) if values.get("--source") else None
    return (Path(args[0]) if args else None), source, values.get("--source-sha256"), values.get("--doc-type"), scored_json


def _ledger():
    try:
        from vision_ledger import Unreviewable, run_check
    except ImportError:
        print("UNREVIEWED: 缺少 vision_ledger.py（运行包不完整），本图视觉审查未完成")
        sys.exit(2)
    return Unreviewable, run_check

def main():
    if any(a == "--ai-figure-spec" or a.startswith("--ai-figure-spec=") for a in sys.argv[1:]):
        cleaned = []
        skip_next = False
        for a in sys.argv[1:]:
            if skip_next:
                skip_next = False
                continue
            if a == "--scored-json":
                continue
            if a == "--doc-type":
                skip_next = True
                continue
            if a.startswith("--doc-type="):
                continue
            cleaned.append(a)
        sys.exit(main_ai_figure(cleaned))
    img_path, source, digest, doc_type, scored_json = _args()
    if img_path is None:
        print("Usage: python data_fig_vision_check.py <image.png> [--source fig.pdf] [--doc-type competition] [--scored-json]")
        sys.exit(2)
    if not img_path.exists():
        print(f"File not found: {img_path}")
        sys.exit(2)
    Unreviewable, run_check = _ledger()

    if doc_type or scored_json:
        dtype = (doc_type or "competition").strip().lower()
        threshold = _DOC_TYPE_THRESHOLDS.get(dtype, 8.5)
        scored_box: dict = {}

        def scored_call() -> str:
            loaded = _load_image_b64(img_path)
            if loaded is None:
                raise Unreviewable("读不到图片", "READ_FAIL: cannot read image — 本图视觉审查未完成")
            reply = _review(loaded[0], loaded[1], prompt=_build_scored_prompt(dtype, threshold))
            parsed = _parse_scored_reply(reply, threshold)
            scored_box.update(parsed)
            if parsed["verdict"] == "PASS":
                return f"PASS\nSCORE: {parsed['score']}/10"
            lines = [f"SCORE: {parsed['score']}/10"] + [f"ISSUE {i+1}: {iss}" for i, iss in enumerate(parsed["issues"] or ["Below quality threshold"])]
            return "\n".join(lines)

        rc = run_check(img_path, "datafig", source, scored_call, digest=digest)
        if scored_json:
            if rc == 2:
                payload = {"score": None, "verdict": "UNREVIEWED", "doc_type": dtype, "threshold": threshold, "issues": [], "prompt_patch": ""}
            elif scored_box:
                payload = {"doc_type": dtype, "threshold": threshold, **scored_box}
            else:
                payload = {
                    "score": 9.0 if rc == 0 else 6.5,
                    "verdict": "PASS" if rc == 0 else "ISSUE",
                    "doc_type": dtype,
                    "threshold": threshold,
                    "issues": [] if rc == 0 else ["Cached vision check flagged issues"],
                    "prompt_patch": "",
                }
            print(json.dumps(payload, ensure_ascii=False))
        sys.exit(rc)

    def call() -> str:
        # 读取图片（超大图自动压缩，防超 vision API 单图限制）
        loaded = _load_image_b64(img_path)
        if loaded is None:
            raise Unreviewable("读不到图片", "READ_FAIL: cannot read image — 本图视觉审查未完成")
        return _review(*loaded)

    sys.exit(run_check(img_path, "datafig", source, call, digest=digest))


if __name__ == "__main__":
    main()
