"""Source of user-facing capabilities for the CLI, MCP, intake and generated Skills index."""
from __future__ import annotations

import json
from typing import Any

from . import gallery, writing_reference


DELIVERABLE_CHOICES: tuple[str, ...] = (
    "paper",
    "code",
    "figures",
    "tables",
    "slides_pptx",
    "submission_data",
    "support_zip",
)

def palette_choices():
    return ("auto_cns", *gallery.renderer().PALETTES, "random", "custom")

def _get_presets() -> dict[str, dict[str, Any]]:
    from . import workspace
    return workspace.PRESETS


def _gallery_questions() -> list[dict[str, Any]]:
    """Small menus are inline. Bulky collections are browsable offline by the same IDs."""
    def question(key, label, prompt, default, labels=None, *, section="", kind="enum", when=None):
        return {
            "key": key, "group": "figures_and_visualization", "label": label, "prompt": prompt,
            "type": kind, "required": not when, "required_when": when,
            "required_without_default": default is None,
            "choices": list(labels) if labels else None, "choice_labels": labels or {},
            "default": default, "gallery": section or None,
            "notes": (f"可用 mma figure catalog {section} 或 browse_figure_gallery 浏览完整选项。"
                      if section else ""),
        }

    families = {"auto": "按工作区固定选择"}
    families.update({k: gallery.STYLE_LABELS.get(k, k) for k in gallery.renderer().STYLE_FAMILIES})
    goals = gallery.index("recipes").get("fits", [])
    return [
        question("figure_style_family", "标准学术版式", "可直接在 figure_style 选具体版式。仅需细化 academic 时填写，Nature 不使用此项。", "auto",
                 families, section="styles", when="figure_style == academic"),
        question("figure_style_custom", "高级版式", "需要微调边框、网格、线宽、字号、图例或背景吗？"
                 "空对象沿用已选择的版式。Nature 只开放网格和线宽。", {},
                 section="custom", kind="object"),
        question("figure_colors", "自定义色值", "按顺序提供至少两个不同的 #RRGGBB 颜色。", None,
                 kind="string_list", when="figure_palette == custom"),
        question("journal_profile", "出版方与栏宽", "采用赛制默认宽度，还是指定出版方和具体栏宽？",
                 "preset_auto", {"preset_auto": "遵循当前版面", **gallery.publisher_choices()}, section="publishers"),
        question("visual_profile", "纸面版式约束", "是否把标题移到题注？四格图提醒、避免或允许？可指定成稿栏宽上限与标签最小间距。", {}, kind="object"),
        question("figure_purposes", "数据表达目的", "希望说明哪些关系或结论？可多选，空列表表示自动匹配。", [],
                 {s: s for s in goals}, section="purposes", kind="string_list"),
        question("figure_groups", "图型组", "需要优先采用哪些图型组？可按表达目的浏览，空列表表示自动匹配。", [],
                 section="groups", kind="string_list"),
        question("figure_recipes", "具体绘图配方", "需要指定哪些配方？可浏览样图后按编号选。"
                 "选配方不增加出图数量。空列表表示自动匹配。", [], section="recipes", kind="string_list"),
        question("diagram_palette", "图示模板配色", "图示模板要使用哪套配色？可独立于数据图设置。", "auto",
                 {"auto": "跟随流程图风格", **gallery.diagram_palettes()}, section="diagram_palettes"),
        question("diagram_templates", "流程图与架构图模板", "要指定哪些模板？可看样图后多选，空列表表示自动。", [],
                 section="templates", kind="string_list"),
        question("illustration_style", "科研插画画法", "如需插画，偏好哪种画法？选择画法不会授予外部生图权限。",
                 "auto", {"auto": "按项目自动选", **gallery.LOOKS}, section="illustrations"),
        question("reference_domain", "构图参考来源", "优先从哪个图库查找构图参考？", "auto",
                 gallery.DOMAIN_LABELS, when="figure_reference != none"),
        question("reference_ids", "指定构图参考", "可从 AI 顶会图例和 CNS 图注索引逐条指定参考。"
                 "空列表为自动匹配，浏览索引不会下载图片。", [], section="ai", kind="string_list",
                 when="figure_reference != none"),
    ]


