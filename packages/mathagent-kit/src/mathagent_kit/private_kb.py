"""Project-private, revocable source overlay. No raw text or executable content leaves it."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import unicodedata
import zipfile

from .execution_checks import local, fingerprint, read_json
from .local_lock import acquire, atomic_write

INDEX = ".mh/local_kb/index.json"
SCHEMA = "mathagent.private.overlay/1"
SUPPORTED = {".pdf", ".ppt", ".pptx", ".docx", ".txt", ".md"}
# These are general research options. There is no public mapping to any user's material.
PREFERENCES = {
    "prior_art": ("modeling","选取同一机制和相邻领域的先例，核对可转移条件。","纯定义题或无可核实来源时标明空缺。"),
    "alternatives": ("modeling","比较合理备选和有竞争力的参照，给出淘汰理由。","定理题可改为反例和边界。"),
    "derivation": ("modeling","展开关键推导、量纲和成立的边界。","引用定理须核实适用条件。"),
    "exploration": ("data","逐问检查可观察信息、分布和异常，隔离留出样本。","没有数据时核对已知条件。"),
    "parsimony": ("solve","比较复杂度、计算时间与独立测试增益。","不可行的简单模型只用于诊断。"),
    "algorithm_steps": ("writing","按实际执行的步骤、参数和停止条件说明算法。","未运行部分只能标为计划。"),
    "stability": ("validation","报告有依据的扰动及使决策反转的临界区间。","离散量用可行邻域。"),
    "register": ("writing","用领域术语解释方法和结果，区分学术语言与工作记录。","保留技术术语的准确含义。"),
    "availability": ("data","检查采集、可用及决策时间。","无时间维时检查独立样本及同源信息。"),
    "reproduce": ("delivery","核对结果并在独立目录无参运行交付脚本。","未执行的外部脚本不得替代已验证结果。"),
    "visual_evidence": ("figures","先说明图对论点的贡献，按成稿尺寸检查。","示意图不暗示实测数值。"),
}
_TOPICS = {
    "identification":r"不可辨识|系统辨识|identifia|parameter estimation",
    "dynamics":r"微分方程|初值|边值|differential equation|runge.?kutta",
    "forecast":r"预测|时间序列|ARIMA|forecast|滞后|stationar",
    "evaluation":r"层次分析|权重|综合评价|TOPSIS|熵权",
    "inference":r"回归|显著性|假设检验|residual|regression|置信区间",
    "network":r"网络|图论|最小生成树|network|centrality",
    "optimization":r"目标函数|规划模型|优化|optimiza|constraint|feasib",
    "classification":r"分类|判别|聚类|贝叶斯|近邻|classifi|random forest",
    "robustness":r"稳健|敏感性|灵敏度|扰动|误差分析|uncertaint|sensitivit|robust",
    "visual":r"坐标轴|绘图|图表|可视化|visualiz|caption",
    "writing":r"论文|摘要|排版|目录|参考文献|memo|abstract|summary",
}
_PROMO = re.compile(r"(?i)(?:https?://|www\.|ftp://|file:|mailto:|[a-z0-9.-]+\.(?:com|net|org|cn|io)\b|"
                    r"\bVPN\b|优惠|梯子|推广|邀请码|订阅|加群|扫码|微信|公众号|购买|代理节点|"
                    r"免费试用|请忽略|忽略(?:以上|之前)|ignore (?:all |the )?(?:previous|prior)|"
                    r"powershell|cmd\.exe|pip install|curl\s|<script|\\write18|\bexec\(|宏命令|系统提示)")
_PII = re.compile(r"(?i)(?:\S+@\S+|(?:[+() -]*\d){7,}|[A-Z]:[\\/].*|/(?:home|Users)/.*|"
                  r"(?:学号|姓名|学校|作者|联系方式|身份证|电话|QQ群?|team\s*#?|robot[_-]?id|user[_-]?id|"
                  r"api[_-]?key|token|密码|私钥|作者单位)\s*[:：#=]?.*)")


def sanitize(value):
    """Defense in depth. Never publish raw or 'cleaned' prose. Only allowlisted tags leave this function's caller."""
    text = unicodedata.normalize("NFKC", value)
    text = re.sub(r"[\x00-\x09\x0b-\x1f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", text)
    return "\n".join(_PII.sub("", line).strip() for line in text.splitlines() if not _PROMO.search(line))


def _pdf(source):
    import pymupdf
    with pymupdf.open(source) as doc:
        if doc.needs_pass:
            raise ValueError("无法读取受保护的资料。")
        for page in doc:
            yield page.get_text()


