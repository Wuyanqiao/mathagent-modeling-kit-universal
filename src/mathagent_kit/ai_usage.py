"""Record observed operations separately from disclosed model assistance.

No background tracing. The host must explicitly identify model-assisted work.
No arguments, prompts, URLs, account names, paths or credentials in the journal.
"""
from __future__ import annotations

import collections
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re

from . import __version__
from .evidence import _digest, _loads, _only, _path, _string
from .execution_checks import fingerprint
from .local_lock import acquire, append_line, atomic_write

LOG = ".mh/ai_usage_log.jsonl"
ASSIST = {"literature", "data", "model", "code", "statistics", "figure", "writing", "review", "translation", "other"}
SENSITIVE = re.compile(
    r"(?i)(?:[a-z]:[\\/]|(?:^|\s)(?:[~./\\]|[\w.-]+[/\\])(?:[\w.-]+[/\\])+|"
    r"https?://|www\.|@|\.mh[\\/]|_utils[\\/]|(?:token|api[_-]?key|password|secret|authorization|Bearer)\s*[:= ]|"
    r"\b(?:sk|pk|tok|key)-[\w-]{6,}|\b(?:1\d{10}|\d{15,18}X?)\b|(?:姓名|学号|队号|邮箱|电话|单位|住址)[：: ]|"
    r"(?:队员|指导教师|学院|大学|中学|教授|老师)[：: ]|<[^>]*>|!\[|\]\(|\x00)"
)
LABELS = {
    "before_references": "参考文献之前单列 AI 工具使用声明。有使用时另将详情 PDF 放在支撑材料内。",
    "report_end_if_used": "如有使用，在正文与文献表标注，并将独立使用报告放在同一 PDF 最后。仅报告不计入论文页数。",
    "attribute_at_use": "针对实际使用位置分别标注。分析结果附近写明来源，辅助编程在程序开头注释。按题面核对是否另交输入和处理方法。",
    "separate_if_used": "核对当届规定的正文标注和独立说明文件。",
}
NO_DEFAULT = "核对当前届次规则和题面。未确认前仅供整理，不能据此判定允许或豁免。"


def _clean(value, field, limit=360):
    text = _string(value, field)
    if (len(text)>limit or SENSITIVE.search(text) or "\\" in text
            or re.search(r"[\u202a-\u202e\u2066-\u2069]",text)):
        raise ValueError("请删除路径、身份、链接和凭据，提供脱敏简述。字段 "+field)
    return text


def _files(ws):
    return _path(ws,LOG), _path(ws,".mh/ai_usage.lock")


def _rows(log):
    rows=[]
    previous=None
    if log.is_file():
        with log.open(encoding="utf8") as f:
            for line in f:
                row=_loads(line)
                if (not isinstance(row,dict) or row.get("previous")!=previous or
                        row.get("sha256")!=_digest({k:v for k,v in row.items() if k!="sha256"})):
                    raise ValueError("使用记录不连续或被修改，请保留原件重新核对。")
                rows.append(row)
                previous=row["sha256"]
    return rows


def _save(log,rows,kind,**values):
    row=dict(previous=rows[-1]["sha256"] if rows else None,
             at=datetime.now(timezone.utc).isoformat(),kind=kind,**values)
    row["sha256"]=_digest(row)
    append_line(log,json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(",",":")))
    return row


# Only event names and kinds. A Python invocation proves neither code generation
# nor personal inspection. Passive status calls do not change project files.
OBSERVE = {
    "review_start":"external_requested","vision_check_figure":"vision_requested",
    "search_literature":"literature","arxiv":"literature","scholar":"literature",
    "figure-gen-image":"image_requested","vision-check":"vision_requested","review-start":"external_requested",
    "review-run":"external_requested","compile_paper":"compile","compile":"compile","docx-export":"export",
    "export_docx":"export","run_python_script":"run","exp":"experiment","manage_experiments":"experiment",
    "init_workspace":"intake_recorded","init":"intake_recorded","figure_studio":"graphics","figure":"graphics",
    "record_modeling_decision":"decision_recorded","select_figure_variant":"choice_recorded",
    "workflow":"task","manage_execution":"task","manage_evidence":"evidence","evidence":"evidence",
}