def _core_questions(preset_id: str | None = None, diagram_engine: str | None = None) -> list[dict[str, Any]]:
    """Build ordered question catalogue with explicit choices, labels, and recommended defaults."""
    presets = _get_presets()
    preset_choices = list(presets.keys())
    preset_labels = {
        pid: f"{spec['name']} [{spec['scene']} | {spec['lang']} | {spec['mode']}]"
        for pid, spec in presets.items()
    }
    bigdata_default = bool(preset_id and presets.get(preset_id, {}).get("bigdata", False))
    ai_diag_default = None if diagram_engine == "ai-schematic" else "offline_vector"

    return [
        # --- Group 1: task_and_deliverables ---
        {
            "key": "preset",
            "group": "task_and_deliverables",
            "label": "竞赛与成稿预设 / Contest Preset",
            "prompt": "请选择本次任务的竞赛与成稿格式预设（共 23 套 2025–2026 官方规则预设，决定语言、LaTeX/Word 及官方页数/字符/匿名/AI声明红线）。",
            "type": "enum",
            "required": True,
            "required_without_default": True,
            "required_when": None,
            "choices": preset_choices,
            "choice_labels": preset_labels,
            "default": None,
            "notes": "必填项，即使 use_defaults=true 也必须由用户显式指定。",
        },
        {
            "key": "title",
            "group": "task_and_deliverables",
            "label": "赛题或项目标题 / Problem or Project Title",
            "prompt": "请提供本次赛题简名或项目标题（例如 '2025国赛A题：光伏储能优化调度' 或 'MCM 2026 Problem C'）。",
            "type": "string",
            "required": True,
            "required_without_default": True,
            "required_when": None,
            "choices": None,
            "choice_labels": {},
            "default": None,
            "notes": "必填项，单行非空文本（1–200 字符），即使 use_defaults=true 也必须由用户提供。",
        },
        {
            "key": "problem_scope",
            "group": "task_and_deliverables",
            "label": "求解子问题范围 / Problem Scope",
            "prompt": "需要求解哪些子问题？全题填 'all'，部分题填逗号分隔的正整数编号（如 '1,2' 或 'q1,q2'）。",
            "type": "string",
            "required": True,
            "required_without_default": True,
            "required_when": None,
            "choices": None,
            "choice_labels": {
                "all": "求解赛题全部子问题",
                "1,2": "仅求解指定子问题（逗号分隔，例如 1,2 或 q1,q2）",
            },
            "default": None,
            "notes": "必填项，即使 use_defaults=true 也必须由用户显式指定（全题请明确填 'all'）。",
        },
        {
            "key": "deliverables",
            "group": "task_and_deliverables",
            "label": "目标交付物清单 / Target Deliverables",
            "prompt": "请选择除官方赛制强制交付物外需重点产出的交付内容（多选）。",
            "type": "string_list",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": list(DELIVERABLE_CHOICES),
            "choice_labels": {
                "paper": "主论文成稿（按预设生成 PDF 或 DOCX）",
                "code": "可复现求解代码与结果 JSON/CSV",
                "figures": "出版级核心图表与图表报告",
                "tables": "独立导出表格至 tables/ 或 output/",
                "slides_pptx": "可编辑架构/机制图 PPTX",
                "submission_data": "按指定文件名和格式写入 submission/（如 CSV、XLSX）",
                "support_zip": "按官方上限整理支撑材料清单",
            },
            "default": ["paper", "code", "figures"],
            "notes": "官方预设规定的必交项（如 AI 使用声明、匿名合规、附录源码）始终强制保留，不可跳过。",
        },
        {
            "key": "template_mode",
            "group": "task_and_deliverables",
            "label": "论文模板来源 / Paper Template Source",
            "prompt": "请选择论文排版模板来源。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["preset", "custom_latex", "custom_docx"],
            "choice_labels": {
                "preset": "使用内置 2025–2026 官方预设模板（推荐）",
                "custom_latex": "后续载入用户自定义 LaTeX 模板（配合 template_ingest 校验版心）",
                "custom_docx": "后续映射并填充用户自定义 Word (.docx/.dotx) 模板",
            },
            "default": "preset",
            "notes": "自定义模板仍受当前 preset 的官方页数/字数/匿名红线约束。",
        },
        {
            "key": "template_path",
            "group": "task_and_deliverables",
            "label": "自定义模板路径 / Template File",
            "prompt": "自定义模板须为本地 .tex 或 .docx / .dotx。旧版 .doc 格式说明放入 rules_documents，内置模板无需填写路径。",
            "type": "string",
            "required": False,
            "required_without_default": True,
            "required_when": "template_mode in (custom_latex, custom_docx)",
            "choices": None,
            "choice_labels": {},
            "default": None,
            "notes": "仅引用用户文件。启动后检查模板及依赖，保留原文件。",
        },
        {
            "key": "stats_en_abstract",
            "group": "task_and_deliverables",
            "label": "统计建模英文摘要 / English Abstract",
            "prompt": "统计建模论文是否同时提供英文摘要和关键词？",
            "type": "boolean",
            "required": False,
            "required_without_default": False,
            "required_when": "preset in (stats, stats-docx)",
            "choices": [False, True],
            "choice_labels": {"false": "仅中文摘要", "true": "中英文摘要"},
            "default": False,
            "notes": "仅适用于统计建模赛制。",
        },
        {
            "key": "submission_check",
            "group": "task_and_deliverables",
            "label": "赛制合规校验级别 / Official Submission Compliance",
            "prompt": "请选择提交合规核查范围（官方页数/字符/匿名/AI 声明红线始终强制生效）。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["official_strict", "official_plus_support_zip"],
            "choice_labels": {
                "official_strict": "严格执行当前赛项 2025–2026 官方硬红线（推荐）",
                "official_plus_support_zip": "官方硬红线 + 支撑材料清单与体积（≤20/50MB）核查",
            },
            "default": "official_strict",
            "notes": "不可绕过或关闭赛项官方合规检查。",
        },

        # --- Group 2: data_and_ingest ---
        {
            "key": "data_source",
            "group": "data_and_ingest",
            "label": "赛题与附件数据位置 / Problem & Data Location",
            "prompt": "请提供赛题文档与附件数据的本地文件/目录路径，或显式说明：'pasted'（在对话中直接粘贴题面/数据）、'none'（无外部数据文件）、'workspace_data'（文件已在工作区 data/ 中）。",
            "type": "string",
            "required": True,
            "required_without_default": True,
            "required_when": None,
            "choices": None,
            "choice_labels": {
                "pasted": "用户将在对话中直接粘贴赛题文本或数据",
                "none": "纯理论/机理题，无外部附件数据文件",
                "workspace_data": "赛题与附件已直接放在工作区 data/ 目录中",
            },
            "default": None,
            "notes": "必填项，即使 use_defaults=true 也必须提供；本地路径在初始化写盘前会严格校验存在性并拦截工作区/祖先目录递归复制。",
        },
        {
            "key": "data_copy_policy",
            "group": "data_and_ingest",
            "label": "附件数据复制策略 / Data Copy Policy",
            "prompt": "当 data_source 为本地路径时，如何处理原始附件？",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["copy_to_data", "reference_only"],
            "choice_labels": {
                "copy_to_data": "不覆盖地复制到工作区 data/（若源已在 data/ 内则自动无操作，推荐）",
                "reference_only": "仅原地引用 data_source 路径，不复制到 data/",
            },
            "default": "copy_to_data",
            "notes": "选择 copy_to_data 时禁止以工作区本身或其祖先目录为源，防止递归复制。",
        },

        {
            "key": "stats_data_fallback",
            "group": "data_and_ingest",
            "label": "统计数据不足时的处理 / Missing Statistical Data",
            "prompt": "统计建模任务缺少可用数据时，允许查找公开数据或以模拟数据演示方法吗？",
            "type": "enum",
            "required": False,
            "required_without_default": False,
            "required_when": "preset in (stats, stats-docx)",
            "choices": ["provided_only", "public_only", "simulation_only", "public_then_simulation"],
            "choice_labels": {
                "provided_only": "仅用已提供的数据，缺少时先沟通",
                "public_only": "允许联网查找可核验的公开数据",
                "simulation_only": "仅允许用明确标注的模拟数据做方法验证",
                "public_then_simulation": "优先公开数据，不足时允许明确标注的模拟演示",
            },
            "default": "provided_only",
            "notes": "须符合赛题要求，模拟结果不能作为真实观测结论。",
        },

        # --- Group 3: modeling_and_validation ---
        {
            "key": "model_preference",
            "group": "modeling_and_validation",
            "label": "建模方法路线偏好 / Modeling Method Preference",
            "prompt": "先确认问题结构、可观测信息和资源限制。希望优先比较哪类方法？",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": [
                "auto_hmml",
                "interpretable_first",
                "optimization_first",
                "ml_hybrid",
                "statistical_causal", "classic", "mechanistic", "innovation", "ensemble", "efficient",
            ],
            "choice_labels": {
                "classic": "经典稳健模型", "mechanistic": "数学推导与机理优先",
                "innovation": "从已测缺陷推导改动，先定强对照和门槛，再核退化、消融、预算和信息打乱。证据不足保留原模型", "ensemble": "多模型融合",
                "efficient": "优先考虑时间与资源成本",
                "auto_hmml": "用题意、数学结构和数据条件筛选。条件不明先核实",
                "interpretable_first": "机理/解析/白盒可解释模型优先",
                "optimization_first": "精确运筹优化与多目标帕累托优先",
                "ml_hybrid": "经典/机理基线 + 可解释机器学习（SHAP/PDP）混合",
                "statistical_causal": "统计推断/计量因果（DID/PSM/SEM 等）优先",
            },
            "default": "auto_hmml",
            "notes": "仍须通过数据量匹配、风险探测与基线对比检验。",
        },
        {
            "key": "baseline_strategy",
            "group": "modeling_and_validation",
            "label": "基线与改进对比策略 / Baseline & Arena Strategy",
            "prompt": "本问要判断哪个方案更好，还是识别机制、证明命题或描述现象？",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["adaptive", "strict_arena", "multi_candidate_arena"],
            "choice_labels": {
                "adaptive": "逐问按目标设计证据。对可比较目标用强参照，对不可比任务说明理由并做反证或核验（推荐）",
                "strict_arena": "每核心子问题至少 1 个可行 Baseline + 1 个诊断驱动 Improved/Final 同口径对比",
                "multi_candidate_arena": "每核心子问题至少 1 个 Baseline + ≥2 类不同算法族横向 Arena 对比",
            },
            "default": "adaptive",
            "notes": "不可比不等于免验证。预先说明什么结果会推翻方案，保留不利证据。",
        },
        {
            "key": "risk_and_sanity",
            "group": "modeling_and_validation",
            "label": "风险探测与数学合理性校验 / Risk Probe & Math Sanity",
            "prompt": "请选择编码前的风险探测与数学校验策略。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["strict_both", "strict_with_critic"],
            "choice_labels": {
                "strict_both": "强制运行 6 维风险探测（MODEL_RISK_PROBE.json）+ SymPy 量纲/守恒检验（推荐）",
                "strict_with_critic": "强制 6 维风险探测 + SymPy 校验 + 独立只读批判审查（查假设与公式-代码偏差）",
            },
            "default": "strict_both",
            "notes": "6 维风险探测与 SymPy 校验为核心质量护栏，不可跳过。",
        },
        {
            "key": "validation_plan",
            "group": "modeling_and_validation",
            "label": "模型验证方案 / Validation Plan",
            "prompt": "请选择求解与验证阶段重点执行的检验组合。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["adaptive", "cv_and_diagnostics", "comprehensive", "mechanistic_conservation"],
            "choice_labels": {
                "adaptive": "按目标检查有效性。预测查独立留出，机理查边界，决策查反转，理论查反例（推荐）",
                "cv_and_diagnostics": "统计假设诊断 + 去泄漏滚动/折交叉验证 + 约束可行性核查",
                "comprehensive": "完整诊断 + CV + Bootstrap/蒙特卡洛不确定性 + 消融实验",
                "mechanistic_conservation": "侧重 ODE/PDE 残差、守恒律、边界条件与物理量纲验证",
            },
            "default": "adaptive",
            "notes": "所有数值结论必须有代码运行结果支撑。",
        },
        {
            "key": "sensitivity_mode",
            "group": "modeling_and_validation",
            "label": "灵敏度与稳健性分析 / Sensitivity & Robustness",
            "prompt": "请选择灵敏度分析深度（L4 假定参数均须覆盖扰动扫描）。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["oat_and_l4", "global_sobol_mc"],
            "choice_labels": {
                "oat_and_l4": "单因素 OAT 龙卷风扫描 + 全部 L4 假定参数必测（推荐）",
                "global_sobol_mc": "OAT + 全局 Sobol-Saltelli 灵敏度 + 蒙特卡洛压力测试",
            },
            "default": "oat_and_l4",
            "notes": "与 PARAMETER_SOURCES.json 中的 L4 参数灵敏度门禁联动。",
        },
        {
            "key": "decision_checkpoints",
            "group": "modeling_and_validation",
            "label": "关键建模决策确认点 / Human Gate Decision Checkpoints",
            "prompt": "请选择 Human Gate（DECISION_LOG.md）的确认节奏。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["key_decisions", "every_stage", "milestone_summary"],
            "choice_labels": {
                "key_decisions": "在审题歧义与主模型定型处暂停请用户拍板并记录 DECISION_LOG.md（推荐）",
                "every_stage": "每个阶段均输出候选方案并暂停等待用户确认",
                "milestone_summary": "完整记录推荐决策到 DECISION_LOG.md，仅遇高风险歧义或门禁阻断时暂停",
            },
            "default": "key_decisions",
            "notes": "所有建模选型与淘汰原因均落盘至 .mh/decisions.json 与 DECISION_LOG.md。",
        },

        # --- Group 4: execution_and_compute ---
        {
            "key": "run_mode",
            "group": "execution_and_compute",
            "label": "流水线执行节奏 / Execution Run Mode",
            "prompt": "请选择六阶段流水线的推进方式。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["auto", "checkpoint"],
            "choice_labels": {
                "auto": "六阶段连续自动推进，每阶段强制过门禁（推荐）",
                "checkpoint": "每完成一个阶段即暂停汇报并等待用户确认再进下一阶段",
            },
            "default": "auto",
            "notes": "两种模式均实时更新 PROGRESS.md 与 .mh/progress.json。",
        },
        {
            "key": "subagent_mode",
            "group": "execution_and_compute",
            "label": "子代理并行模式 / Subagent Parallelism Mode",
            "prompt": "请选择宿主原生子代理的并发策略。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["off", "auto", "parallel"],
            "choice_labels": {
                "off": "单代理顺序执行（省额度、最稳妥）",
                "auto": "独立子问题 ≥3 或独立图表 ≥8 时自动按文件所有权分片并行（推荐）",
                "parallel": "强制最大化并行分片（求解、制图、独立批判审查并发）",
            },
            "default": "auto",
            "notes": "若当前宿主不支持子代理工具，自动无感退化为顺序执行。",
        },
        {
            "key": "fast_mode",
            "group": "execution_and_compute",
            "label": "快速出稿模式 / Fast Mode",
            "prompt": "是否开启快速模式（精简次要消融轮次以加速出稿，仍保留核心赛制与质量门禁）？",
            "type": "boolean",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": [False, True],
            "choice_labels": {
                "false": "关闭：完整标准竞赛深度与全部严格门禁（推荐）",
                "true": "开启：紧凑高效推进（仍保留官方合规与确定性硬安检）",
            },
            "default": False,
            "notes": "快速模式不会跳过赛制合规、匿名、引文真实性或图像可读性检查。",
        },
        {
            "key": "bigdata",
            "group": "execution_and_compute",
            "label": "大数据专项模式 / Big-Data Mode",
            "prompt": "是否启用大数据专项处理（分块/流式读取、内存控制与显式抽样披露）？",
            "type": "boolean",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": [False, True],
            "choice_labels": {
                "false": "常规数据规模（默认）",
                "true": "大数据模式（mathorcup-bigdata 推荐默认开启）",
            },
            "default": bigdata_default,
            "notes": "若发生任何抽样或截断，仍须在 RESULTS.md 如实声明总量与占比。",
        },

        # --- Group 5: figures_and_visualization ---
        {
            "key": "figure_style",
            "gallery": "styles",
            "group": "figures_and_visualization",
            "label": "数据图视觉风格 / Data Figure Style",
            "prompt": "请先展示同数据版式样图。哪些风格、留白、线条与标记适合正文？参考图片中哪些元素需要沿用或避开？",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["academic", *gallery.renderer().STYLE_FAMILIES, "nature"],
            "choice_labels": {
                "academic": "标准学术引擎，可自动匹配或选择具体版式",
                **gallery.STYLE_LABELS,
                "nature": "Nature 顶刊极简风格（反解印刷字号、精炼无衬线）",
            },
            "default": "academic",
            "notes": "写入 CLAUDE.md/AGENTS.md 与 .mh/writing_spec.json 供 plot_utils.py 自动生效。",
        },
        {
            "key": "diagram_engine",
            "group": "figures_and_visualization",
            "label": "流程/架构图引擎 / Diagram Engine",
            "prompt": "请选择技术路线图、算法流程图与系统架构图的默认绘制引擎。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["html", "drawio", "tikz", "ai-schematic"],
            "choice_labels": {
                "html": "HTML+CSS 矢量 PDF（188 套离线模板 + 原生 PPTX 导出，推荐）",
                "drawio": "DrawIO 矢量图（可二次编辑，可用模板以目录 engines 标记为准）",
                "tikz": "LaTeX 原生 TikZ 代码绘图",
                "ai-schematic": "AI 概念示意图/机制图（须启用 ai_diagram_opt_in=external_if_configured，严禁画定量数据图）",
            },
            "default": "html",
            "notes": "有多种候选需求时，先确认各目标图的 figures 配置。",
        },
        {
            "key": "diagram_style",
            "group": "figures_and_visualization",
            "label": "流程图与架构图风格 / Diagram Style",
            "prompt": "技术路线图、流程图和架构图采用哪种风格？这项选择独立于数据图色板。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["warm_brown", "indigo", "mono"],
            "choice_labels": {
                "warm_brown": "朴素暖棕",
                "indigo": "现代靛蓝",
                "mono": "纯黑白，适合打印（推荐）",
            },
            "default": "mono",
            "notes": "整篇统一使用所选风格，分别对应 MH_DIAGRAM_STYLE 的 0、1、2。",
        },
        {
            "key": "flow_per_problem",
            "group": "figures_and_visualization",
            "label": "逐问流程图 / Per-Problem Flowcharts",
            "prompt": "除了整体技术路线图，还需要为求解范围内的每一问分别绘制流程图吗？",
            "type": "boolean",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": [False, True],
            "choice_labels": {"false": "只画总览", "true": "总览加逐问流程图"},
            "default": False,
            "notes": "逐问流程图按求解范围绘制，与数据图候选数量分开计算。",
        },
        {
            "key": "figure_roles",
            "group": "figures_and_visualization",
            "label": "图表证据链角色 / Figure Evidence Roles",
            "prompt": "请选择每问核心图表的证据链角色配置。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["purpose_driven", "evidence_first", "triplet_required", "triplet_plus_eda"],
            "choice_labels": {
                "purpose_driven": "依据每问结论与证据选图。证明、表格或公式更清楚时不凑图（推荐）",
                "evidence_first": "先定证据。每图确认比较基准、单位、分母、适用边界、反例、单条件变化和原记录键",
                "triplet_required": "每核心子问题明确要求结果、对比、验证和技术路线图",
                "triplet_plus_eda": "三件套 + 额外规划专用 [EDA] 数据探索分布图",
            },
            "default": "purpose_driven",
            "notes": "每张图默认只出一种。仅对确认的目标图，按约定的总数生成不同图型供选择。",
        },
        {
            "key": "figure_types",
            "gallery": "groups",
            "group": "figures_and_visualization",
            "label": "期望数据图类型列表 / Requested Chart Types",
            "prompt": "请指定期望使用的具体数据图类型列表（如 ['折线图', '热力图', '帕累托前沿图']），或填 ['auto'] 结合实测数据自主设计或匹配配方。",
            "type": "string_list",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": None,
            "choice_labels": {
                "auto": "先按论点和实测数据比较，再决定是否用现成配方",
            },
            "default": ["auto"],
            "notes": "可选 ['auto'] 或指定互不重复的图型。若同一目标图生成多种候选，指定的图型数须与候选总数相同。",
        },
        {
            "key": "figure_variants",
            "group": "figures_and_visualization",
            "label": "指定目标图的对比图型总数 / Distinct Chart Types per Variant Target",
            "prompt": "每张目标图需要几种图型供挑选？默认只出一种。选择 3 种，就只生成 3 种，其中 1 种入稿。",
            "type": "integer",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": None,
            "choice_labels": {
                "1": "不生成多图型对比变体，每张规划图直接产出 1 个定稿图（推荐）",
                "2": "对 variant_targets 中的每张图生成 2 种不同图型（落入 figures/_variants/<name>/1.*, 2.* + meta.json）",
            },
            "default": 1,
            "notes": "必须为正整数（>=1），无固定上限；当 >1 时必须同时指定 variant_targets。",
        },
        {
            "key": "variant_targets",
            "group": "figures_and_visualization",
            "label": "需生成多图型对比的目标图名 / Variant Target Figure Stems",
            "prompt": "哪些图需要比较几种画法？可直接说“第 1 问结果图”等，由 Agent 映射为无后缀图名并回显确认。只出一种时留空 []。",
            "type": "string_list",
            "required": False,
            "required_without_default": True,
            "required_when": "figure_variants > 1",
            "choices": None,
            "choice_labels": {},
            "default": [],
            "notes": "仅允许无后缀安全图名（如 fig_q1_result，禁止 .png/.pdf 或路径）；figure_variants > 1 时必填且不可静默默认。",
        },
        {
            "key": "figure_palette",
            "group": "figures_and_visualization",
            "label": "图表配色方案 / Figure Color Palette",
            "prompt": "先展示全部编号色卡，每行三套。可按编号、名称、色值指定，也可选择自动或随机。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "gallery": "palettes",
            "choices": list(palette_choices()),
            "choice_labels": {
                **gallery.palette_labels(),
                "custom": "自定义 HEX 色值",
                "auto_cns": "按学科自动匹配离线 CNS 角色色板（推荐）",
                "elegant": "柔雅淡蓝/暖橙学术色板",
                "nature": "Nature 深蓝主色 + 语义对比色板",
                "okabe_ito": "Okabe-Ito 无障碍色盲友好色板",
                "science": "SciencePlots 经典工程学术色板",
                "npg": "NPG Nature Publishing Group 色板",
                "nejm": "NEJM 统计/医学期刊色板",
                "tol_muted": "Paul Tol 低饱和静音色板",
                "tol_vibrant": "Paul Tol 高区分度鲜明色板",
                "colorblind": "Wong 色盲友好色板",
                "soft": "柔和明亮通用色板",
                "journal": "低饱和莫兰迪顶刊色板",
                "nord": "Nord 冷色调学术色板",
                "morandi": "莫兰迪灰调色板",
                "random": "按工作区确定性种子固定抽取整套色板",
            },
            "default": "auto_cns",
            "notes": "编号按整张图从左到右再从上到下计数。用 mma figure catalog palettes --limit 100 查看完整色板与编号。",
        },
        {
            "key": "figure_language",
            "group": "figures_and_visualization",
            "label": "图内标注语言 / Figure Label Language",
            "prompt": "请选择坐标轴、图例与图内标注语言。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["follow_preset", "zh", "en"],
            "choice_labels": {
                "follow_preset": "跟随竞赛预设语言（中文赛用中文，英文赛用英文，推荐）",
                "zh": "统一使用中文标注（变量符号与 SI 单位保留英文/LaTeX）",
                "en": "统一使用英文标注（自动启用拉丁无衬线字体）",
            },
            "default": "follow_preset",
            "notes": "将同步写入 CLAUDE.md 语言标记，plot_utils.py 自动切换对应中英文字体栈。",
        },
        {
            "key": "figure_layout",
            "group": "figures_and_visualization",
            "label": "图表版式与面板组织 / Figure Layout & Panels",
            "prompt": "请选择单图与多面板组合图（GridSpec a/b/c）的版式偏好。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": [
                "single_and_multipanel",
                "multipanel_first",
                "single_panel_only",
                "twocolumn_aware",
            ],
            "choice_labels": {
                "single_and_multipanel": "按证据需要混排单图与 2–3 面板组合图（推荐）",
                "multipanel_first": "优先采用顶刊多面板 a/b/c 三联组合板（#41–#44）",
                "single_panel_only": "每张图聚焦单一清晰面板，不拼多子图",
                "twocolumn_aware": "显式按双栏栏宽缩放画布与印刷字号",
            },
            "default": "single_and_multipanel",
            "notes": "所有图表均强制校验印刷落地字号 ≥ 8pt 与零遮挡。",
        },
        {
            "key": "figure_reference",
            "group": "figures_and_visualization",
            "label": "构图参考与模板库 / Composition Reference & Contact Sheets",
            "prompt": "请选择绘图时的离线模板缩略图与 CNS 构图参考策略。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["offline_gallery", "cns_contact_sheet", "none"],
            "choice_labels": {
                "offline_gallery": "使用离线 274 配方缩略图 + 188 模板缩略图 + 2,535 AI 参考 + 13,048 离线 CNS 剧本（推荐）",
                "cns_contact_sheet": "允许按需联网获取参考图，生成 3×2 CNS 构图参考表。断网时使用离线图库。",
                "none": "跳过额外参考图检索，直接按配方/模板绘制",
            },
            "default": "offline_gallery",
            "notes": "完整保留离线模板缩略图与 CNS 接触表能力。",
        },
        {
            "key": "figure_format",
            "group": "figures_and_visualization",
            "label": "图表导出格式 / Figure Export Format",
            "prompt": "请选择图表导出文件格式。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["preset_auto", "pdf_and_png", "png_only", "svg_and_pdf"],
            "choice_labels": {
                "preset_auto": "跟随预设：LaTeX 优先矢量 PDF（+ 高清 PNG 复核），DOCX 仅输出 ≥350 DPI PNG（推荐）",
                "pdf_and_png": "每张图同时输出矢量 PDF 与 ≥350 DPI PNG",
                "png_only": "统一输出 ≥350 DPI 高清 PNG",
                "svg_and_pdf": "输出矢量 SVG + 矢量 PDF（DOCX/看图时附高清 PNG）",
            },
            "default": "preset_auto",
            "notes": "DOCX 论文嵌入正文时始终使用高分辨率 PNG，避免 PDF 嵌入失真。",
        },
        {
            "key": "editable_pptx",
            "group": "figures_and_visualization",
            "label": "同步导出原生可编辑 PPTX / Export Editable PPTX",
            "prompt": "是否将 HTML 架构图/流程图/3D 叠加图额外导出为原生可编辑 PowerPoint（.pptx）？",
            "type": "boolean",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": [False, True],
            "choice_labels": {
                "false": "默认不额外导出 .pptx（可随时手动调 mma figure export-pptx）",
                "true": "自动为 HTML 架构/机制图导出原生可编辑 .pptx",
            },
            "default": False,
            "notes": "使用 mma figure export-pptx / MCP export_figure_pptx，离线完成。",
        },
        {
            "key": "figure_3d_mode",
            "group": "figures_and_visualization",
            "label": "3D 分层可编辑机制图 / Layered 3D Mechanism Diagrams",
            "prompt": "是否启用分层可编辑 3D 科研机制图工作流（网格标尺锚点 + 矢量叠加层）？",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["off", "layered_overlay"],
            "choice_labels": {
                "off": "关闭：采用标准 2D 矢量图表与架构图（推荐）",
                "layered_overlay": "启用：对物理/工程/生物机理图采用 3D 洁净底图 + 网格锚点 + 矢量标注叠加（支持 PDF/PPTX）",
            },
            "default": "off",
            "notes": "对应 mma figure grid-overlay 与 build-3d-overlay 工具链。",
        },

        *_gallery_questions(),

        # --- Group 6: literature_and_ai_services ---
        {
            "key": "literature_mode",
            "group": "literature_and_ai_services",
            "label": "真实文献检索模式 / Real Literature & BibTeX Mode",
            "prompt": "请选择参考文献检索来源（严禁编造文献或假 DOI）。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["free_public", "aminer_if_configured", "offline_provided"],
            "choice_labels": {
                "free_public": "按可用性查询公开题录（OpenAlex / CrossRef / DBLP / Semantic Scholar / arXiv，需明确同意联网）",
                "aminer_if_configured": "优先叠加已配置的 AMiner 中文检索（~/.mathagent/config.toml），未配置则自动走免费源",
                "offline_provided": "仅使用赛题/本地已提供文献，不联网检索（仍执行真实性门禁）",
            },
            "default": "offline_provided",
            "notes": "本清单绝不收集 AMiner Key；如需配置请另行运行 mma config set scholar。",
        },
        {
            "key": "ai_diagram_opt_in",
            "group": "literature_and_ai_services",
            "label": "外部 AI 生图开关 / External AI Schematic Opt-In",
            "prompt": "是否允许在概念示意图/3D 无字底图环节调用外部 [image] 模型？",
            "type": "enum",
            "required": True,
            "required_without_default": ai_diag_default is None,
            "required_when": None,
            "choices": ["offline_vector", "external_if_configured"],
            "choice_labels": {
                "offline_vector": "仅使用本地离线矢量绘图（HTML/DrawIO/TikZ/Matplotlib，零外部生图费用，推荐）",
                "external_if_configured": "允许调用 ~/.mathagent/config.toml 已配置的 [image] 模型（仅限概念/3D 底图，未配置自动回退离线矢量）",
            },
            "default": ai_diag_default,
            "notes": "严禁用生图模型画定量数据图；本清单绝不收集 API Key。",
        },
        {
            "key": "vision_qc_mode",
            "group": "literature_and_ai_services",
            "label": "图表视觉质检方式 / Figure Vision QC Mode",
            "prompt": "请选择出图后的视觉质量检查方式。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["host_and_deterministic", "external_if_configured", "deterministic_only"],
            "choice_labels": {
                "host_and_deterministic": "当前宿主多模态 Agent 直接看图复核 + 本地确定性 PDF/几何/对比度门禁（推荐）",
                "external_if_configured": "优先使用 ~/.mathagent/config.toml 已配置的外部 [vision] 模型，未配置自动回退宿主+确定性检查",
                "deterministic_only": "仅运行本地确定性图表质检门禁",
            },
            "default": "host_and_deterministic",
            "notes": "离线确定性图表质检始终生效。",
        },
        {
            "key": "reviewer_mode",
            "group": "literature_and_ai_services",
            "label": "论文终审方式 / Paper Review Mode",
            "prompt": "请选择成稿后的批判性审稿方式。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["host_self_review", "independent_host", "external_if_configured"],
            "choice_labels": {
                "independent_host": "另开独立上下文，只读送审材料，冻结回执后再揭盲，缺少独审不得报完成",
                  "host_self_review": "本地确定性硬门禁 + 当前主 Agent / 独立批判子代理多轮自审（推荐）",
                "external_if_configured": "按授权异步外审，未配置时用全新宿主会话独审匿名页，独审不可用时记录缺口",
            },
            "default": "host_self_review",
            "notes": "本清单绝不收集外部审稿 API Key。",
        },

        # --- Group 7: qa_and_compilation ---
        {
            "key": "qa_gate_mode",
            "group": "qa_and_compilation",
            "label": "质量门禁与评审级别 / Quality Gate & Judge Mode",
            "prompt": "请选择阶段质量门禁与综合评分运行策略。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["strict_stage_gates", "strict_plus_eval_judge"],
            "choice_labels": {
                "strict_stage_gates": "每阶段强制运行 Tier-A 确定性硬门禁（mma gate，推荐）",
                "strict_plus_eval_judge": "每阶段硬门禁 + 终审运行 ModelingJudge 100 分 6 维评审（mma eval run）",
            },
            "default": "strict_stage_gates",
            "notes": "确定性质量门禁不可跳过或降级绕过。",
        },
        {
            "key": "impact_audit",
            "group": "qa_and_compilation",
            "label": "全链路修改牵连审计 / Change-Impact Audit",
            "prompt": "请选择修改参数/模型/代码/图表后的全链路牵连同步策略。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["snapshot_and_check", "continuous_strict"],
            "choice_labels": {
                "snapshot_and_check": "里程碑打指纹快照，改后必跑 mma impact check 核对摘要/表格/图表/正文一致性（推荐）",
                "continuous_strict": "每阶段结束及每次编译前均强制执行快照与一致性对账",
            },
            "default": "snapshot_and_check",
            "notes": "写作与编译门禁始终拦截断引、孤儿核心图与摘要-正文数值脱节。",
        },
        {
            "key": "claim_trace",
            "group": "qa_and_compilation",
            "label": "论文数字溯源与参数分级 / Claim Trace & L1–L4 Audit",
            "prompt": "请选择实验台账与论文断言双向溯源核验级别。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["strict_l1_l4", "strict_plus_deliverables_audit"],
            "choice_labels": {
                "strict_l1_l4": "维护 PARAMETER_SOURCES.json（L1–L4）+ EXPERIMENT_LEDGER.jsonl + CLAIM_TRACE.md 并核验（推荐）",
                "strict_plus_deliverables_audit": "完整溯源核验 + 强制对账 DELIVERABLES.json 与抽样透明披露",
            },
            "default": "strict_l1_l4",
            "notes": "严禁在论文中编造或脱离代码运行结果篡改数字。",
        },
        {
            "key": "compile_mode",
            "group": "qa_and_compilation",
            "label": "编译与成稿交付方式 / Compile & Export Mode",
            "prompt": "请选择论文编译/导出与终检方式。",
            "type": "enum",
            "required": True,
            "required_without_default": False,
            "required_when": None,
            "choices": ["preset_auto", "compile_and_compliance"],
            "choice_labels": {
                "preset_auto": "按预设自动调用 XeLaTeX/PDFLaTeX 编译 PDF 或 docx_export 导出原生公式 Word（推荐）",
                "compile_and_compliance": "编译/导出后立即串行执行官方赛制合规与交付真实性终检",
            },
            "default": "preset_auto",
            "notes": "LaTeX 与 DOCX 预设均须通过 compile 阶段门禁。",
        },
    ]



