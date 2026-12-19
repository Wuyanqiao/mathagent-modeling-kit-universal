"""Per-workspace simulator boundary. A local receipt chain is not platform authentication."""
from __future__ import annotations

from datetime import datetime, timezone
import base64
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import ssl
from urllib.parse import urlsplit

from .execution_checks import local, read_json, fingerprint
from .local_lock import acquire, atomic_write

LIVE, PROXY = "official_live", "local_surrogate"
MODES = (LIVE, PROXY)
# Only environment variable *names* from this namespace can be passed to the kit.
_AUTH = re.compile(r"MMA_SIM_[A-Z][A-Z0-9_]{1,63}")
_TOKEN = re.compile(r"(?i)(?:token|secret|access[_-]?token|private[_-]?key|apikey|api[_-]?key|passw(?:or)?d|authorization|cookie|"
                    r"bearer\s+\S+|sk-[a-z0-9_-]{12,}|robot[_-]?id|email|user[_-]?id|(?:https?|file)://)")
_SENSITIVE = re.compile(r"(?i)(?:robot|pilot|team|student|user)[\s_\\{}-]*(?:id|number)\b|(?:机器人|队伍|参赛队)编号")
_FIELD = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
_CASE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
_JSON_LIMIT = 2 * 1024 * 1024
_SCOPE = re.compile(r"离线代理|代理仿真|代理模型|本地替代模型|(?:offline |local )?surrogate\b", re.I)
_NO_OFFICIAL = re.compile(r"不(?:等于|是|代表|属于|构成|作为)|不能|不得|未经|非(?:正式|官方)|未(?:获|经|接入|提交)|"
                          r"not (?:an? )?(?:official|platform)|no official", re.I)
_OFFICIAL = re.compile(r"(?:官方|正式平台).{0,6}(?:成绩|通过率|成功率|得分|实测|排名|测试|分数)|"
                       r"official (?:score|rank|pass rate|tests?|results?)", re.I)