def observe(workspace,channel,command,action=""):
    kind=OBSERVE.get(command)
    if not workspace or not kind or channel not in ("cli","mcp"):
        return
    if action in ("help","status","next","audit","trace","context","ai_usage","menu","sample","build_status"):
        return
    if action=="approve":
        kind="approval_recorded"
    elif action=="scout":
        kind="literature"
    if not isinstance(action,str) or not re.fullmatch("[a-z_]{1,36}",action):
        action=""
    ws=Path(workspace).resolve()
    spec=_path(ws,".mh/writing_spec.json")
    if not spec.is_file():
        return
    answers=(_loads(spec.read_text(encoding="utf-8-sig")).get("intake") or {})
    if (answers.get("confirmed") is not True or answers.get("ai_disclosure") not in
            ("record","template","verify")):
        return
    log,lock=_files(ws)
    with acquire(lock):
        _save(log,_rows(log),"observed",channel=channel,command=command,action=action,
              function=kind,kit=__version__)


def _location(ws,path,roots):
    f=_path(ws,path)
    if f.relative_to(ws).parts[0] not in roots or not f.is_file() or f.stat().st_nlink!=1:
        raise ValueError("仅可引用项目内现有的相关作品。")
    return f


def _reported(ws,p,rows):
    _only(p,{"op","id","tool","model","stage","use","interaction","adoption","verification","files",
             "provider","release","where","dialogue","supersedes","reviewed_for_privacy"})
    if p.get("reviewed_for_privacy") is not True:
        raise ValueError("确认拟公开的简述已移除敏感信息。")
    event_id=_string(p.get("id"),"id")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,44}",event_id) or p.get("stage") not in ASSIST:
        raise ValueError("提供匿名活动标识和支持的使用阶段。")
    events=_active(rows)
    if any(event_id==r.get("id") for r in rows):
        raise ValueError("活动标识已存在，修改请用新编号并写 supersedes。")
    supersedes=p.get("supersedes")
    if supersedes and supersedes not in events:
        raise ValueError("待更新的使用活动不存在。")
    values={k:_clean(p.get(k),k,90 if k in {"tool","model","provider","release"} else 400)
            for k in ("tool","model","use","interaction","adoption","verification","where","provider","release")
            if k not in {"provider","release"} or p.get(k)}
    if "release" in values:
        date.fromisoformat(values["release"])
    files=p.get("files",[])
    if not isinstance(files,list) or (not files and p["stage"]=="code"):
        raise ValueError("辅助编程必须引用实际文件，其他用途可提供空列表。")
    bindings={}
    for rel in files:
        roots={"code","submission_code"} if p["stage"]=="code" else {"paper","code","results","submission_code","figures","input"}
        f=_location(ws,rel,roots)
        if p["stage"]=="code" and f.suffix.lower() not in {".py",".m",".jl",".cpp",".r",".ipynb",".java",".c",".rs"}:
            raise ValueError("请登记受辅助的实际源码。")
        bindings[_digest(f.relative_to(ws).as_posix())]=fingerprint(f)
    dialogue=p.get("dialogue")
    if dialogue:
        f=_location(ws,dialogue,{"disclosure"})
        _dialogue(f)
        values["dialogue"]={"file":_digest(f.relative_to(ws).as_posix()),"sha256":fingerprint(f)}
    return dict(id=event_id,stage=p["stage"],files=bindings,supersedes=supersedes,**values)


def _active(rows):
    events={}
    for row in rows:
        if row["kind"]=="reported":
            events.pop(row.get("supersedes"),None)
            events[row["id"]]=row
    return events


def _dialogue(f):
    if f.suffix.lower()!=".json" or f.stat().st_size>5*1024*1024:
        raise ValueError("交互材料用本地 JSON，单件最多 5 MiB。")
    turns=_loads(f.read_text(encoding="utf-8-sig"))
    if not isinstance(turns,list) or not turns:
        raise ValueError("请列出需要披露的问答。")
    for item in turns:
        if not isinstance(item,dict) or set(item)!={"query","output"} or any(
                not isinstance(t,str) or not t.strip() or SENSITIVE.search(t) for t in item.values()):
            raise ValueError("交互含敏感信息或缺 query/output。请由队员在本地处理，勿自动删改原文。")
    return turns


def _lookup(ws,events):
    """Only inspect known paths, indexed by digest so names don't enter the journal."""
    wanted={k for item in events.values() for k in item["files"]}
    wanted.update(item["dialogue"]["file"] for item in events.values() if "dialogue" in item)
    index={}
    if wanted:
        for name in ("code","submission_code","figures","results","paper","input","disclosure"):
            root=_path(ws,name)
            if not root.is_dir():
                continue
            for file in root.rglob("*"):
                key=_digest(file.relative_to(ws).as_posix())
                if key in wanted:
                    index[key]=_location(ws,file.relative_to(ws).as_posix(),{name})
    return index