# Group ids are persisted, translated titles can change independently of profiles.
_GROUPS = (
    ("task_and_deliverables", "赛题与规则", "赛别、年份、题目和问题范围，展示对应规则。"),
    ("data_and_ingest", "数据与授权", "来源、清洗、缺失值和补充数据权限。"),
    ("modeling_and_validation", "建模与验证", "方法与算法、候选模型、风险和验证计划。"),
    ("execution_and_compute", "资源与协作", "截止时间、预算、并发和子代理。"),
    ("figures_and_visualization", "数据图", "先看离线版式和色卡，再按图确认用途、图型和数量。"),
    ("diagrams", "图示与插画", "流程图、机制图、模板、3D 和 PPTX。"),
    ("writing", "论文写作", "语言随赛制，确认模板、结构、论述风格和引用。"),
    ("qa_and_compilation", "服务、验收与交付", "外部服务逐项授权，确认审稿、编译、追溯和交付物。"),
)
INTAKE_GROUPS = tuple({"id": k, "title": f"{i}. {label}", "description": desc}
                      for i, (k, label, desc) in enumerate(_GROUPS, 1))

WRITING_STEPS = (
    ("structure", "按题目要求、各问篇幅与赛制安排章节"),
    ("notation", "核对符号、量纲、单位和公式编号"),
    ("body", "根据验证过的实验结果撰写正文"),
    ("figures", "逐图说明结果、依据和意义，核对正文引用"),
    ("citations", "比对作者、篇名、年份、DOI 与文内引用，标记无法核实项"),
    ("logic", "独立检查假设、推导、数据泄漏和因果表述"),
    ("language", "按写作风格修改，标出缺乏证据的结论"),
    ("layout", "复查页数、目录、匿名、字号、表格、公式与分页"),
    ("integrity", "核对原始数据、实验、摘要、结论与 AI 披露记录"),
)

