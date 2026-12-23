#!/usr/bin/env python3
"""reviewer_client.py — 调用外部 LLM 进行评审（替代 Codex MCP）

环境变量:
    OPENAI_API_KEY      — API Key（必填）
    MODEX_SIGNED_GATEWAY_CONFIG — 由父进程传入、经本工具验签的网关配置
    REVIEWER_MODEL_ID   — 模型名，如 gpt-4o（可选，默认 gpt-4o）

用法:
    # 单次评审
    python reviewer_client.py --prompt "请评审这份论文..."

    # 从文件读取 prompt
    python reviewer_client.py --prompt-file prompt.txt

    # 从 stdin 读取
    echo "请评审..." | python reviewer_client.py

    # 多轮对话（自动保存/恢复上下文）
    python reviewer_client.py --prompt "第一轮评审..." --thread-file review_thread.json
    python reviewer_client.py --prompt "根据修改重新评审..." --thread-file review_thread.json

    # 添加 system prompt
    python reviewer_client.py --system "你是一个资深ML审稿人" --prompt "..."
"""
import argparse
import hashlib
from pathlib import Path
import http.client
import json
import os
import ssl
# Embedded Python can resolve an unrelated module of the same name from site-packages.
# Load the kit's own client transport beside this program, including workspace copies.
import importlib.util
_transport_spec = importlib.util.spec_from_file_location("mathagent_reviewer_transport",
                                                        Path(__file__).with_name("trusted_gateway_config.py"))
_transport = importlib.util.module_from_spec(_transport_spec)
_transport_spec.loader.exec_module(_transport)
verified_tls_context = _transport.verified_tls_context
import sys
import time
from urllib.parse import urlparse

# 网关/网络的瞬时故障（502、断连、限流）在几小时的长步骤里很常见。以前一次失败
# 就退出，技能随即改用"自己给自己审稿"，外部评审悄悄失效。
_TRANSIENT_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529})
_RETRY_DELAYS = (5, 15)
# 只重试"很快就失败"的请求：一次已经耗时很久的请求再重试，会拖过调用它的 Bash 时限。
_FAST_FAILURE_SECONDS = 90


class ReviewerHTTPError(RuntimeError):
    def __init__(self, status: int, body: str, retry_after: str = ""):
        super().__init__(f"API 返回 HTTP {status}: {body[:1000]}")
        self.status, self.body, self.retry_after = status, body, retry_after


def _retry_safe(exc: Exception, account_mode: bool) -> bool:
    """Key mode retries transient failures; account mode replays only a POST
    that provably never reached the provider (the local proxy already retried
    those it could prove), so an unknown dispatch is never billed twice."""
    if isinstance(exc, ConnectionRefusedError):
        return True
    if isinstance(exc, ReviewerHTTPError):
        if account_mode:
            return exc.status == 429 or "not_dispatched" in exc.body
        return exc.status in _TRANSIENT_STATUS
    if account_mode:
        return False
    return isinstance(exc, (OSError, http.client.HTTPException))


def call_api(base_url: str, api_key: str, model: str,
             messages: list, timeout: int = 600) -> str:
    """调用 OpenAI 兼容的 Chat Completions API"""
    parsed = urlparse(_transport.api_url("/v1/chat/completions", base_url=base_url))
    if (parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in
                                         {"127.0.0.1","localhost","::1"})):
        raise ValueError("外部审稿服务要求 HTTPS。")
    scheme = parsed.scheme or "https"
    host = parsed.hostname
    port = parsed.port or (443 if scheme == "https" else 80)

    if not host:
        raise RuntimeError(f"无法解析 Base URL: {base_url}")

    path = parsed.path

    payload = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
    }, ensure_ascii=False)
    payload_bytes = payload.encode("utf-8")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json; charset=utf-8",
        "Content-Length": str(len(payload_bytes)),
    }

    conn = None
    try:
        if scheme == "https":
            ctx = verified_tls_context()
            ctx.check_hostname = True
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            conn = _transport.https_connection(host, port, timeout=timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)

        conn.request("POST", path, payload_bytes, headers)
        res = conn.getresponse()
        data = res.read()

        if res.status != 200:
            raise ReviewerHTTPError(res.status, data.decode("utf-8", errors="replace"),
                                    res.getheader("Retry-After", "") or "")

        result = json.loads(data.decode("utf-8"))
        if "choices" in result and len(result["choices"]) > 0:
            return result["choices"][0]["message"]["content"]

        raise RuntimeError(f"API 响应格式错误: {json.dumps(result)[:500]}")
    finally:
        if conn:
            conn.close()