def _snapshot(ws,spec,rows):
    rules=spec.get("official_rules") or {}
    policy=rules.get("ai_disclosure")
    ctx=rules.get("context") or {}
    used=ctx.get("ai_used")
    events=_active(rows)
    index=_lookup(ws,events)
    verified={r["event"] for r in rows if r["kind"]=="team_check"}
    pending=[]
    turns={}
    missing=[]
    if not rules.get("sources",{}).get("ai_disclosure") or rules.get("unresolved"):
        pending.append("edition_or_requirements_unverified")
    if used is None:
        pending.append("confirm_use_with_team")
    elif used and not events:
        pending.append("tool_model_and_use_missing")
    elif not used and events:
        pending.append("reported_assistance_conflicts_with_nonuse")
    if not used and any(r.get("function") in {"external_requested","vision_requested","image_requested"} for r in rows):
        pending.append("check_requests_against_nonuse")
    for key,event in events.items():
        if event["sha256"] not in verified:
            pending.append(key+".team_check")
        if policy=="attribute_at_use":
            if not {"provider","release"} <= event.keys():
                pending.append(key+".provider_and_release")
        for path,sha in event["files"].items():
            f=index.get(path)
            if not f or fingerprint(f)!=sha:
                pending.append(key+".artifact_changed")
            elif event["stage"]=="code" and policy=="attribute_at_use":
                with f.open(encoding="utf-8-sig",errors="replace") as fp:
                    header="\n".join(fp.readline(1024) for _ in range(16))
                if not all(event.get(k) and event[k] in header for k in ("tool","model","provider","release")):
                    pending.append(key+".source_header")
        if info:=event.get("dialogue"):
            f=index.get(info["file"])
            if f is None or fingerprint(f)!=info["sha256"]:
                pending.append(key+".dialogue_changed")
            else:
                turns[key]=_dialogue(f)
        elif policy=="report_end_if_used" and event["stage"]!="translation":
            missing.append(key)
    exposures=[r["sha256"] for r in rows if r["kind"]=="observed" and r.get("function") in
               ("external_requested","vision_requested","image_requested")]
    basis=_digest(dict(rules=rules,events=events,confirmed=sorted(verified),external=exposures))
    return dict(events=events,turns=turns,pending=sorted(set(pending)),missing=missing,basis=basis,
                used=used,policy=policy,edition=ctx.get("year"),fit=LABELS.get(policy,NO_DEFAULT))


def _indent(text):
    # Indented code blocks preserve reviewed wording without activating Markdown.
    return "\n".join("    "+line for line in text.splitlines())


def _draft(state):
    used,policy=state["used"],state["policy"]
    values=state["events"]
    instructions=[state["fit"]]
    pages={}
    if used is not True:
        if used is False and policy=="before_references" and not values:
            pages["statement"]="## AI工具使用声明\n\n本参赛队在竞赛过程中未使用任何AI工具。"
            instructions.append("请由参赛队对照当届原文核实非使用声明的措辞。")
        else:
            instructions.append("先请全队逐项确认实际使用情况。空记录不能证明没有使用。")
        return pages,instructions
    if not values:
        instructions.append("请补录宿主、嵌入助手、自动补全和外部服务的实际使用，再起草声明。")
        return pages,instructions
    uses="、".join(dict.fromkeys(r["use"] for r in values.values()))
    if policy=="before_references":
        pages["statement"]=f"## AI工具使用声明\n\n本参赛队在竞赛过程中使用了AI工具，主要用于{uses}，详细使用情况见支撑材料。"
        instructions.append("按本届规定措辞复核正文声明和详情 PDF。两者分别归入论文和支撑包。")
    if policy=="report_end_if_used":
        lines=["# Report on Use of AI Tools"]
        instructions.append("每项在正文与参考文献对应。核实须披露的完整问答、补全和翻译记录，勿以简述冒充原文。")
        for n,(key,r) in enumerate(values.items(),1):
            lines.extend([f"## {n}. {r['tool']} ({r['model']})", r["use"]+" — "+r["where"],
                          r["interaction"], r["adoption"], r["verification"]])
            for i,pair in enumerate(state["turns"].get(key,[]),1):
                lines.extend([f"Query {i}",_indent(pair["query"]),f"Output {i}",_indent(pair["output"])])
        pages["report"]="\n\n".join(lines)
    elif policy=="attribute_at_use":
        for n,(key,r) in enumerate(values.items(),1):
            if not r.get("release") or not r.get("provider"):
                instructions.append(key+" 需提供开发机构和版本发布日期。")
                continue
            details="，".join(r[k] for k in ("tool","model","provider","release"))
            name=f"note-{n}"
            if r["stage"]=="code":
                pages[name]=f"本程序在人工智能工具辅助下完成。所用工具为{details}。"
                instructions.append(name+" 由队员按相应语言写成开头注释，重新执行后更新引用文件版本。")
            elif r["stage"] in ("statistics","data","figure"):
                pages[name]=f"{r['where']}参考了人工智能工具的输出。所用工具为{details}。{r['adoption']}"
                instructions.append(name+" 放在该项结果前后，核对与原始资料和计算相符。")
            else:
                pages[name]=f"{r['where']}使用{details}辅助完成{r['use']}。"
                instructions.append(name+" 核对实际引用，模型与公式应给出推导或可靠出处。")
    else:
        lines=["# AI工具使用详情"]
        for i,r in enumerate(values.values(),1):
            lines.extend([f"## {i}. {r['tool']}（{r['model']}）",
                          f"{r['where']}。{r['use']}。{r['interaction']}",
                          r["adoption"],r["verification"]])
        pages["details"]="\n\n".join(lines)
    return pages,instructions