SOLVERS = {"auto":"按本机可用环境和授权推荐", "python":"Python 开源工具",
           "scipy_highs":"SciPy / HiGHS", "ortools":"OR-Tools", "gurobi":"Gurobi（需本机授权）",
           "matlab":"MATLAB（需本机授权）", "r":"R"}
from . import diagnostics, domain_checks, laboratory

SUBPROBLEM_OPTIONS = {
    "validation": ("proof", "model_discovery", "simulation", "temporal_holdout", "optimization", "continuous_system", "evaluation",
                   "cv_and_diagnostics", "mechanistic_conservation", "comprehensive") + tuple(k for k in domain_checks.KINDS
                      if k not in ("optimization","continuous_system","temporal_holdout","simulation","evaluation")),
    "paradigm": ("prediction", "classification", "optimization", "dynamics", "mechanism",
                 "evaluation", "policy", "scenario", "theory", "description", "change"),
    "baseline": ("strict_arena", "multi_candidate_arena", "exempt", "not_applicable"),
    "solver": tuple(SOLVERS),
    "sensitivity": ("oat_and_l4", "global_sobol_mc"),
    "contribution": ("comparison", "ablation"),
}
SUBPROBLEM_SCHEMA = {
    "type": "object", "description": "Per-question choices, for example q1 and q2. Baseline exemptions require a reason.",
    "propertyNames": {"pattern": "^[qQ]?[1-9][0-9]{0,5}$"},
    "additionalProperties": {"type":"object", "additionalProperties":False,
        "anyOf": [{"required":[field]} for field in SUBPROBLEM_OPTIONS],
        "if": {"required":["baseline"], "properties":{"baseline":{"const":"exempt"}}},
        "then": {"required":["reason"]},
        "allOf": [{"if":{"required":["baseline"],"properties":{"baseline":{"const":"not_applicable"}}},
                   "then":{"required":["paradigm","baseline_reason"]}}],
        "properties":{
        "baseline_reason":{"type":"string","minLength":1,"maxLength":500},
        **{k:{"type":"string","enum":list(v)} for k,v in SUBPROBLEM_OPTIONS.items()},
        "reason":{"type":"string","minLength":1,"maxLength":500},
    }},
}


