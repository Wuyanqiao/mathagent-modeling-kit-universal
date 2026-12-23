"""Task-specific discovery for the one public agent skill."""
from . import paths

ENTRY = "math-modeling-orchestrator"


def entry_dir():
    return paths.SKILLS_DIR / "pack-modeling-core" / ENTRY


# Each route exposes only applicable groups and specific additional fields.
# Guides are alternatives to read on demand, not a list of mandatory steps.
ROUTES = {
    "full": ("完整竞赛或继续已有项目", "", "*", ""),
    "analysis": ("审题、统计选题、方法推荐", "comp-prob-analysis comp-stats-topic comp-modeling",
                 "task_and_deliverables modeling_and_validation", "data_source deliverables literature_mode"),
    "solve": ("数据处理、编程求解、独立验证", "comp-code comp-modeling comp-stats-analysis",
              "data_and_ingest modeling_and_validation execution_and_compute", "problem_scope deliverables code_delivery"),
    "plot": ("独立绘图、配色、Nature 数据图", "paper-figure nature-figure",
             "figures_and_visualization", "data_source editable_pptx vision_qc_mode deliverables"),
    "diagram": ("流程图、架构图、插画、三维机制图", "paper-figure-html paper-figure-drawio mermaid-diagram",
                "diagrams", "figure_reference figure_format figure_language ai_diagram_opt_in vision_qc_mode deliverables"),
    "writing": ("撰写论文及套用模板", "comp-paper-zh comp-paper-en comp-paper-huawei-zh comp-paper-zh-docx "
                "comp-paper-en-docx comp-paper-huawei-zh-docx format-profile docx-template-map",
                "writing", "preset contest_year problem_scope literature_mode claim_trace deliverables"),
    "review": ("独立审稿、校验论文、检查证据", "quality-check docx-format-check",
               "", "preset contest_year paper_sections reviewer_mode submission_check qa_gate_mode claim_trace impact_audit deliverables"),
    "compile": ("编译、格式检查和交付", "comp-compile-zh comp-compile-en docx-format-check format-profile",
                "", "preset template_path compile_mode submission_check deliverables"),
}


def records(questions):
    for task, (label, names, groups, fields) in ROUTES.items():
        guides = ([f"modules/{name}/GUIDE.md" for name in names.split()]
                  or ["references/full-workflow.md"])
        if task in ("full", "solve", "analysis", "review"):
            guides.extend(("references/verification.md", "references/research.md"))
        if task in ("full", "solve", "analysis", "compile"):
            guides.append("references/project-options.md")
        if task in ("full", "review", "writing"):
            guides.append("references/review.md")
        if task in ("plot", "full"):
            guides.extend(("references/figure-studio.md", "references/original-figures.md",
                           "references/figure-selection.md"))
        if task == "diagram":
            guides.append("references/tikz.md")
        keys = [q["key"] for q in questions if groups == "*" or q["group"] in groups.split()
                or q["key"] in fields.split()]
        yield dict(id=task, name=label, scenario=label, description="按任务筛选开工确认项，按需要读取对应指南。",
                   parameters=dict(guides=guides, fields=keys, full_workflow=task == "full"),
                   available=all((entry_dir()/p).is_file() for p in guides),
                   example=f"mma capabilities routes --query {task}")


def table():
    lines = ["| 任务 | 适用需求 | 按需读取 |", "|---|---|---|"]
    for task, (label, names, _, _) in ROUTES.items():
        targets = "、".join(f"`{s}`" for s in names.split()) or "`references/full-workflow.md`"
        lines.append(f"| {task} | {label} | {targets} |")
    return "\n".join(lines)
