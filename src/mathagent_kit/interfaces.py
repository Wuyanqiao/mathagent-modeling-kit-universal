"""Generate the host-facing interfaces from the same capability definitions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import registry, visual, evidence


def add_intake_flags(parser):
    for q in registry.questions():
        flag = "--" + q["key"].replace("_","-")
        parse = json.loads if q["type"] in ("integer","boolean","object","string_list") else str
        parser.add_argument(flag, dest="answer_"+q["key"], type=parse, default=argparse.SUPPRESS,
                            help=q["label"] + (" (JSON)" if parse is json.loads else ""))
    for key in ("accepted_groups","accepted_fields","history_from","use_defaults","confirmed","allow_reinit"):
        parser.add_argument("--"+key.replace("_","-"), dest="answer_"+key, default=argparse.SUPPRESS,
                            type=str if key=="history_from" else json.loads)


def check():
    """Audit actual flags, tool schemas, installed indexes and generated entrypoints."""
    from . import cli, mcp_server, intake, paths
    from . import gallery, assets
    problems = []
    question_rows = intake.describe_intake()["questions"]
    questions = {q["key"]: q for q in question_rows}
    tools = {t["name"]:t["inputSchema"]["properties"] for t in mcp_server.TOOLS}
    parser = cli.build_parser()
    options = next(a for a in parser._actions if isinstance(a,argparse._SubParsersAction)).choices["intake"]
    flags = set(options._option_string_actions)
    for q in registry.questions():
        k = q["key"]
        if k not in questions or "--"+k.replace("_","-") not in flags:
            problems.append("intake/CLI: "+k)
        for name,field in (("get_startup_checklist","answers"),("init_workspace","intake")):
            prop = tools.get(name,{}).get(field,{}).get("properties",{}).get(k)
            if not prop or (prop.get("enum") and prop["enum"] != q["choices"]):
                problems.append(name+": "+k)
    menus = set()
    for q in question_rows:
        ids = q.get("gallery") or []
        menus.update([ids] if isinstance(ids,str) else ids)
    for section in sorted(set(gallery.SECTIONS)-menus):
        problems.append("gallery: "+section)
    for section in ("palettes","styles","illustrations","diagram_palettes","publishers"):
        page = gallery.browse(section,limit=100)
        choices = questions.get(page["field"],{}).get("choices") or []
        for row in page["items"]:
            if row["id"] not in choices:
                problems.append(section+": "+row["id"])
    for key in gallery.by_id("recipes"):
        category, n = key.split(" #")
        if not assets.get_recipe_code(category,n).get("thumb_path"):
            problems.append("recipe: "+key)
    for row in _skills():
        path = paths.KIT_ROOT / row["example"]
        if not path.is_file() or registry.skill_instructions() not in path.read_text(encoding="utf-8"):
            problems.append("skill: "+row["id"])
    from . import routing
    if list(paths.SKILLS_DIR.rglob("SKILL.md")) != [routing.entry_dir() / "SKILL.md"]:
        problems.append("Expected exactly one public skill")
    guides = set()
    for route in registry.browse("routes")["items"]:
        params = route["parameters"]
        if not route["available"] or not params["fields"]:
            problems.append("route: "+route["id"])
        guides.update(routing.entry_dir()/p for p in params["guides"] if p.endswith("GUIDE.md"))
    if guides != set(routing.entry_dir().rglob("GUIDE.md")):
        problems.append("Unreachable or missing module guides")
    for section,(_, name, _, _) in registry.SECTIONS.items():
        if name not in tools or not registry.ids(section):
            problems.append("registry: "+section)
    doc = paths.KIT_ROOT/"CAPABILITIES.md"
    if not doc.is_file() or doc.read_text(encoding="utf8") != registry.markdown():
        problems.append("CAPABILITIES.md is stale. Run scripts/build_capabilities.py")
    return {"ok":not problems,"startup_fields":len(questions),"mcp_tools":len(tools),
            "gallery_sections":len(menus),"missing":problems}


def _skills():
    return registry.browse("skills",limit=100)["items"]


def project_action(command, workspace, action, payload):
    from . import execution
    if not isinstance(workspace, (str, Path)) or not str(workspace).strip():
        return {"ok": False, "error": "请选择已确认的工作区。"}
    if command == "workflow":
        return execution.run(Path(workspace), action, payload)
    return evidence.run(Path(workspace), action, payload)


def tool_definitions():
    from . import execution
    tools = [{
        "name":"browse_capabilities",
        "description":"Read the capability registry and local availability. check=true audits the actual CLI, MCP, Skills and menu coverage.",
        "inputSchema":{"type":"object","additionalProperties":False,"properties":{
            "section":{"type":"string","enum":["overview",*registry.SECTIONS]},
            "query":{"type":"string"},"offset":{"type":"integer","minimum":0},
            "limit":{"type":"integer","minimum":1,"maximum":100},"check":{"type":"boolean"}}}
    },{
        "name":"inspect_visual",
        "description":"Inspect a user-selected local reference image, accessible palette choices or data/chart fit. Review the selection with the user. Does not write images.",
        "inputSchema":visual.INSPECT_SCHEMA,
    }]
    for name, module, description in (
        ("manage_execution", execution, "Inspect ready tasks with status, claim a lease before writing and complete with evidence. Approval requires explicit user confirmation. Resume after interruptions."),
        ("manage_evidence", evidence, "Use help for schemas. Register sources, independently compare logged trials, trace computed claims and review the manuscript. Audit stale artifacts.")):
        if name == "manage_execution":
            description += " For claim supply task and owner. For complete add lease. For approve send task, confirmed=true and rationale."
            actions = {"task":"string","task_id":"string","owner":"string","lease":"string",
                       "confirmed":"boolean","rationale":"string","outputs":"array","inputs":"array"}
        else:
            description += " design checks declared hypotheses, propose searches equations on fit and calibration splits, diagnose analyzes baseline failures and compare tests ablation evidence. verify recomputes raw domain checks. bind and render connect result files to the paper. quality and package check delivery."
            actions = {"require":"array","review":"boolean","id":"string","path":"string","subproblem":"string"}
        tools.append({"name":name,"description":description,"inputSchema":{
            "type":"object","additionalProperties":False,"required":["workspace","action"],
            "properties":{"workspace":{"type":"string","minLength":1},
                          "action":{"type":"string","enum":list(module.ACTIONS)},
                          **{k:{"type":v} for k,v in actions.items()},
                          "payload":{"type":"object","description":"Action-specific fields. Query status or help first. Do not repeat conflicting fields at top level."}}}})
    return tools