def _extra_questions():
    def q(group, key, label, prompt, default, choices=None, *, kind="enum", when=None, **extra):
        return dict(key=key, group=INTAKE_GROUPS[group-1]["id"], label=label, prompt=prompt,
                    type=kind, required=not when, required_when=when, required_without_default=default is None,
                    default=default, choices=list(choices) if choices else None, choice_labels=choices or {},
                    notes="", **extra)

    return [
        q(1, "control_mode", "交互方式", "先选择参与程度。推荐项需要确认，任何一组都可展开或返回修改。", "grouped",
          {"recommended":"集中查看并确认建议", "grouped":"分组配置", "expert":"展开全部适用参数", "history":"从已确认的本地项目复用偏好"}),
        q(1, "execution_rhythm", "分问参与方式", "整体推进还是逐问看数据、审核推导与图表方案再运行？逐问共创会在每次初次方案及方案改变时停下等待确认。", "integrated",
          {"integrated":"按全局阶段与已选决策点执行","subproblem_co_research":"逐问微探查、方案批准、实算与读图、改进及写作"}),
        q(1, "contest_year", "竞赛年份", "采用预设标注的规则版本，或给出年份。超出收录范围需另核原文。", "preset", kind="string"),
        q(1, "contest_context", "使用场景与规则依据", "练习、研究还是正式参赛？按当届原文核对组别、语言、独立完成、工具披露、文件命名和页数。请说明是否需要隔离审阅。", {}, kind="object",
          example={"mode":"practice","independent_review":True}),
        q(1, "rules_documents", "赛制文件", "另有格式、提交细则或 AI 使用规范吗？可指定本地 .doc、.docx、PDF 或 HTML 存档，仅作为核对依据，不运行其中的脚本。", [], kind="string_list"),
        q(2, "simulation_mode", "模拟器和实测条件", "是否依赖官方平台、实验设备或本地仿真？核实开放时间、账号是否可用和操作边界，勿发送账号或口令。", "none",
          {"none":"本题不依赖外部环境", "local":"仅本地研究，不能替代官方测试",
           "official_live":"经授权调用官方 JSON 接口，先核对配额与独立回执", "local_surrogate":"仅离线代理，绑定适用条件，不声称官方成绩",
           "archived":"只核对已有正式日志", "official":"需要正式验证，先核对资格、时限和另行授权，完成后由用户核对平台原始回执"}),
        q(2, "simulation_contract", "仿真边界和脱敏", "官方实测请给出公开 HTTPS 路径、专用环境变量名、配额、带时区截止时间。离线代理请给出适用条件和外推边界。仅在支撑存档保留标识，不发送凭据值。", None, kind="object",
          when="simulation_mode in (official_live, local_surrogate)",
          schema={"type":"object", "additionalProperties":False, "required":["identity_policy"],
                  "properties":{"identity_policy":{"const":"support_only"}, "quota":{"type":"integer","minimum":1},
                                **{k:{"type":"string"} for k in ("endpoint","credential_env","identity_env",
                                                                "deadline","success_key","receipt_key","scope")}}},
          example={"endpoint":"https://example.org/api/run","credential_env":"MMA_SIM_TOKEN","identity_env":"MMA_SIM_ROBOT",
                   "quota":40,"deadline":"2029-01-01T12:00:00+08:00","identity_policy":"support_only"}),
        q(2, "cleaning_policy", "数据清洗", "保留原始文件，如何记录异常和清洗？", "traceable",
          {"traceable":"保存清洗脚本、前后统计和日志", "inspect_only":"只检查并列出问题，处理前确认", "provided":"采用用户给定的清洗规范"}),
        q(2, "missing_policy", "缺失值", "数据核查后按何种原则处理缺失？", "diagnose",
          {"diagnose":"先诊断机制再决定","keep":"保留并标记","drop":"报告剔除比例和偏差","impute":"仅在训练集拟合插补并验证"}),
        q(2, "additional_data", "外部数据", "是否允许补充数据？仍需遵守比赛和来源限制。", "provided_only",
          {"provided_only":"限已提供数据","ask":"发现缺口时询问","public":"可查公开可追溯数据"}),
        q(3, "model_depth", "建模复杂度", "希望如何权衡推导难度与验证成本？", "balanced",
          {"compact":"简明可复核","balanced":"均衡","advanced":"深入推导。求解前逐问登记可反驳假设、主指标、参照和门槛，交付前复算"}),
        q(3, "subproblem_plans", "分问验证", "按题选预测、分类、优化、动力学、机理、评价、政策、情景、理论、描述或变化检测。不同子问题需要不同验证方法、对照、灵敏度或求解器吗？可指定论证、真实模拟、时序留出、优化可行性、连续系统、网格加密、静态圆覆盖证书、同信息预测对照、参数反演、移动控制体、在线任务回放、跨期储能调度、多因素交叉试验、精确证明证书、热网络独立复算、强基线回测、方程结构搜索与独立留出。贡献检验可选 comparison（可比对照）或 ablation（机制消融）。基准豁免需给出理由，未填项沿用全局。", {},
          kind="object", example={"q1":{"validation":"proof","baseline":"exempt","reason":"纯数学证明"},
                                  "q3":{"validation":"simulation","baseline":"strict_arena"}}),
        q(3, "method_ids", "指定方法", "可按领域查看全部方法卡，留空由数据与假设决定。", [], kind="string_list", catalog="modeling"),
        q(3, "algorithm_ids", "指定算法", "从算法和专项实验两份目录选实现。留空按任务推荐。", [], kind="string_list", catalog="algorithms", additional_catalog="laboratory"),
        q(3, "prior_strategy", "开题先例", "建模前先比较数学结构和领域机理吗？文献来源另行确认，离线可用本地记录。未查到原文须说明空缺。", "scout",
          {"scout":"先查先例，再决定改造和对照","matrix":"逐问落实改造矩阵，缺来源时记录原因","provided_only":"只依题设推导，不做额外先例检索"}),
        q(4, "solver_stack", "求解工具", "是否限制软件或求解器？选择商业求解器不会自动安装或授权。", "auto", SOLVERS),
        q(4, "deadline", "交付时间", "填写包含时区的 ISO 时间，如 2027-09-01T20:00+08:00，留空则未设定。", "", kind="string"),
        q(4, "budget_minutes", "总耗时预算", "允许多少分钟？0 表示未另设上限。", 0, kind="integer", minimum=0),
        q(4, "max_parallel", "并发上限", "最多允许同时执行多少项任务？关闭子代理时实际为 1。", 3, kind="integer", minimum=1),
        q(4, "compute_budget", "计算预算", "在授权范围内如何安排计算费用与可选实验？", "balanced",
          {"economy":"优先低成本与可复算","balanced":"平衡时间与精度","full":"预算允许时充分验证"}),
        q(5, "default_variants", "未指定图型数", "未点名的图始终只出一种，比较方案在逐图计划中指定。", 1, kind="integer", minimum=1, maximum=1),
        q(5, "figures", "逐图计划", "每张图要回答什么问题，什么观测会推翻判断？请展示适用的合成样图，确认变量、单位、表达、单图或多面板、入稿宽度和候选总数。默认每图一版。",
          {}, kind="object", example={"fig_q1_result":{"variants":1,"types":["calibration"],
                                     "purpose":"误差集中在哪些预测水平？","brief":{"actual":"y","predicted":"pred","width_mm":145}},
                                    "fig_q2_corr":{"variants":2,"types":["相关矩阵热图","气泡热图"]}}),
        q(7, "writing_style", "论文风格", "选一种组织方法。个人模式读取本次明确指定的本地论文，只保留结构统计。题型、模型和结论由新题决定。", "preset",
          writing_reference.STYLES.copy()),
        q(7, "writing_reference", "本地参考论文", "个人模式请指定相应的 PDF。现场定制也接受 DOCX、Markdown、TXT 或 TeX。核对结构和需看原页的位置。",
          None, kind="path_or_object", when="writing_style in (personal_cumcm, personal_mcm, reference)",
          example="本地 PDF 路径。补看图信息时用对象，含 path、sha256 和 observations。运行 mma kb style 查看可用标记。"),
        q(7, "decision_page", "英文决策页", "题面是否要求 Memo、Letter、工程推荐、政策简报或风险沟通页？说明读者及需要的单页格式。另制的简报仍需核对是否须并入论文和计页。", {}, kind="object",
          example={"genre":"memo","audience":"Operations team","formats":["pdf","docx","pptx"],"stock":"Letter"},
          schema={"type":"object","additionalProperties":False,
                  "properties":{"genre":{"enum":["memo","letter","engineering","policy","risk"]},
                                "audience":{"type":"string","maxLength":65},"stock":{"enum":["A4","Letter"]},
                                "coverage":{"anyOf":[{"const":"all"},{"type":"array","minItems":1,"uniqueItems":True,
                                                       "items":{"type":"string"}}]},
                                "formats":{"type":"array","minItems":1,"uniqueItems":True,"items":{"enum":["pdf","docx","pptx"]}}}}),
        q(7, "paper_sections", "论文章节", "是否指定自定义章节顺序？空列表随赛制规划，保留所有必需章节。", [], kind="string_list"),
        q(8, "code_delivery", "代码复现方式", "需要可独立运行的 Python 代码包吗？先审核脚本，再在本机明确允许无参复算。选择其他语言时保留原语言的复现命令。", "workspace",
          {"click_to_run":"独立 Python 目录和无参 main.py，逐项比对结果","workspace":"保留项目脚本、依赖和运行说明"}),
        q(5, "plot_bridge", "可复用绘图数据", "除正式绘图外还需哪些可编辑数据或脚本？外部软件脚本须另行实跑和读图，初始只作参考。", "python_only",
          {"python_only":"只要正式图及其可复算来源","tables":"CSV、MAT 与元数据","matlab_script":"数据与无参 MATLAB 脚本","origin_bundle":"数据与 Origin 列说明和步骤","both":"两套辅助文件"}),
        q(8, "submission_channel", "提交场景", "电子稿、纸质稿或赛后研究？按本届要求分开处理承诺书、编号页、匿名稿与支撑材料。", "electronic",
          {"electronic":"电子提交","paper":"纸质提交","both":"分别准备纸质稿与电子稿","research":"赛后研究或练习"}),
        q(8, "submission_files", "指定提交文件", "按题面复核附件中的必交文件名，列出 submission 目录内的精确文件名。未规定则留空。", [],
          kind="string_list", example=["result1.xlsx", "result2.xlsx"]),
        q(8, "ai_disclosure", "AI 使用记录", "按本届规定核实可用范围及披露位置。记录实际工具、版本、用途、人工复核和必要材料，不填写身份或凭据。", "record",
          {"record":"按当届规则如实记录", "template":"按指定声明模板记录", "verify":"规则待核，先核对允许范围与披露要求"}),
        q(7, "citation_style", "引用样式", "在模板允许的范围内选择引用样式。", "preset",
          {"preset":"随赛制模板","numeric":"顺序编码","author_year":"作者年份"}),
    ]