def _make(ws,state):
    root=_path(ws,".mh/disclosure/"+state["basis"])
    root.mkdir(parents=True,exist_ok=True)
    pages,tips=_draft(state)
    names={}
    for title,text in pages.items():
        file=_path(root,title+".md")
        if not file.exists():
            atomic_write(file,text.strip()+"\n")
        elif file.read_text(encoding="utf8")!=text.strip()+"\n":
            raise ValueError("已存在经过编辑的草稿，请保留队员的原有文件，另存后再生成。")
        names[file.relative_to(ws).as_posix()]=fingerprint(file)
    if "details" in pages and state["policy"]=="before_references":
        detail=_typeset_details(root,pages["details"])
        names[detail.relative_to(ws).as_posix()]=fingerprint(detail)
    return {"drafts":names,"instructions":tips,"state":"review_required",
            "warning":"仅供参赛队在本地核对，不能自动签署、提交或据此保证合规。"}


def _paper(ws):
    file=_path(ws,"paper/main.pdf")
    return fingerprint(file) if file.is_file() else None


def run(ws,spec,p):
    op=p.get("op","status")
    log,lock=_files(ws)
    with acquire(lock):
        rows=_rows(log)
        if op=="record":
            values=_reported(ws,p,rows)
            item=_save(log,rows,"reported",**values)
            return dict(ok=True,event=item["sha256"],state="team_review_needed")
        if op=="confirm":
            _only(p,{"op","event","human_reviewed","method"})
            active=_active(rows)
            if p.get("human_reviewed") is not True or not any(p.get("event")==r["sha256"] for r in active.values()):
                raise ValueError("由队员逐项审查后再确认当前活动内容。")
            receipt=_save(log,rows,"team_check",event=p["event"],method=_clean(p.get("method"),"method"))
            return dict(ok=True,acknowledgement=receipt["sha256"],note="记录宿主转述的队员确认，无法认证签名人。")
        if op not in ("status","draft","approve"):
            raise ValueError("使用 record、confirm、draft、approve 或 status。")
        state=_snapshot(ws,spec,rows)
        paper=_paper(ws)
        if paper and op in ("approve","status") and (spec.get("official_rules",{}).get("context") or {}).get("mode")=="official":
            state["pending"]+=check_presentation(ws,state)
        approved=bool(paper and not state["pending"] and any(
            r["kind"]=="team_acceptance" and r["basis"]==state["basis"] and r["paper"]==paper for r in rows))
        public={k:v for k,v in state.items() if k not in {"events","turns"}}
        public.update(observed=dict(collections.Counter(r["function"] for r in rows if r["kind"]=="observed")),
                      events={k:r["sha256"] for k,r in state["events"].items()},team_attested=approved,
                      note="运行记录只说明工具活动。模型参与和人工确认须如实补录，宿主不能认证签名人。")
        if op=="approve":
            _only(p,{"op","basis","paper","human_reviewed","all_tools_reported","interaction_policy_checked",
                     "manual_review","requirements_reviewed"})
            if (not paper or p.get("paper")!=paper or p.get("basis")!=state["basis"] or state["pending"] or
                    any(p.get(k) is not True for k in ("human_reviewed","all_tools_reported","requirements_reviewed")) or
                    (state["missing"] and p.get("interaction_policy_checked") is not True)):
                raise ValueError("请由队员核实整篇 PDF、外部工具、必要交互原文及当届规定，确认项不得留空。")
            _save(log,rows,"team_acceptance",basis=state["basis"],paper=paper,method=_clean(p.get("manual_review"),"manual_review"))
            public["team_attested"]=True
        else:
            _only(p,{"op"})
            if op=="draft":
                public.update(_make(ws,state))
        return dict(ok=True,paper=paper,**public)