def call_api_with_retry(base_url: str, api_key: str, model: str,
                        messages: list, timeout: int = 600) -> str:
    account_mode = "MODEX_ACCOUNT_DIRECT" in os.environ
    attempts = 0
    while True:
        attempts += 1
        started = time.monotonic()
        try:
            return call_api(base_url, api_key, model, messages, timeout=timeout)
        except Exception as exc:
            if (attempts > len(_RETRY_DELAYS)
                    or time.monotonic() - started > _FAST_FAILURE_SECONDS
                    or not _retry_safe(exc, account_mode)):
                raise
            delay = _RETRY_DELAYS[attempts - 1]
            retry_after = getattr(exc, "retry_after", "")
            if retry_after.isdigit():
                delay = max(delay, min(int(retry_after), 60))
            print(f"评审 API 暂时失败（第 {attempts} 次）：{exc}；{delay} 秒后自动重试",
                  file=sys.stderr, flush=True)
            time.sleep(delay)


def load_thread(path: str) -> list:
    """加载对话历史"""
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def save_thread(path: str, messages: list):
    """保存对话历史"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)


# 自动审稿把这次是谁审的写在审稿记录（AUTO_REVIEW.md）开头一行（11-04 c 方案 C69）：外部审稿模型 / 积分账号另开一次调用 /
# 写稿模型自审。只有带了 --review-doc 才写：别的技能也调这个脚本，不碰它们的文件
REVIEWER_LINE = "> 本次审稿："


# 上一次审稿留下的那一行算不算这一次的：REVIEW_STATE.json（auto-review-loop 每轮写）是“进行中”、24 小时以内的才是同一次
_STATE_FRESH_SECONDS = 24 * 3600


def _same_run(doc: str) -> bool:
    """审稿记录旁边的 REVIEW_STATE.json 说这一轮审稿还在进行（status=in_progress、24 小时以内）：开头那一行是这一次的，
    接着补；没有这个文件、已经 completed、或者是一天前没跑完的：开头那一行是上一次留下的，整行换掉（11-04 审查补修：
    以前重跑时“本次审稿”会把上一次的审稿人也列上）。"""
    state = os.path.join(os.path.dirname(os.path.abspath(doc)), "REVIEW_STATE.json")
    try:
        with open(state, encoding="utf-8") as f:
            data = json.load(f)
        mtime = os.path.getmtime(state)
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict) or str(data.get("status") or "") != "in_progress":
        return False
    return time.time() - mtime < _STATE_FRESH_SECONDS


def note_reviewer(doc: str, who: str) -> None:
    """在审稿记录开头写这一行；这一次已经写过就把这次的说法补在后面（一样的不重复写），是上一次留下的就整行换掉；
    别的内容、BOM、换行都照原文件。先写临时文件再换上（中途断电、被杀不会把审稿记录截断）。写不了不影响审稿本身。"""
    if not doc or not who:
        return
    tmp = ""
    try:
        try:
            with open(doc, "rb") as f:
                raw = f.read()
        except FileNotFoundError:
            raw = b""
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = (raw[3:] if bom else raw).decode("utf-8")
        newline = "\r\n" if "\r\n" in text else "\n"
        first, _sep, rest = text.partition("\n")
        if first.rstrip("\r").startswith(REVIEWER_LINE):
            said = [part for part in first.rstrip("\r")[len(REVIEWER_LINE):].split("；") if part]
            if not _same_run(doc):
                said = []                  # 上一次审稿留下的：这次的换上去
            if who in said:
                return
            text = REVIEWER_LINE + "；".join([*said, who]) + newline + rest
        else:
            text = REVIEWER_LINE + who + newline + (newline + text if text else "")
        tmp = f"{doc}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write((chr(0xFEFF) if bom else "") + text)
        os.replace(tmp, doc)
        tmp = ""
    except (OSError, UnicodeError):
        pass
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description="调用外部 LLM 进行评审")
    parser.add_argument("--request-file", help=argparse.SUPPRESS)
    parser.add_argument("--request-hash", help=argparse.SUPPRESS)
    parser.add_argument("--prompt", help="评审 prompt（直接传入文本）")
    parser.add_argument("--prompt-file", help="从文件读取 prompt")
    parser.add_argument("--thread-file", help="多轮对话文件路径（自动保存/恢复上下文）")
    parser.add_argument("--system", help="System prompt", default="")
    parser.add_argument("--timeout", type=int, default=600, help="请求超时秒数（默认600）")
    parser.add_argument("--review-doc", default="",
                        help="自动审稿的审稿记录（AUTO_REVIEW.md）：在它开头写一行这次是谁审的")
    args = parser.parse_args()

    if os.getenv("MATHAGENT_OFFLINE","").casefold() in {"1","true","yes","on"}:
        parser.error("离线模式不调用外部评审。")
    request = None
    if args.request_file:
        data = Path(args.request_file).read_bytes()
        if not args.request_hash or hashlib.sha256(data).hexdigest()!=args.request_hash:
            parser.error("评审请求内容已改变。")
        request = json.loads(data.decode("utf-8"))
        args.thread_file, args.review_doc, args.system = request["thread"], request["report"], request["system"]
        if isinstance(request["content"],list) and (args.thread_file or args.review_doc):
            parser.error("盲审必须使用独立会话。")

    # 读取环境变量
    api_key = os.environ.get("OPENAI_API_KEY", "")
    base_url = os.environ.get("OPENAI_BASE_URL", "")
    model = os.environ.get("REVIEWER_MODEL_ID", "gpt-4o")
    # 积分模式：同一个积分账号里的模型另开一次调用审（不是写稿那一路的上下文）
    reviewer = (f"积分账号里的模型（{model}）" if "MODEX_ACCOUNT_DIRECT" in os.environ
                else f"外部审稿模型 {model}")

    if not api_key:
        note_reviewer(args.review_doc, "外部评审未配置，尚未独立审稿")
        print("错误: 未设置 OPENAI_API_KEY 环境变量。请在 MH Agent 设置页面配置审稿者 Agent 的 API Key。",
              file=sys.stderr)
        sys.exit(1)

    # 获取 prompt
    prompt = ""
    if request is not None:
        prompt = request["content"]
    elif args.prompt:
        prompt = args.prompt
    elif args.prompt_file:
        with open(args.prompt_file, "r", encoding="utf-8") as f:
            prompt = f.read()
    elif not sys.stdin.isatty():
        prompt = sys.stdin.read()
    else:
        print("错误: 请通过 --prompt、--prompt-file 或 stdin 提供评审内容。", file=sys.stderr)
        sys.exit(1)

    if not prompt or (isinstance(prompt,str) and not prompt.strip()):
        print("错误: prompt 为空。", file=sys.stderr)
        sys.exit(1)

    # 构建消息列表
    messages = []

    # 加载已有的对话历史（多轮）
    if args.thread_file:
        messages = load_thread(args.thread_file)

    # 如果是新对话且有 system prompt，添加到开头
    if not messages and args.system:
        messages.append({"role": "system", "content": args.system})

    # 添加用户消息
    messages.append({"role": "user", "content": prompt})

    # 调用 API
    try:
        # Blind packets can be costly. Never retry or send a partial batch without authorization.
        invoke = call_api if isinstance(prompt,list) else call_api_with_retry
        response = invoke(base_url, api_key, model, messages, timeout=args.timeout)
        if not isinstance(response,str) or not response.strip():
            raise ValueError("empty review")
    except Exception as e:
        note_reviewer(args.review_doc, f"{reviewer} 未完成，不能作为独立评审")
        print(f"评审 API 调用失败: {e}", file=sys.stderr)
        sys.exit(1)
    note_reviewer(args.review_doc, reviewer + ("另开一次调用审" if "MODEX_ACCOUNT_DIRECT" in os.environ else ""))

    # 保存 assistant 回复到对话历史
    messages.append({"role": "assistant", "content": response})
    if args.thread_file:
        save_thread(args.thread_file, messages)

    # 输出结果
    print(response)


if __name__ == "__main__":
    main()