def questions(preset_id: str | None = None, diagram_engine: str | None = None) -> list[dict[str, Any]]:
    visible = _extra_questions() + _core_questions(preset_id, diagram_engine)
    for question in visible:
        key = question["key"]
        if key == "visual_profile":
            from . import visual_profile
            question["default"] = visual_profile.normalize(preset_id, {})
            question["schema"] = visual_profile.SCHEMA
            question["notes"] = "中文国赛默认图外题注。多面板只保留 (a) 加至多八字。column_mm 只能收窄模板，minimum_gap_pt 用印刷点。"
        if key in ("figure_types","figure_variants","variant_targets"):
            question["compatibility_only"] = True
            if key != "variant_targets":
                question.update(required=False, required_when="compatibility mode and figures is empty")
            question["label"] = "兼容配置 · " + question["label"]
        if key == "subproblem_plans":
            question["parameters"] = {k:list(v) for k,v in SUBPROBLEM_OPTIONS.items()}
        if key == "figures":
            from .visual import PROFILE_GROUPS
            question["gallery"] = "designs"
            question["parameters"] = {"data_profile.kind":list(PROFILE_GROUPS),"types":list(gallery.DESIGNS)}
            question["notes"] = "物理场用 field 或 pde，矩阵用 matrix，地理数据用 spatial。来源建议写 results/ 或 data/ 下的相对路径，论文位置写可定位的章节或标签。"
        if key == "diagram_templates":
            question.update(required=False, required_when="diagram_engine in (html, drawio)")
        if key == "default_variants":
            question.update(required=False, fixed=True)
        if key in ("diagram_engine", "diagram_style", "diagram_templates", "diagram_palette",
                   "illustration_style", "flow_per_problem", "editable_pptx", "figure_3d_mode"):
            question["group"] = "diagrams"
        elif key in ("stats_en_abstract", "template_mode", "template_path"):
            question["group"] = "writing"
        elif question["group"] == "literature_and_ai_services" or key in ("deliverables", "submission_check"):
            question["group"] = "qa_and_compilation"
    order = {g["id"]: n for n, g in enumerate(INTAKE_GROUPS)}
    return sorted(visible, key=lambda row: order[row["group"]])