def _typeset_details(root,text):
    """Produce a review copy only. No change to the manuscript or submitted archive."""
    import fitz
    import html
    f=_path(root,"AI工具使用详情.pdf")
    if not f.is_file():
        chunks=[]
        for paragraph in text.split("\n\n"):
            tag="h1" if paragraph.startswith("# ") else "h2" if paragraph.startswith("## ") else "p"
            chunks.append(f"<{tag}>"+html.escape(paragraph.lstrip("# ")) + f"</{tag}>")
        style="""body {font-family: serif; font-size: 11.5pt; line-height: 1.6; color: #263339;}
h1 {font-size: 18pt; font-weight: bold; text-align: center; margin-bottom: 18pt;}
h2 {font-size: 14pt; color: #14435a; margin: 18pt 0 4pt;}
p {margin: 5pt 0;}"""
        media=fitz.paper_rect("a4")
        inner=fitz.Rect(72,66,media.width-72,media.height-70)
        story=fitz.Story(html="".join(chunks),user_css=style)
        with story.write_with_links(lambda n,filled:(media,inner,None)) as doc:
            for i,page in enumerate(doc,1):
                page.insert_text((media.width/2-4,media.height-36),str(i),fontsize=9)
            doc.set_metadata({})
            doc.subset_fonts()
            atomic_write(f,doc.tobytes(garbage=4,deflate=True))
    with fitz.open(f) as doc:
        content="".join(p.get_text() for p in doc)
        norm=lambda s:re.sub(r"\s+","",s).replace("ﬁ","fi").replace("ﬂ","fl")
        if not all(norm(line.lstrip("# ")) in norm(content) for line in text.split("\n\n")):
            raise ValueError("详情页文本与已登记简述不符，须人工检查排版。")
    return f


def check_presentation(ws,state):
    """Check declared placement on final, visible pages and avoid TOC false positives."""
    import fitz
    import importlib.util
    from . import paths
    path=_path(ws,"paper/main.pdf")
    if not path.is_file():
        return ["rendered_paper_missing"]
    with fitz.open(path) as doc:
        pages=[page.get_text(sort=True) for page in doc]
    if not pages or not any(page.strip() for page in pages):
        return ["unreadable_paper"]
    text="\n".join(p for p in pages if not re.search(r"(?mi)^\s*(?:目\s*录|(?:table of )?contents)\s*$",p))
    policy=state["policy"]
    issues=[]
    if policy=="before_references":
        flat=re.sub(r"[ \t]","",text)
        statement=re.search(r"(?mi)^(?:(?:[一二三四五六七八九十\d]+)[.、]?)?AI工具使用声明[：:]?\s*$",flat)
        references=re.search(r"(?m)^(?:\d+[.、]?)?参考文献\s*$",flat)
        if not statement or not references or statement.end()>=references.start():
            issues.append("statement_before_references")
        else:
            passage=flat[statement.end():references.start()]
            if state["used"] and not ("支撑材料" in passage and "使用" in passage and "未使用" not in passage):
                issues.append("check_stated_assistance")
            if state["used"] is False and not re.search(r"未使用(?:任何)?AI",passage,re.I):
                issues.append("check_nonuse_statement")
    elif policy=="report_end_if_used" and state["used"]:
        # Share the same physical-page boundary as the contest checker.
        spec=importlib.util.spec_from_file_location("mma_competition",paths.VENDOR_SCRIPTS_DIR/"contest_preset_compliance_check.py")
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        start=module._ai_start(pages)
        if start is None:
            issues.append("trailing_report_missing")
        else:
            body="\n".join(pages[:start])
            appendix=re.sub(r"\s+","","\n".join(pages[start:])).casefold()
            if not re.search(r"(?mi)^\s*(?:[IVX\d]+[.]?\s+)?(?:references|bibliography)\s*$",body):
                issues.append("check_inline_and_references")
            for key,r in state["events"].items():
                if not all(re.sub(r"\s+","",r[k]).casefold() in appendix for k in ("tool","model")):
                    issues.append(key+".missing_in_report")
    elif policy=="attribute_at_use" and state["used"]:
        body=re.sub(r"\s+","",text).casefold()
        for key,r in state["events"].items():
            if r["stage"] in ("statistics","data","figure"):
                if not all(r.get(k) and re.sub(r"\s+","",r[k]).casefold() in body for k in ("tool","model","provider")):
                    issues.append(key+".check_notes_by_results")
    return issues