def _bytes(doc):
    return json.dumps(doc, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _now():
    return datetime.now(timezone.utc)


def _endpoint(value):
    try:
        parts = urlsplit(value)
        valid = (isinstance(value, str) and value.isascii() and len(value) <= 512 and
                 parts.scheme == "https" and parts.hostname and parts.username is None and
                 not parts.password and not parts.query and not parts.fragment and
                 parts.port in (None, 443) and re.fullmatch(r"[a-zA-Z0-9.-]+", parts.hostname) and
                 re.fullmatch(r"[a-zA-Z0-9_./-]*", parts.path) and ".." not in parts.path and
                 not _TOKEN.search(parts.path) and not re.search(r"[A-Za-z0-9_-]{32,}", parts.path) and
                 not re.search(r"[\x00-\x20\\?#]", value))
    except (TypeError, ValueError, AttributeError, UnicodeError):
        valid = False
    if not valid:
        raise ValueError("仅接受公开 HTTPS API 路径，不得包含账号、查询串、签名、非标准端口或凭据。")
    return parts


def validate(mode, config):
    if mode not in MODES or not isinstance(config, dict):
        raise ValueError("按已选择的仿真模式提供 simulation_contract。")
    if config.get("identity_policy") != "support_only":
        raise ValueError("确认 identity_policy=support_only，标识只保留在隔离原始存档中。")
    if mode == PROXY:
        scope = config.get("scope")
        if (set(config) != {"scope", "identity_policy"} or not isinstance(scope, str)
                or not 6 <= len(scope.strip()) <= 400 or _TOKEN.search(scope) or _OFFICIAL.search(scope)
                or re.search(r"[\x00-\x1f\\{}<>%$#]", scope)):
            raise ValueError("离线代理须明确适用条件和外推边界。不得写入来源标识、服务参数或凭据。")
        return {"scope": scope.strip(), "identity_policy": "support_only"}
    required = {"endpoint", "credential_env", "deadline", "quota", "identity_policy"}
    if required - config.keys() or config.keys() - (required | {"identity_env", "success_key", "receipt_key"}):
        raise ValueError("请提供公开接口、鉴权环境变量名、总配额、带时区截止时间、脱敏策略。禁止填写凭据值。")
    _endpoint(config["endpoint"])
    if any((not isinstance(config[k], str) or not _AUTH.fullmatch(config[k])) for k in ("credential_env", "identity_env") if k in config):
        raise ValueError("仅填写独立的 MMA_SIM_* 环境变量名称。")
    if config.get("identity_env") == config["credential_env"]:
        raise ValueError("身份变量与鉴权变量须分开。")
    if type(config["quota"]) is not int or not 1 <= config["quota"] <= 10**7:
        raise ValueError("调用总配额须为正整数。")
    for k in ("receipt_key", "success_key"):
        if k in config and (not isinstance(config[k], str) or not _FIELD.fullmatch(config[k]) or _TOKEN.search(config[k])):
            raise ValueError("回执字段名无效。")
    try:
        aware = datetime.fromisoformat(config["deadline"]).utcoffset() is not None
    except (TypeError, ValueError):
        aware = False
    if not aware:
        raise ValueError("官方截止时间必须是带时区的 ISO 日期时间。")
    return dict(config)


def _exclusive(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        data = _bytes(doc)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    return _digest(data)


def _config(answers):
    mode = answers.get("simulation_mode")
    config = validate(mode, answers.get("simulation_contract"))
    return mode, config, _digest(_bytes({"mode": mode, "config": config}))


def _folder(ws, mode):
    return local(ws, f"support/private/{mode}")


def _anchor(ws, mode):
    return local(ws, f".mh/simulation/{mode}.json", internal=True)


def _scan(ws, mode, contract, expected=None):
    root = _folder(ws, mode)
    anchor = _anchor(ws, mode)
    head = contract
    count = 0
    keys, events = set(), []
    if root.exists():
        names = sorted(root.iterdir())
        for path in names:
            local(ws, path.relative_to(ws).as_posix())
            if not path.is_file() or path.name != f"{len(events)+1:09}.json":
                raise ValueError("原始仿真记录不连续或存在未登记记录。")
            row = read_json(path)
            key = (row.get("subject"), row.get("case_id"))
            if row.get("previous") != head or row.get("mode") != mode:
                raise ValueError("仿真模式、合同或内容摘要链不符。")
            if row.get("event") == "request":
                if key in keys or (events and events[-1]["event"] == "request"):
                    raise ValueError("仿真请求存在重复或中断，需核对官方配额。")
                keys.add(key)
                count += 1
            elif (row.get("event") not in ("result", "error") or not events or
                  events[-1]["event"] != "request" or key != (events[-1]["subject"], events[-1]["case_id"])):
                raise ValueError("请求和回执未一一对应。")
            head = fingerprint(path)
            row["_path"] = path.relative_to(ws).as_posix()
            events.append(row)
    if anchor.is_file():
        if read_json(anchor) != {"head": head, "events": len(events), "contract": contract}:
            raise ValueError("仿真存档被修改、截断或写入中断。请从独立备份复核，不能自动清零。")
    elif events:
        raise ValueError("仿真存档缺少独立摘要。")
    if expected and expected != head:
        raise ValueError("与提供的独立校验值不一致。")
    return events, head, count


def _record(ws, mode, contract, n, head, event):
    dest = _folder(ws, mode) / f"{n:09}.json"
    digest = _exclusive(dest, dict(event, previous=head, mode=mode, timestamp=_now().isoformat()))
    anchor = _anchor(ws, mode)
    anchor.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(anchor, _bytes({"head":digest, "events":n, "contract":contract}), durable=True)
    return digest


def _post(config, payload, token):
    """Resolve once, refuse private addresses and redirects. Preserve TLS hostname validation."""
    target = _endpoint(config["endpoint"])
    info = socket.getaddrinfo(target.hostname, 443, type=socket.SOCK_STREAM)
    if not info or any(not ipaddress.ip_address(v[4][0]).is_global for v in info):
        raise ValueError("端点不可用于公开平台。")
    tls = ssl.create_default_context()
    client = http.client.HTTPSConnection(target.hostname, timeout=20, context=tls)
    try:
        addr = info[0][4]
        with socket.create_connection((addr[0], 443), timeout=20) as raw:
            client.sock = tls.wrap_socket(raw, server_hostname=target.hostname)
            if _now() >= datetime.fromisoformat(config["deadline"]):
                raise ValueError("官方截止时间已到。")
            client.request("POST", target.path or "/", body=payload, headers={
                "Content-Type":"application/json", "Authorization":"Bearer " + token, "Accept":"application/json"})
            resp = client.getresponse()
            return resp.status, resp.read(_JSON_LIMIT + 1)
    finally:
        client.close()


def _parse_response(raw, status, config, token, case_id):
    if len(raw) > _JSON_LIMIT or (token and token.encode() in raw):
        return {"event":"error", "reason":"oversized_or_sensitive", "response_sha256":_digest(raw)}
    from .evidence import _loads
    try:
        data = _loads(raw.decode("utf8"))
    except (ValueError, UnicodeError):
        data = None
    # Never put headers or echoed credentials in the evidence store.
    if re.search(rb'(?i)"(?:authorization|cookie|password|token|api[_-]?key|access_token|secret)"\s*:', raw):
        return {"event":"error", "reason":"sensitive_response", "response_sha256":_digest(raw)}
    body = {"response_b64":base64.b64encode(raw).decode(), "http_status":status}
    if not 200 <= status < 300 or not isinstance(data, dict):
        return {**body,"event":"error","reason":"http_or_json"}
    passed = data.get(config.get("success_key", "success"))
    receipt = data.get(config.get("receipt_key", "receipt_id"))
    if (type(passed) is not bool or not isinstance(receipt, str) or not receipt.strip()
            or data.get("case_id",case_id) != case_id):
        return {**body, "event":"error", "reason":"ambiguous_receipt"}
    return {**body, "event":"result", "success":passed, "receipt_id":receipt}


def scope_text(answers):
    mode, config, _ = _config(answers)
    if mode == LIVE:
        return "官方回执须由参赛者独立确认，未取得回执的提交不计为有效测试。"
    if str(answers.get("paper_language", "")).lower() in ("en", "english"):
        return f"Local surrogate only ({config['scope']}). These are not official results."
    return f"离线代理模型仅适用于{config['scope']}，结果不代表官方成绩。"


def run(ws, answers, p):
    mode, cfg, contract = _config(answers)
    op = p.get("operation", "status")
    if op not in ("status", "record", "submit", "materialize"):
        raise ValueError("operation 选 status、record、submit 或 materialize。")
    if op == "status":
        rows, head, count = _scan(ws,mode,contract,p.get("expected_head"))
        report = dict(ok=True, mode=mode, attempts=count, contract=contract, head=head, scope=scope_text(answers),
                      errors=sum(r["event"]=="error" for r in rows), pending=bool(rows and rows[-1]["event"]=="request"),
                      note="请另存 head。摘要可发现变更，不能证明平台身份，也不能取代独立归档。")
        if mode == LIVE:
            report.update(remaining=max(0,cfg["quota"]-count), expired=_now() >= datetime.fromisoformat(cfg["deadline"]),
                          credentials_present=all(bool(os.getenv(cfg[k])) for k in ("credential_env","identity_env") if k in cfg))
        return report
    subject = p.get("subproblem")
    if not isinstance(subject, str) or not re.fullmatch(r"q[1-9]\d{0,4}", subject):
        raise ValueError("请提供 qN 题号。")
    if answers.get("problem_scope","all") != "all" and subject[1:] not in answers["problem_scope"].split(","):
        raise ValueError("题号超出授权范围。")
    with acquire(local(ws, ".mh/simulation.lock",internal=True)):
        rows, head, count = _scan(ws, mode, contract)
        if rows and rows[-1]["event"] == "request":
            raise ValueError("上次调用中断，先人工核对实际用量与存档，禁止自动重试。")
        if op == "materialize":
            return _materialize(ws,answers,subject,rows,head)
        key = p.get("case_id")
        if not isinstance(key, str) or not _CASE.fullmatch(key) or any(
                r["case_id"] == key and r["subject"] == subject for r in rows):
            raise ValueError("每次尝试须使用未登记的匿名场景编号。")
        body = p.get("request")
        if not isinstance(body,dict) or len(_bytes(body)) > _JSON_LIMIT or _TOKEN.search(_bytes(body).decode()):
            raise ValueError("只接受不含标识、凭据或网址的有限 JSON 对象。")
        token = ""
        if mode == LIVE:
            if op != "submit" or p.get("confirmed") is not True or p.get("contract") != contract:
                raise ValueError("实测须用户另行授权，并绑定当前 status 的 contract。")
            if os.getenv("MATHAGENT_OFFLINE","").lower() in {"1","true","yes","on"}:
                raise ValueError("离线模式不能提交。")
            if count >= cfg["quota"] or _now() >= datetime.fromisoformat(cfg["deadline"]):
                raise ValueError("配额或官方截止时间不允许本次请求。")
            token = os.getenv(cfg["credential_env"],"")
            if not token or not token.isascii() or not token.isprintable() or token in _bytes(body).decode():
                raise ValueError("请在宿主安全配置独立凭据。")
            if "identity_env" in cfg:
                identity = os.getenv(cfg["identity_env"])
                if not identity or not identity.strip() or identity in (token, key):
                    raise ValueError("身份配置缺失或与匿名场景号冲突。")
                body = dict(body, robot_id=identity)
        elif op != "record" or type(p.get("success")) is not bool:
            raise ValueError("代理仅接受本地 record 和明确布尔结果。")
        else:
            source = local(ws, p.get("path"))
            if not source.relative_to(ws).as_posix().startswith("results/local_surrogate/"):
                raise ValueError("本地代理的原始结果必须位于 results/local_surrogate/。")
            result = read_json(source)
            if result.get("case_id") != key or result.get("success") is not p["success"] or result.get("source") != "surrogate":
                raise ValueError("代理场景与真实本地记录不一致。")
            dependency = {"input":source.relative_to(ws).as_posix(), "sha256":fingerprint(source)}
        origin = {"subject":subject,"case_id":key}
        data = _bytes(body)
        # Consume the attempt before I/O. A transport failure cannot free quota.
        head = _record(ws,mode,contract,len(rows)+1,head,dict(origin,event="request",
                       request_b64=base64.b64encode(data).decode()))
        if mode == LIVE:
            try:
                code, raw = _post(cfg,data,token)
                outcome = _parse_response(raw, code, cfg, token, key)
            except (OSError, ValueError, http.client.HTTPException, UnicodeError, RuntimeError):
                outcome = {"event":"error","reason":"network_or_protocol"}
        else:
            outcome = {**dependency,"event":"result","success":p["success"]}
        head = _record(ws,mode,contract,len(rows)+2,head,dict(origin,**outcome))
        return dict(ok=outcome["event"]=="result", mode=mode, attempt=count+1, head=head,
                    success=outcome.get("success"), reason=outcome.get("reason"), scope=scope_text(answers))


def _assessment(ws, answers, subject, rows):
    relevant = [r for r in rows if r["subject"] == subject]
    outcomes = [r for r in relevant if r["event"] == "result"]
    live = answers["simulation_mode"] == LIVE
    if not outcomes or len(outcomes)*2 != len(relevant):
        raise ValueError("请先补齐每次请求的有效回执。不得把通信失败当作正式比赛结果或静默排除。")
    if live and len({r["receipt_id"] for r in outcomes}) != len(outcomes):
        raise ValueError("正式回执重复。")
    for row in outcomes:
        if not live and fingerprint(local(ws,row["input"])) != row["sha256"]:
            raise ValueError("本地代理原始输出已更改。")
    cases = [{"case_id":r["case_id"],"success":r["success"]} for r in outcomes]
    return {"kind":"simulation", "source":"official" if live else "surrogate", "episodes":cases,
            "reported_rate":sum(c["success"] for c in cases)/len(cases)}, relevant


def _materialize(ws, answers, subject, rows, head):
    data, relevant = _assessment(ws,answers,subject,rows)
    mode = answers["simulation_mode"]
    filename = f"results/{mode}/{subject}_summary.json"
    path = local(ws,filename)
    path.parent.mkdir(parents=True,exist_ok=True)
    atomic_write(path,_bytes(data))
    scope = scope_text(answers)
    ledger = {"scope": scope, "mode":mode, "subject":subject, "assessment_sha256":fingerprint(path),
              "abstract":scope, "conclusion":scope,
              "figure_caption_prefix":"离线代理模型" if mode == PROXY else "平台实测（来源待独立确认）"}
    meta = local(ws,f".mh/simulation/{subject}_scope.json",internal=True)
    atomic_write(meta,_bytes(ledger))
    return {"ok":True, "head":head, "scope":scope, "binding":ledger, "verification":{
        "subproblem":subject, "path":filename, "inputs":[r["_path"] for r in relevant],
        "id":f"sim_{subject}_{_digest(_bytes(relevant))[:12]}"}}


def verify(files, answers, subject, sample, payload):
    """Validate every attempt and evidence hash, never trust self-labelled origin."""
    mode, cfg, contract = _config(answers)
    rows, _, _ = _scan(files.ws,mode,contract)
    expected, source = _assessment(files.ws,answers,subject,rows)
    names = [r["_path"] for r in source]
    if (payload["path"] != f"results/{mode}/{subject}_summary.json" or payload.get("inputs") != names
            or _bytes(sample) != _bytes(expected)):
        raise ValueError("只可验证当前模式生成的全量汇总及原始存档，不能改写来源或移除失败案例。")
    for name in names:
        files.read(name)
    for r in source:
        if "input" in r:
            files.read(r["input"])
    return {"log_files":names, "log_review":"matched", "matched_episodes":len(expected["episodes"]),
            "scope":scope_text(answers), "simulation_mode":mode, "contract":contract,
            "provenance":"身份由用户独立核实。代理结果只支持已声明的场景。"}


def scope_findings(ws, answers, *, compiled=False):
    """Check the active manuscript including captions. Never return leaked identifiers."""
    from .science_audit import Inputs
    if answers.get("simulation_mode") not in MODES:
        return []
    mode, cfg, contract = _config(answers)
    subject_rows, _, _ = _scan(ws,mode,contract)
    private = set()
    for row in subject_rows:
        if row["event"] == "request" and mode == LIVE:
            identifier = json.loads(base64.b64decode(row["request_b64"])).get("robot_id")
            if identifier:
                private.add(identifier)
    issues = []
    def issue(code, part):
        finding = {"code":code, "part":part}
        if finding not in issues:
            issues.append(finding)
    def check(text, at, required=False):
        flat = re.sub(r"\s+", " ", text)
        if _SENSITIVE.search(flat) or any(token in flat for token in private):
            issue("simulation_identity_leak", at)
        if mode != PROXY:
            return
        for sentence in re.split(r"[。！？!?\n]|\.(?:\s+|$)", text):
            for claim in _OFFICIAL.finditer(sentence):
                before = sentence[max(0,claim.start()-28):claim.end()]
                if not _NO_OFFICIAL.search(before):
                    issue("surrogate_as_official", at)
        if required and not _SCOPE.search(flat):
            issue("missing_surrogate_scope", at)
    rows = Inputs(ws).claims()
    text = "\n".join(row.text for row in rows)
    check(text,"body",True)
    if mode == PROXY:
        abstract = re.search(r"(?is)(?:\\begin\{(?:abstract|summary)\}|(?:^|\n)[ #*]*(?:摘\s*要|abstract|summary)\b)(.*?)(?:\\end\{(?:abstract|summary)\}|\\?keywords?|关键词|\\section|(?:\n#{1,6}\s)|\Z)", text)
        conclusion = re.search(r"(?is)(?:\\(?:sub)*section\*?\{[^}\n]*(?:结论|总结|conclusions?)[^}]*\}|(?:^|\n)#+[^\n]*(?:结论|总结|conclusions?)[^\n]*)(.*?)(?:\\section|(?:\n#{1,6}\s)|\Z)", text)
        for title, match in (("abstract",abstract),("conclusion",conclusion)):
            if match:
                check(match[1],title,True)
            else:
                issue("locate_surrogate_section", title)
        for i, cap in enumerate(re.finditer(r"\\caption(?:\[[^\]]+\])?\{((?:[^{}]|\{[^{}]*\})*)\}|!\[([^\]]*)\]\(", text),1):
            value = cap[1] or cap[2] or ""
            # Scheme and data-collection figures need not be labelled as simulation results.
            if re.search(r"仿真|模拟|通过率|成功率|测试|得分|试验|成绩|轨迹|模拟器|simulation|pass rate|score|trajectory|trial",value,re.I):
                check(value,f"caption:{i}",True)
        if not _NO_OFFICIAL.search(text) or re.sub(r"\s+","",cfg["scope"]) not in re.sub(r"\s+","",text):
            issue("missing_surrogate_boundary", "body")
    if compiled:
        import pymupdf
        import zipfile
        import xml.etree.ElementTree as ET
        for name in ("paper/main.pdf","paper/main.docx"):
            path = local(ws,name)
            if not path.is_file():
                continue
            if path.suffix == ".pdf":
                with pymupdf.open(path) as doc:
                    rendered = "\n".join(page.get_text() for page in doc)
            else:
                with zipfile.ZipFile(path) as doc:
                    xml = ET.fromstring(doc.read("word/document.xml"))
                    rendered = "\n".join("".join(node.itertext()) for node in xml.iter() if node.tag.endswith("}p"))
            check(re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])","",rendered),name,True)
    return issues