SECTIONS = {
    "startup": ("启动选择", "get_startup_checklist", "mma intake", "用户确认并通过适用性校验"),
    "contests": ("赛制与模板", "get_contest_spec", "mma presets", "按赛制通过交付检查"),
    "topic_triage": ("多题横评决策表","recommend_modeling_methods","mma model triage","不产生获奖概率。先排除硬约束，再复核排名对目标的敏感度。"),
    "modeling": ("建模方法", "recommend_modeling_methods", "mma model", "方法假设、比较和独立验证有据可查"),
    "laboratory": ("专项求解与复算", "recommend_modeling_methods", "mma model examine", "核对适用条件和逐项复算边界"),
    "algorithms": ("算法与求解器", "recommend_modeling_methods", "mma model algo-spec", "复算结果与接口契约一致"),
    "figures": ("图库与出版", "browse_figure_gallery", "mma figure catalog", "与确认的数量、类型及版式一致"),
    "writing": ("写作与审稿", "manage_evidence", "mma evidence review", "规则、引用、图表与断言复核"),
    "services": ("外部服务", "get_credential_guide", "mma config list", "已授权且本机就绪，记录服务调用或退回原因"),
    "routes": ("按需任务指南", "browse_capabilities", "mma capabilities routes", "只读取对应指南并确认适用字段"),
    "skills": ("跨宿主技能", "get_startup_checklist", "mma setup --check", "技能入口和确认协议同步"),
    "workflow": ("执行与交付", "manage_execution", "mma workflow", "通过任务、产物与证明链审计"),
}

