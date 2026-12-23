#!/usr/bin/env python3
"""TikZ 图视觉自检 — 调 vision LLM 检查 TikZ 编译结果是否有重叠/截断等问题。

用法:
  python _utils/tikz_vision_check.py <image.png> [--source fig.pdf]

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
import ssl
from trusted_gateway_config import verified_tls_context
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

# 打包运行时是嵌入版 Python（带 ._pth），不会把脚本所在目录放进导入路径：
# 同目录的 vision_ledger 要自己加上，否则每张图都会被记成"没审成"。
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

# 只拦硬伤（11-18 用户定）。以前七条里有四条是观感（间距匀不匀、有没有大片空白、对齐、美不美观），每条都按“有问题”
# 拦：11-18 小白真跑美赛 A 题，一张电路图每一版都被挑出五六条“留白偏大、间距不均、不够紧凑”，改一版又挑出别的，
# 一小时看满 4 个版本、来回改了 73 分钟还没过。现在让看图模型自己把问题分两类：读者会看不到、看不清、看错的写
# ISSUE（必须改），不影响读懂的观感写 NOTE（只提醒，vision_ledger 不把它算成问题）。哪条算硬伤由模型按这条原则判，
# 这里不列关键词规则。
PROMPT = (
    "这是一张学术论文里用 TikZ 画的图（流程图、架构图、技术路线图，或者几何、受力、光路、电路这类示意图）。"
    "把你看到的问题分成两类。\n\n"
    "【硬伤】读者会看不到、看不清或看错内容的问题，必须改图，每条写成一行 ISSUE：\n"
    "1. 文字被截断、超出节点边框或画布，或者文字之间、文字与连线或边框互相压住，看不清；\n"
    "2. 节点互相重叠，盖住了内容；\n"
    "3. 连线画错：穿过节点或文字、有一端悬空没接上、箭头方向明显画反，"
    "或者标注看不出属于哪条线、哪个元件；\n"
    "4. 公式或符号残缺、乱码，图形有明显的渲染异常；\n"
    "5. 内容画到了画布外面，被裁掉。\n\n"
    "【观感】不影响读懂、只是不够好看的地方，只作提醒、不要求改图，每条写成一行 NOTE：\n"
    "间距不均、留白偏多或偏少、布局不够紧凑或左右不均衡、对齐略有偏差、并列节点大小不一、"
    "断行不好看、标注离得稍远、线宽或配色不够统一、整体不够美观，等等。\n\n"
    "拿不准算哪一类，就问自己“读者会不会因此看错或看不清”：会，写 ISSUE；不会，写 NOTE。"
    "不要把观感写成 ISSUE，也不要为了凑条数去挑。\n\n"
    "回答格式：\n"
    "没有硬伤：第一行只写一个词 PASS；有观感提醒就接着逐条写 NOTE，没有就不写。\n"
    "有硬伤：逐条列出具体位置和问题；观感提醒照样用 NOTE 另列：\n"
    "ISSUE 1: [位置] [问题描述]\n"
    "ISSUE 2: [位置] [问题描述]\n"
    "NOTE 1: [位置] [提醒]\n"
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
                     deadline: float) -> str:
    global _effort_refused
    account_mode = "MODEX_ACCOUNT_DIRECT" in os.environ
    attempts = 0
    while True:
        attempts += 1
        try:
            return _call_vision(api_base, api_key, model, image_b64, mime, timeout=_REQUEST_TIMEOUT)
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


def _call_vision(api_base: str, api_key: str, model: str,
                 image_b64: str, mime: str, timeout: int = _REQUEST_TIMEOUT) -> str:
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
                {"type": "text", "text": PROMPT},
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


def _review(img_b64: str, mime: str) -> str:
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
            return _call_with_retry(api_base, api_key, model, img_b64, mime, deadline)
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


def _args() -> tuple[Path | None, Path | None, str | None]:
    """image [--source 原图] [--source-sha256 送审那一刻原图的 SHA-256]."""
    args = list(sys.argv[1:])
    values = {}
    for flag in ("--source-sha256", "--source"):
        if flag in args:
            at = args.index(flag)
            values[flag] = args[at + 1] if at + 1 < len(args) else None
            del args[at:at + 2]
    source = Path(values["--source"]) if values.get("--source") else None
    return (Path(args[0]) if args else None), source, values.get("--source-sha256")


def _ledger():
    try:
        from vision_ledger import Unreviewable, run_check
    except ImportError:
        print("UNREVIEWED: 缺少 vision_ledger.py（运行包不完整），本图视觉审查未完成")
        sys.exit(2)
    return Unreviewable, run_check

def main():
    img_path, source, digest = _args()
    if img_path is None:
        print("Usage: python tikz_vision_check.py <image.png> [--source fig.pdf]")
        sys.exit(2)
    if not img_path.exists():
        print(f"File not found: {img_path}")
        sys.exit(2)
    Unreviewable, run_check = _ledger()

    def call() -> str:
        # 读取图片（超大图自动压缩，防超 vision API 单图限制）
        loaded = _load_image_b64(img_path)
        if loaded is None:
            raise Unreviewable("读不到图片", "READ_FAIL: cannot read image — 本图视觉审查未完成")
        return _review(*loaded)

    sys.exit(run_check(img_path, "tikz", source, call, digest=digest))


if __name__ == "__main__":
    main()