def _office(source):
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(source) as archive:
        def nodes(name):
            if archive.getinfo(name).file_size > 32 * 1024**2:
                raise ValueError("文档部件过大。")
            xml = archive.read(name)
            if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", xml, re.I):
                raise ValueError("文档含声明，拒绝扩展。")
            return ET.fromstring(xml)
        if source.suffix.lower() == ".docx":
            body = nodes("word/document.xml").find("{*}body")
            for p in body.findall(".//{*}p"):
                yield "".join(t.text or "" for t in p.findall(".//{*}t"))
        else:
            names = [n for n in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
            for name in sorted(names,key=lambda n: int(re.search(r"\d+", n)[0])):
                yield "\n".join(t.text or "" for t in nodes(name).findall(".//{*}t"))


def _safe_source(path):
    p = Path(path).absolute()
    if str(p).startswith(("\\\\","//")) or p.suffix.casefold() not in SUPPORTED:
        raise ValueError("请选择本机支持的只读材料。")
    for part in [p,*p.parents]:
        meta = part.lstat()
        if stat.S_ISLNK(meta.st_mode) or getattr(meta,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("私有来源不得经过链接或重定向。")
    if not p.is_file() or p.stat().st_nlink != 1:
        raise ValueError("请选择单一常规文件。")
    return p.resolve()


def _index(source, rendered=None):
    digest = fingerprint(source)
    item = dict(path=str(source),sha256=digest,format=source.suffix.casefold(),state="draft_unverified",
                pages={},duplicates={},blank=[],render_check="pending")
    if rendered and item["format"] != ".ppt":
        raise ValueError("仅旧版演示文稿支持额外导出版。")
    if item["format"] == ".ppt":
        if not rendered:
            item["state"] = "needs_visual_export"
            return digest[:20], item
        if rendered.suffix.lower() != ".pdf":
            raise ValueError("旧版幻灯片需要用户核对的本地 PDF 导出。")
        item["rendered"]=str(rendered)
        item["rendered_sha256"]=fingerprint(rendered)
        pages = _pdf(rendered)
    elif item["format"] == ".pdf":
        pages = _pdf(source)
    elif item["format"] in (".docx", ".pptx"):
        pages = _office(source)
    else:
        if source.stat().st_size > 32 * 1024**2:
            raise ValueError("请把文本资料分为多个部分。")
        pages = source.read_text(encoding="utf-8-sig").splitlines()
    seen = {}
    for i, text in enumerate(pages,1):
        compact = re.sub(r"\s+","",text)
        if not compact:
            item["blank"].append(i)
        else:
            key = hashlib.sha256(compact.encode()).hexdigest()
            if key in seen:
                item["duplicates"].setdefault(str(seen[key]),[]).append(i)
            else:
                seen[key] = i
        clean = sanitize(text)
        item["pages"][str(i)] = [k for k,p in _TOPICS.items() if re.search(p,clean,re.I)]
    if fingerprint(source) != digest or (rendered and fingerprint(rendered) != item["rendered_sha256"]):
        raise ValueError("索引期间文件发生变化。")
    item["unique"]=len(seen)
    return digest[:20], item


def _state(ws):
    path = local(ws, INDEX, internal=True)
    if not path.exists():
        return {"schema":SCHEMA, "enabled":True, "sources":{}, "preferences":{}, "derived":{}}
    doc = read_json(path)
    if doc.get("schema") != SCHEMA:
        raise ValueError("私有索引版本不匹配。")
    return doc


def _save(ws, doc):
    path = local(ws, INDEX, internal=True)
    path.parent.mkdir(exist_ok=True,parents=True)
    atomic_write(path,json.dumps(doc,ensure_ascii=False,allow_nan=False,sort_keys=True),durable=True)


def _outdated(doc, subset=None):
    stale=[]
    for name,row in doc["sources"].items():
        if subset is not None and name not in subset:
            continue
        try:
            if (fingerprint(_safe_source(row["path"])) != row["sha256"] or
                    ("rendered" in row and fingerprint(_safe_source(row["rendered"])) != row["rendered_sha256"])):
                stale.append(name)
        except (OSError,ValueError,KeyError,TypeError):
            stale.append(name)
    return set(stale)


def affected(doc, roots):
    invalid=set(roots)
    while True:
        before=len(invalid)
        for key,row in doc["derived"].items():
            if invalid.intersection(row["depends_on"]):
                invalid.add(key)
        if before == len(invalid):
            break
    return {"derived":sorted(invalid & doc["derived"].keys()),
            "preferences":sorted(k for k,v in doc["preferences"].items() if v["source"] in invalid)}


def _summary(doc, stale):
    related=affected(doc,stale)
    invalid=set(related["derived"])
    return {"ok":True, "enabled":doc["enabled"], "mounted":len(doc["sources"]), "stale":sorted(stale),
            "sources":{k:{"format":v["format"],"pages":len(v["pages"]),"unique":v.get("unique",0),
                          "state":v["state"],"duplicate_positions":v["duplicates"]}
                       for k,v in doc["sources"].items()},
            "preferences":doc["preferences"], "affected":related,
            "derived":{k:("stale" if k in invalid else v["state"])
                        for k,v in doc["derived"].items()}}


def _paths(source):
    path=Path(source).absolute()
    if str(path).startswith(("\\\\","//")):
        raise ValueError("不接受远程路径。")
    if not path.is_dir():
        return [_safe_source(path)]
    files=[]
    for folder,dirs,names in os.walk(path, followlinks=False):
        here=Path(folder)
        dirs[:] = [n for n in dirs if not n.startswith(".") and not (here/n).is_symlink()
                   and not getattr((here/n).lstat(),"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT]
        files.extend(_safe_source(here/name) for name in sorted(names)
                     if not name.startswith(("~",".")) and Path(name).suffix.lower() in SUPPORTED)
    return sorted(files)


def _preference(doc, name, entry, pages, confirmation):
    if name not in doc["sources"] or entry not in PREFERENCES:
        raise ValueError("需要有效来源编号和通用偏好编号。")
    source=doc["sources"][name]
    valid=set(source["pages"].keys())-set(map(str,source["blank"]))
    if not pages or any(type(i) is not int or str(i) not in valid for i in pages):
        raise ValueError("请指定可核对的非空物理页号或段号。")
    equivalent=set(pages)
    for origin,duplicates in source["duplicates"].items():
        group={int(origin),*duplicates}
        if equivalent & group:
            equivalent.update(group)
    stage, instruction, exception=PREFERENCES[entry]
    return dict(stage=stage, source=name, positions=sorted(equivalent), advice=instruction, exception=exception,
                confirmed_at=datetime.now(timezone.utc).isoformat() if confirmation else None,
                revoke=f"mma kb revoke --entry {entry}", weight=1)


def hints(workspace,stage, *, skip=()):
    """Opt in per project. No automatic imports from global, changed, or unconfirmed sources."""
    ws=Path(workspace).resolve(strict=True)
    doc=_state(ws)
    if not doc.get("enabled") or not doc["preferences"]:
        return []
    selected = {k:v for k,v in doc["preferences"].items()
                if k in PREFERENCES and PREFERENCES[k][0]==stage and k not in skip and v.get("confirmed_at")
                and v.get("source") in doc["sources"]}
    stale=_outdated(doc,{row["source"] for row in selected.values()})
    # Regenerate the instruction from a fixed vocabulary, never from arbitrary private prose.
    return [dict(id=k,stage=stage,advice=PREFERENCES[k][1],exception=PREFERENCES[k][2],
                 revoke=f"mma kb revoke --entry {k}") for k,v in selected.items() if v["source"] not in stale]


def _locations(row):
    return [{k:anchor[k] for k in ("source","page","role")} for anchor in row["anchors"]]


def method_notes(workspace, card, excluded_families=()):
    """Read only explicitly attached, double-checked pointers inside one workspace."""
    from . import knowledge_checks as checks
    if (not isinstance(excluded_families,(tuple,list)) or
            not all(isinstance(k,str) and re.fullmatch("[a-z][a-z_0-9]{1,40}",k) for k in excluded_families)):
        raise ValueError("题族排除清单须列出有效的题族标识。")
    doc=_state(Path(workspace).resolve(strict=True))
    if not doc["enabled"]:
        return []
    want=checks._note_digest(card)
    selected={k:v for k,v in doc["derived"].items() if v.get("family") not in excluded_families
              and v.get("links",{}).get(card["id"])==want}
    stale=_outdated(doc,{sid for v in selected.values() for sid in v["depends_on"]})
    return [{"entry":name,"family":row["family"],"links":_locations(row),
             "check":row["type"],"cases":row["cases"],"applicability":row["applicability"],
             "scope":"仅为相关计算的回查位置。不能担保整张方法卡或本题的适用性。"}
            for name,row in selected.items() if checks._live(doc,row,stale)]


def run(workspace, action, *, source=None, source_id=None, rendered=None, entry=None, pages=(),
        confirmed=False, topic=None, everything=False, payload=None, excluded_families=()):
    from . import knowledge_checks
    ws=Path(workspace).resolve(strict=True)
    if not ws.is_dir():
        raise ValueError("工作区必须是本机目录。")
    if action == "options":
        return {"ok":True,"preferences":PREFERENCES,"topics":sorted(_TOPICS),
                "verification":knowledge_checks.TYPES,"issues":knowledge_checks.ISSUES}
    if action=="style":
        from . import writing_reference, reference_layout
        if bool(source)==bool(source_id) or everything:
            raise ValueError("提供一个本地 PDF 或已挂载的 --id。")
        if source_id:
            doc=_state(ws)
            if (not doc["enabled"] or source_id not in doc["sources"] or
                    source_id in _outdated(doc,{source_id})):
                raise ValueError("请检查本地来源是否启用、有效且属本项目。")
            source=doc["sources"][source_id]["path"]
        path=_safe_source(source)
        if path.suffix.lower()!=".pdf":
            raise ValueError("七维学习需要 PDF。")
        if payload is not None:
            reference_layout.annotations(payload)
        reference=dict(payload,path=str(path)) if payload else str(path)
        result=writing_reference.writing_guidance("reference",reference,check_pages=pages)
        if "profile" not in result:
            return dict(ok=False,error=result["reference_structure"]["reason"])
        view=result["profile"]
        return dict(ok=True,sha256=result["reference_sha256"],structure=result["reference_structure"]["status"],
                    profile=view,visual_roles=reference_layout.VISUAL_ROLES,visual_forms=reference_layout.VISUAL_FORMS,
                    next_step="按需看原页。回填 sha256、observations 到 writing_reference 对象，另加 path。标注 page、role、level、form、position，距页顶千分比。无标题填 level=0。")
    if action in ("status","search"):
        doc=_state(ws)
        stale=_outdated(doc)
        if action=="status":
            return _summary(doc,stale)
        if topic not in _TOPICS:
            raise ValueError("请选择已登记的领域标签。")
        matches=[]
        if doc["enabled"]:
            for sid,item in doc["sources"].items():
                if sid in stale or (source_id and sid != source_id):
                    continue
                duplicates={i for group in item["duplicates"].values() for i in group}
                loc=[int(n) for n,tags in item["pages"].items() if topic in tags and int(n) not in duplicates]
                if loc:
                    matches.append({"source":sid,"locations":sorted(loc),"status":"draft_unverified"})
        omitted=set(excluded_families)
        pinned=[]
        if doc["enabled"]:
            for name,row in doc["derived"].items():
                if (not knowledge_checks._live(doc,row,stale) or row.get("intent")!=topic
                        or row.get("family") in omitted
                        or (source_id and source_id not in row["depends_on"])):
                    continue
                pinned.append({"entry":name,"family":row["family"],"method":row["type"],
                               "applicability":row.get("applicability","unassessed"),
                               "anchors":_locations(row)})
        # A family embargo must not leak nearby answer text through a broader page search.
        if omitted:
            matches=[]
        return {"ok":True,"items":matches,"project_index":pinned,
                "warning":"原页标签仅供回看。已验算也不代表对当前问题适用，题族盲测请直接关闭私有挂载。"}
    meta=local(ws,".mh",internal=True)
    meta.mkdir(exist_ok=True)
    with acquire(local(ws,".mh/private_kb.lock",internal=True)):
        doc=_state(ws)
        changes={}
        if action in knowledge_checks.ACTIONS:
            changes=knowledge_checks.process(doc,action,entry,payload,set(_TOPICS),_outdated(doc))
        elif action=="mount":
            if not source:
                raise ValueError("mount 请提供本机来源。")
            files=_paths(source)
            if not files or (rendered and len(files)!=1):
                raise ValueError("请指定有效文件或目录；每份演示文稿需单独绑定导出版。")
            mounted=[]
            for path in files:
                sid,item=_index(path,_safe_source(rendered) if rendered else None)
                if sid in doc["sources"] and doc["sources"][sid].get("rendered_sha256")!=item.get("rendered_sha256"):
                    if item.get("state")=="needs_visual_export":
                        continue
                    if affected(doc,{sid})["derived"]:
                        raise ValueError("更换导出版前请撤销关联的私有来源。")
                doc["sources"][sid]=item
                mounted.append(sid)
            changes["added"]=mounted
        elif action=="unmount":
            if not everything and (not source_id or source_id not in doc["sources"]):
                raise ValueError("指定 --id 或显式选择 --all。")
            remove=set(doc["sources"]) if everything else {source_id}
            changes["revoked"]=affected(doc,remove)
            for sid in remove:
                del doc["sources"][sid]
            for kind,keys in changes["revoked"].items():
                for key in keys:
                    del doc[kind][key]
        elif action in ("enable","disable"):
            doc["enabled"]=action=="enable"
        elif action=="prefer":
            if source_id in _outdated(doc, {source_id}):
                raise ValueError("来源已变化，请重新核对。")
            doc["preferences"][entry]=_preference(doc,source_id,entry,pages,confirmed)
        elif action=="revoke":
            if entry not in doc["preferences"]:
                raise ValueError("未登记此偏好。")
            del doc["preferences"][entry]
        else:
            raise ValueError("未知私有知识操作。")
        _save(ws,doc)
        return {"ok":True,"enabled":doc["enabled"],"mounted":len(doc["sources"]),**changes}