def _records(section):
    from . import config, modeling_kb, installer
    if section == "startup":
        for q in questions():
            parameters = {"type":q["type"], "choices":q["choices"], "catalog":q.get("catalog",q.get("gallery"))}
            if q.get("additional_catalog"):
                parameters["additional_catalog"]=q["additional_catalog"]
            parameters.update({k:q[k] for k in ("minimum","maximum","fixed","compatibility_only","parameters") if k in q})
            yield dict(id=q["key"],name=q["label"],description=q["prompt"],scenario=q["group"],
                       conditions=q.get("required_when"),recommended=q["default"],parameters=parameters,
                       example=q.get("example",q["default"]),cli_flag="--"+q["key"].replace("_","-"))
    elif section == "contests":
        from . import workspace
        for k, p in _get_presets().items():
            yield dict(id=k,name=p["name"],scenario=p["scene"],description=p["mode"],parameters=p,
                       example={"preset":k},rules=workspace.get_preset_official_rules(k))
    elif section == "topic_triage":
        from .triage import guide
        yield dict(id="topic_triage",**guide())
    elif section == "modeling":
        for method in modeling_kb._load_index()["methods"]:
            k = method["knowledge"]
            yield dict(id=method["id"],name=method["name"],scenario=method["domain"],
                       description=method["solver_tier"]+" · "+k["solver"]["scope"],
                       solver_tier=method["solver_tier"],exclusions=k["exclusions"],
                       recommended=method["role_tier"],parameters=method.get("facets",{}),
                       conditions=method.get("problem_signatures",[]),example={"method_ids":[method["id"]]})
    elif section == "algorithms":
        for item in modeling_kb.list_reusable_algorithms()["items"]:
            yield dict(id=item["id"],name=item["function"],description=item["summary"],scenario=item["domain"],
                       dependencies=["numpy","scipy"],example={"algorithm_ids":[item["id"]]})
    elif section == "laboratory":
        for key,description in laboratory.FUNCTIONS.items():
            operators=[k for k,ref in laboratory.OPERATORS.items() if ref==key]
            yield dict(id=key,name=key.split(".")[1],description=description,
                       parameters=dict(validation=operators),example={"algorithm_ids":[key]},
                       conditions="用 mode=laboratory 和 algo_ref 查看实参、范围及复算示例。")
    elif section == "figures":
        for entry in gallery.summary():
            yield dict(**entry,example={"section":entry["id"]},parameters={"intake_field":entry["field"]},
                       available=entry["total"]>0, description=f"本地目录共 {entry['total']} 项")
    elif section == "writing":
        for k,name in WRITING_STEPS:
            yield dict(id=k,name=name,parameters={"writing_style":dict(writing_reference.STYLES)})
    elif section == "services":
        for c in config.credential_catalog()["credentials"]:
            yield dict(id=c["section"],name=c["title"],available=c["configured"],description=c["fallback_when_skipped"],
                       network=True,cost="按供应商计费规则",authorization=True,dependencies=c["required_fields"],
                       parameters=c["used_by"],recommended="opt_in")
    elif section == "routes":
        from . import routing
        yield from routing.records(questions())
    elif section == "skills":
        for pack, folder in installer.iter_pack_skills()[1]:
            yield dict(id=folder.name,name=folder.name,description=pack,example=f"skills/{pack}/{folder.name}/SKILL.md",
                       available=(folder/"SKILL.md").is_file())
    elif section == "workflow":
        from . import execution
        for action in execution.ACTIONS:
            yield dict(id=action,name=action,example={"action":action},conditions="需已确认工作区")


def ids(section):
    return [r["id"] for r in _records(section)]


def browse(section="overview", *, query="", offset=0, limit=20):
    if type(limit)!=int or not 1<=limit<=100 or type(offset)!=int or offset<0 or not isinstance(query,str):
        return {"ok":False,"error":"query 应为文字，offset 非负，limit 范围 1 到 100。"}
    if section=="overview":
        rows = [dict(id=k, name=v[0],total=len(ids(k)),mcp=v[1],cli=v[2],acceptance=v[3]) for k,v in SECTIONS.items()]
    elif section in SECTIONS:
        title, tool, cli, acceptance = SECTIONS[section]
        rows = []
        for row in _records(section):
            rows.append(dict(description=title, scenario=title, recommended="按任务选择", parameters={}, example=None,
                             conditions="按项目需要", dependencies=[], available=True, network=False, cost="本地",
                             authorization=False, mcp=tool, cli=cli, acceptance=acceptance) | row)
    else:
        return {"ok":False,"error":"Unknown section","sections":list(SECTIONS)}
    if query:
        rows = [r for r in rows if query.casefold() in json.dumps(r,ensure_ascii=False).casefold()]
    return dict(ok=True,section=section,total=len(rows),items=rows[offset:offset+limit],
                next_offset=offset+limit if len(rows)>offset+limit else None)


def markdown():
    lines = ["# MathAgent 2.0 能力目录", "",
             "本页由登记表生成。使用 `mma capabilities <目录>` 查参数与来源，使用 `mma capabilities --check` 检查覆盖范围。",
             "", "| 目录 | 能力 | 条目 | CLI | MCP |", "|---|---|---:|---|---|"]
    for r in browse()["items"]:
        lines.append(f"| {r['id']} | {r['name']} | {r['total']} | `{r['cli']}` | `{r['mcp']}` |")
    specs = questions()
    for group in INTAKE_GROUPS:
        lines.extend(["", "## "+group["title"], "", group["description"], ""])
        for q in specs:
            if q["group"]!=group["id"]:
                continue
            choices = q.get("choices") or []
            label = "、".join(str(v) for v in choices) if choices else q["type"]
            lines.append(f"- **{q['label']}** `{q['key']}`　{label}。{q['prompt']}")
            for name, options in q.get("parameters", {}).items():
                lines.append(f"  - `{name}` 可选 " + "、".join(options))
    lines.extend(["", "## 技能入口", ""])
    for row in _records("skills"):
        lines.append(f"- [{row['id']}]({row['example']})")
    return "\n".join(lines)+"\n"


def skill_instructions():
    from . import routing
    groups = " → ".join(row["title"].split(". ", 1)[1] for row in INTAKE_GROUPS)
    return f"""<!-- MMA2:BEGIN -->
## MathAgent 通用执行约定

{routing.table()}

- 新竞赛先用 get_startup_checklist(summary=true)、get_credential_guide、browse_capabilities。先选分组、集中、专业或历史模式。按 confirmation.ask_next 核对 {groups}。说明 preflight 只读抽样、指定文件、仿真与逐问 subproblem_plans。允许展开、示例、返回。回显每项来源、警告、待定条件与外部授权。仅经同意填 accepted_groups 或 accepted_fields。等最终确认再建项目。未经允许不联网、不传数据、不付费。
- 选题、文献、逐问共创、仿真和导出按阶段读 references/project-options.md。续跑 manage_execution status，按 ready 和读写范围 claim，凭 owner 与 lease 提交 complete。上游只读，需批准时等用户。中断用 handoff / takeover。数据、实验、断言用 manage_evidence 登记。先核来源再冻结研究设计，按 references/evidence-workflow.md 查细节。
- 按 references/research.md 用 recommend_modeling_methods 的 research_strategy 找强参照和反例。深入推导先核 MODEL_DESIGN.json，用 design、diagnose、compare 区分假设与贡献。逐问读 references/verification.md，查 help，再用 verify。预测隔离未来数据，物理查量纲守恒收敛，优化回代全部约束，证明检查论域与反例，仿真明示边界。保留负结果。不能拿最终留出挑模型。
- 绘图需求组主动用 figure_studio menu 展示版式、色卡、original_examples。browse_figure_gallery 和 inspect_visual 查全库和参考图。sample 只用合成数据。确认读者问题、单位、印刷宽度、参考偏好、组别颜色。按 .mh/figure_plan.json 和 figures 逐图确认 variants、types，默认只出一种。多个版本等用户选择。仅 triplet_required 或 triplet_plus_eda 要求三角色。
- 核心图先读 references/original-figures.md、references/figure-selection.md。按数据字典核实角色和分母，在实表上 consult，查 evidence、discovery、support_checks 和 inventions。复算反例，比较表格或不画的价值。按 references/figure-studio.md 用 render 或 mathagent_kit.author.draw 创作。独立绘图走 standalone，已有项目外部成图可用 proof。实看彩色与灰度，重绘后再 accept，figure review 绑定依据。编译后用 page 看入稿效果。看不到就保留待审。TikZ 读 references/tikz.md。
- 写作交付读 references/publication.md。bind 与 render 关联正文数值。独立审稿与 AI 说明读 references/review.md，另开隔离会话，冻结意见再揭盲。交付前 quality、workflow audit 核对 unmet 与 evidence，package 后查依赖。严禁虚构结果、引用、证明或审阅，工程分不能代替数学评价。
<!-- MMA2:END -->"""
