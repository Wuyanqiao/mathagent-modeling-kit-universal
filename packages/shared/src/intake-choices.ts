import type { Locale } from './i18n'
import type { IntakeField, IntakeFields, IntakeQuestion } from './intake'

type Pair = [zh: string, en: string]
type Labels = Record<string, Pair>
type Choices<T> = T extends boolean ? 'true' | 'false'
  : T extends string[] ? T[number] : T extends string ? T : never
// Literal unions in the contract must have both translations at compile time.
type ChoiceTable = {
  [K in IntakeField as string extends Choices<IntakeFields[K]> ? never
    : [Choices<IntakeFields[K]>] extends [never] ? never : K]: Record<Choices<IntakeFields[K]>, Pair>
} & Partial<Record<IntakeField, Labels>>

const styles = {
  clean_open: ['简洁开放式坐标轴', 'Open axes without gridlines'],
  soft_grid: ['柔和横向网格', 'Soft horizontal gridlines'],
  framed_journal: ['期刊式四边框', 'Boxed journal plot'],
  minimal_bare: ['极简留白', 'Minimal axes and extra space'],
  bold_edge: ['加粗轮廓与标记', 'Bold outlines and markers'],
  crisp_dark: ['白底深色轴框', 'Dark axes on white'],
} satisfies Labels

const presets: Labels = {
  cumcm: ['全国大学生数学建模竞赛', 'CUMCM'],
  mcm: ['美国大学生数学建模竞赛', 'MCM / ICM'],
  huawei: ['华为杯研究生数学建模竞赛', 'Huawei Cup graduate competition'],
  mathorcup: ['MathorCup 数学应用挑战赛', 'MathorCup'],
  'mathorcup-bigdata': ['MathorCup 大数据竞赛', 'MathorCup Big Data'],
  apmcm: ['亚太地区大学生数学建模竞赛', 'APMCM'],
  'apmcm-zh': ['亚太杯中文赛', 'APMCM Chinese division'],
  stats: ['全国大学生统计建模大赛', 'National Statistical Modeling Competition'],
  shuweibei: ['数维杯', 'Shuwei Cup'],
  diangongbei: ['电工杯', 'Electrical Engineering Cup'],
  wuyi: ['五一数学建模竞赛', 'May Day Modeling Competition'],
  changsanjiao: ['长三角数学建模竞赛', 'Yangtze River Delta Competition'],
  dongsansheng: ['东北三省数学建模联赛', 'Northeast China Modeling League'],
  huashubei: ['华数杯', 'Huashu Cup'],
  huazhong: ['华中杯', 'Huazhong Cup'],
  'default-zh': ['通用中文论文', 'General paper in Chinese'],
  'default-en': ['通用英文论文', 'General paper in English'],
}

function presetLabels(): Labels {
  const result: Labels = {}
  for (const [id, [zh, en]] of Object.entries(presets)) {
    const english = ['mcm', 'apmcm', 'default-en'].includes(id)
    for (const format of ['LaTeX', 'Word']) {
      result[id + (format === 'Word' ? '-docx' : '')] = [
        zh + '（' + (english ? '英文' : '中文') + format + '）',
        en + ' · ' + (english ? 'English' : 'Chinese') + ' · ' + format,
      ]
    }
  }
  return result
}

const palettes: Labels = {
  auto_cns: ['按学科自动匹配顶刊配色', 'Match a journal palette to the subject'],
  soft: ['柔和明亮', 'Soft and bright'],
  tableau: ['Tableau 分类色', 'Tableau categorical'],
  npg: ['自然出版集团配色', 'Nature Publishing Group'],
  nejm: ['新英格兰医学杂志配色', 'New England Journal of Medicine'],
  science: ['经典工程配色', 'SciencePlots engineering'],
  colorblind: ['Wong 色盲友好配色', 'Wong accessible palette'],
  journal: ['期刊低饱和配色', 'Muted journal colors'],
  elegant: ['淡蓝与暖橙', 'Light blue and warm orange'],
  nature: ['自然期刊深蓝配色', 'Nature deep blue'],
  okabe_ito: ['冈部与伊藤无障碍配色', 'Okabe–Ito accessible palette'],
  tol_muted: ['Paul Tol 柔和色', 'Paul Tol muted'],
  tol_vibrant: ['Paul Tol 鲜明色', 'Paul Tol vibrant'],
  nord: ['北欧冷调', 'Nord cool tones'],
  morandi: ['莫兰迪灰调', 'Morandi muted tones'],
  sunburst: ['日光暖色', 'Sunburst'],
  ocean: ['海洋蓝', 'Ocean blues'],
  coral: ['珊瑚色', 'Coral'],
  spring: ['春日配色', 'Spring colors'],
  retro: ['复古配色', 'Retro colors'],
  dutch_field: ['荷兰田野', 'Dutch field'],
  wine: ['葡萄酒红', 'Wine reds'],
  pastel: ['柔和粉彩', 'Pastel colors'],
  earth_forest: ['大地与森林', 'Earth and forest'],
  teal_orange: ['青绿与橙色', 'Teal and orange'],
  candy: ['糖果色', 'Candy colors'],
  sage_rose: ['鼠尾草绿与玫瑰粉', 'Sage and rose'],
  plum_gold: ['梅紫与金色', 'Plum and gold'],
  cobalt_coral: ['钴蓝与珊瑚色', 'Cobalt and coral'],
  moss_clay: ['苔绿与陶土色', 'Moss and clay'],
  flamingo: ['火烈鸟粉', 'Flamingo pink'],
  desert: ['沙漠暖色', 'Desert tones'],
  peacock: ['孔雀蓝绿', 'Peacock colors'],
  aurora: ['极光色', 'Aurora colors'],
  vivid_bold: ['鲜明高对比', 'Vivid high contrast'],
  mint_lav: ['薄荷绿与薰衣草紫', 'Mint and lavender'],
  cns_bio_med: ['生物医学期刊', 'Biology and medicine'],
  cns_phys_eng: ['物理与工程期刊', 'Physics and engineering'],
  cns_energy_env: ['能源与环境期刊', 'Energy and environment'],
  cns_mat_chem: ['材料与化学期刊', 'Materials and chemistry'],
  cns_ai_comp: ['人工智能与计算期刊', 'AI and computing'],
  cns_inter_soc: ['交叉学科与社会科学期刊', 'Interdisciplinary and social sciences'],
  cns_nature_flagship: ['《自然》综合配色', 'Nature collection'],
  cns_science_flagship: ['《科学》综合配色', 'Science collection'],
  cns_cell_flagship: ['《细胞》综合配色', 'Cell collection'],
  cns_nature_2025_pmc11711098: ['自然 2025 · 人工智能流程图', 'Nature 2025 · AI workflow'],
  cns_nature_2025_pmc12119340: ['自然 2025 · 能源环境流程图', 'Nature 2025 · Energy workflow'],
  cns_nature_2025_pmc12222024: ['自然 2025 · 交叉学科流程图', 'Nature 2025 · Interdisciplinary workflow'],
  cns_nature_2025_pmc12727508: ['自然 2025 · 物理工程流程图', 'Nature 2025 · Engineering workflow'],
  cns_science_2026_pmc13322399: ['科学 2026 · 交叉学科特征图', 'Science 2026 · Interdisciplinary characterization'],
  cns_science_2025_pmc12288761: ['科学 2025 · 生物医学机理图', 'Science 2025 · Biomedical mechanism'],
  cns_science_2025_pmc13698566: ['科学 2025 · 材料化学多面板图', 'Science 2025 · Materials and chemistry panels'],
  cns_cell_2025_pmc12340670: ['细胞 2025 · 生物医学图文摘要', 'Cell 2025 · Biomedical graphical abstract'],
  cns_cell_2025_pmc12790861: ['细胞 2025 · 生物医学机理图', 'Cell 2025 · Biomedical mechanism'],
  cns_cell_2024_pmc10965243: ['细胞 2024 · 生物医学图文摘要', 'Cell 2024 · Biomedical graphical abstract'],
  random: ['为项目随机选定一套配色', 'Pick a random palette for this project'],
  custom: ['自定义颜色', 'Custom colors'],
}

const widths: Labels = {
  single: ['单栏', 'Single column'], double: ['双栏', 'Double column'], full: ['通栏', 'Full width'],
  half: ['半幅', 'Half width'], minimum: ['最小宽度', 'Minimum width'], text_column: ['正文栏', 'Text column'],
  one_and_half: ['一栏半', 'One and a half columns'],
  one_and_half_min: ['一栏半最小宽度', 'Narrowest one-and-a-half column'],
  one_and_half_max: ['一栏半最大宽度', 'Widest one-and-a-half column'],
}
function journalLabels(): Labels {
  const labels: Labels = { preset_auto: ['按当前版面自动选宽度', 'Fit the current page layout'] }
  const journals: Record<string, Record<string, number>> = {
    Nature: { single: 89, one_and_half_min: 120, one_and_half_max: 136, full: 183 },
    Science: { single: 57, double: 121, full: 184 }, Cell: { single: 85, one_and_half: 114, full: 174 },
    PLOS: { minimum: 66.8, text_column: 132, full: 190.5 },
    Elsevier: { minimum: 30, single: 90, one_and_half: 140, full: 190 },
    IEEE: { single: 88.9, full: 182 }, BMC: { half: 85, full: 170 }, ACS: { single: 82.55, full: 177.8 },
  }
  for (const [journal, sizes] of Object.entries(journals)) {
    for (const [key, mm] of Object.entries(sizes)) {
      const [zh, en] = widths[key]!
      labels[journal.toLowerCase() + '_' + key] = [journal + ' · ' + zh + ' ' + mm + ' 毫米', journal + ' · ' + en + ' ' + mm + ' mm']
    }
  }
  return labels
}

const labels: ChoiceTable = {
  control_mode: {
    recommended: ['推荐配置', 'Recommended settings'], grouped: ['分组确认', 'Review by group'],
    expert: ['逐项自定义', 'Customize every setting'], history: ['沿用已有项目设置', 'Reuse a previous project’s settings'],
  },
  execution_rhythm: {
    integrated: ['按建模阶段统一推进', 'Work through the project by stage'],
    subproblem_co_research: ['逐问共同分析与求解', 'Collaborate on one subproblem at a time'],
  },
  contest_year: { preset: ['使用赛制预设年份', 'Use the preset year'] },
  preset: presetLabels(),
  problem_scope: { all: ['全部子问题', 'All subproblems'], '1,2': ['仅第 1、2 问', 'Subproblems 1 and 2 only'] },
  simulation_mode: {
    none: ['无需外部仿真', 'No external simulation'], local: ['仅做本地仿真实验', 'Local experiments only'],
    official_live: ['授权后调用官方仿真接口', 'Use the live official API with permission'],
    local_surrogate: ['用本地代理模型模拟', 'Simulate with a local surrogate'],
    archived: ['仅核对已有官方日志', 'Review archived official logs only'],
    official: ['按官方流程验证成绩', 'Require official validation'],
  },
  cleaning_policy: {
    traceable: ['记录清洗过程和前后统计', 'Log cleaning steps and before-and-after statistics'],
    inspect_only: ['只检查，处理前先确认', 'Inspect and ask before making changes'],
    provided: ['按提供的规范清洗', 'Apply the supplied cleaning rules'],
  },
  missing_policy: {
    diagnose: ['先诊断缺失原因', 'Diagnose missing values first'], keep: ['保留并标记缺失值', 'Keep and flag missing values'],
    drop: ['删除缺失记录并报告影响', 'Drop incomplete records and report the impact'],
    impute: ['用训练集估算并填补缺失值', 'Impute using the training data'],
  },
  additional_data: {
    provided_only: ['仅使用已提供的数据', 'Use supplied data only'], ask: ['数据不足时询问我', 'Ask me about missing data'],
    public: ['允许查找可核验的公开数据', 'Allow verifiable public data'],
  },
  data_source: {
    pasted: ['在对话中粘贴题目或数据', 'Paste the problem or data in chat'],
    none: ['无外部数据文件', 'No external data files'], workspace_data: ['使用工作区内的数据', 'Use the workspace data folder'],
  },
  data_copy_policy: {
    copy_to_data: ['复制到工作区数据目录（推荐）', 'Copy to the workspace data folder (recommended)'],
    reference_only: ['保留原位置，仅引用路径', 'Reference files in their original location'],
  },
  stats_data_fallback: {
    provided_only: ['仅用已提供的数据', 'Use supplied data only'], public_only: ['只补充公开数据', 'Add public data only'],
    simulation_only: ['只用模拟数据验证方法', 'Validate methods with simulated data only'],
    public_then_simulation: ['优先公开数据，不足时用模拟数据演示', 'Try public data first, then a simulated example'],
  },
  model_depth: {
    compact: ['简明建模，便于复核', 'Concise and easy to verify'], balanced: ['兼顾效率与深度', 'Balance speed and depth'],
    advanced: ['深入推导并复算验证', 'Detailed derivations and verification'],
  },
  prior_strategy: {
    scout: ['先查先例再选方案', 'Survey prior work before choosing a method'],
    matrix: ['逐问对照已有方法与改进点', 'Compare methods and adaptations for each subproblem'],
    provided_only: ['只根据题设推导', 'Derive from the problem statement alone'],
  },
  model_preference: {
    auto_hmml: ['按题意与数据自动选模', 'Match models to the problem and data'],
    interpretable_first: ['优先可解释模型', 'Favor interpretable models'],
    optimization_first: ['优先运筹与多目标优化', 'Favor operations research and multi-objective optimization'],
    ml_hybrid: ['结合传统模型与可解释机器学习', 'Combine classical models with interpretable machine learning'],
    statistical_causal: ['优先统计与因果推断', 'Favor statistical and causal inference'],
    classic: ['稳健的经典模型', 'Robust classical models'], mechanistic: ['优先机理推导', 'Favor mechanistic derivation'],
    innovation: ['针对已验证的缺陷改进模型', 'Improve the model based on measured weaknesses'],
    ensemble: ['融合多个模型', 'Combine several models'], efficient: ['优先节约时间与算力', 'Minimize time and computing costs'],
  },
  baseline_strategy: {
    adaptive: ['按目标选择对照方法', 'Choose comparisons to fit each objective'],
    strict_arena: ['对照基准模型与改进模型', 'Compare a baseline with an improved model'],
    multi_candidate_arena: ['比较基准与至少两类候选算法', 'Compare a baseline with at least two algorithm families'],
  },
  risk_and_sanity: {
    strict_both: ['检查风险、量纲和守恒关系', 'Check risks, units and conservation laws'],
    strict_with_critic: ['增加独立审查，核对假设与代码', 'Add an independent review of assumptions and code'],
  },
  validation_plan: {
    adaptive: ['按研究目标选择验证方式', 'Match validation to the research goal'],
    cv_and_diagnostics: ['交叉验证与统计诊断', 'Cross-validation and diagnostics'],
    comprehensive: ['综合验证、分析不确定性并做消融实验', 'Include uncertainty analysis and ablation studies'],
    mechanistic_conservation: ['核验方程、边界条件和守恒律', 'Verify equations, boundaries and conservation laws'],
  },
  sensitivity_mode: {
    oat_and_l4: ['逐个改变参数，覆盖全部四级假设', 'Vary one parameter at a time, including all L4 assumptions'],
    global_sobol_mc: ['全局 Sobol 灵敏度与蒙特卡洛压力测试', 'Global Sobol sensitivity and Monte Carlo stress tests'],
  },
  decision_checkpoints: {
    key_decisions: ['只在关键决策前确认', 'Pause for key decisions'], every_stage: ['每个阶段都确认', 'Pause after each stage'],
    milestone_summary: ['汇总里程碑，仅在高风险或受阻时暂停', 'Summarize milestones and pause for risks or blockers'],
  },
  solver_stack: {
    auto: ['按本机环境自动选择', 'Choose from available solvers'], python: ['Python 开源工具', 'Open-source Python tools'],
    scipy_highs: ['SciPy 与 HiGHS', 'SciPy with HiGHS'], ortools: ['谷歌 OR-Tools', 'Google OR-Tools'],
    gurobi: ['Gurobi（需授权）', 'Gurobi (license required)'], matlab: ['MATLAB（需授权）', 'MATLAB (license required)'],
    r: ['R 统计计算', 'R statistical computing'],
  },
  compute_budget: {
    economy: ['节省算力', 'Minimize computation'], balanced: ['平衡用时与精度', 'Balance runtime and accuracy'],
    full: ['在预算内充分验证', 'Use the available budget for thorough checks'],
  },
  run_mode: { auto: ['自动推进各阶段', 'Continue through all stages'], checkpoint: ['每个阶段结束后暂停确认', 'Pause after each stage'] },
  subagent_mode: {
    off: ['由单个助手顺序处理', 'Use one agent in sequence'], auto: ['按任务量自动安排并行', 'Parallelize when useful'],
    parallel: ['多个助手并行处理', 'Run multiple agents in parallel'],
  },
  fast_mode: { false: ['标准流程', 'Standard workflow'], true: ['快速推进并保留合规检查', 'Fast workflow with compliance checks'] },
  bigdata: { false: ['常规数据规模', 'Standard datasets'], true: ['大数据模式', 'Large datasets'] },
  plot_bridge: {
    python_only: ['正式图和可复算源码', 'Final plots and reproducible source code'],
    tables: ['附 CSV、MAT 和元数据', 'Include CSV, MAT and metadata'],
    matlab_script: ['附数据与 MATLAB 脚本', 'Include data and a MATLAB script'],
    origin_bundle: ['附数据与 Origin 绘图说明', 'Include data and Origin instructions'],
    both: ['同时附 MATLAB 与 Origin 文件', 'Include MATLAB and Origin files'],
  },
  figure_style: { ...styles, academic: ['标准学术风格', 'Standard academic plots'], nature: ['自然期刊极简风格', 'Minimal Nature style'] },
  figure_roles: {
    purpose_driven: ['按结论和证据选图', 'Choose plots to support the findings'],
    evidence_first: ['先核实数据和比较依据', 'Verify data and comparisons first'],
    triplet_required: ['逐问绘制结果、对比、验证和路线图', 'Show results, comparisons, validation and workflow for each problem'],
    triplet_plus_eda: ['另加数据探索图', 'Also include exploratory plots'],
  },
  figure_types: { auto: ['按数据自动选择图型', 'Choose plot types from the data'] },
  figure_variants: { '1': ['每张图直接定稿', 'One final plot'], '2': ['为指定图比较两种图型', 'Compare two designs for selected plots'] },
  figure_palette: palettes,
  figure_language: {
    follow_preset: ['跟随赛制默认语言（推荐）', 'Use the contest language (recommended)'],
    zh: ['中文标注', 'Chinese labels'], en: ['英文标注', 'English labels'],
  },
  figure_layout: {
    single_and_multipanel: ['单图与多面板组合自动搭配', 'Mix single and multi-panel figures automatically'],
    multipanel_first: ['优先多面板组合图', 'Prefer multi-panel figures'],
    single_panel_only: ['只使用单面板图', 'Single panels only'],
    twocolumn_aware: ['适配双栏排版', 'Fit a two-column layout'],
  },
  figure_reference: {
    offline_gallery: ['离线内置图库参考', 'Use the built-in offline gallery'],
    cns_contact_sheet: ['按需联网制作顶刊构图参考表', 'Create a journal reference sheet using online examples as needed'],
    none: ['无需参考图', 'Skip reference figures'],
  },
  figure_format: {
    preset_auto: ['按论文模板自动选择格式', 'Choose the format for the paper template'],
    pdf_and_png: ['矢量 PDF 和高清 PNG', 'Vector PDF and high-resolution PNG'],
    png_only: ['仅高清 PNG', 'High-resolution PNG only'], svg_and_pdf: ['矢量 SVG 和 PDF', 'Vector SVG and PDF'],
  },
  figure_style_family: { ...styles, auto: ['按项目自动选择版式', 'Choose a layout for this project'] },
  journal_profile: journalLabels(),
  figure_purposes: {
    比大小: ['比较数值大小', 'Compare values'], 看分布: ['展示分布', 'Show distributions'],
    看关系: ['探索变量关系', 'Explore relationships'], 看分群: ['展示分组或聚类', 'Show groups and clusters'],
    看趋势: ['展示变化趋势', 'Show trends'], 看构成: ['分析组成比例', 'Show proportions'],
    看地理: ['展示地理分布', 'Map geographic patterns'], 看模型效果: ['评估模型表现', 'Evaluate model performance'],
    看效应和检验: ['展示效应与检验结果', 'Show effects and test results'], 其他: ['其他用途', 'Other purposes'],
  },
  reference_domain: {
    auto: ['按主题自动匹配', 'Match the subject automatically'], ai: ['人工智能顶会图例', 'AI conference examples'],
    cns: ['跨学科顶刊图例', 'Examples from Cell, Nature and Science'],
  },
  diagram_engine: {
    html: ['网页矢量图，可导出幻灯片', 'HTML vector diagram with slide export'],
    drawio: ['可编辑的 draw.io 图', 'Editable draw.io diagram'], tikz: ['LaTeX 原生 TikZ 图', 'Native LaTeX with TikZ'],
    'ai-schematic': ['用外部模型绘制概念示意图', 'Use an external AI model for concept diagrams'],
  },
  diagram_style: { warm_brown: ['柔和暖棕', 'Warm brown'], indigo: ['现代靛蓝', 'Modern indigo'], mono: ['黑白打印', 'Black and white'] },
  flow_per_problem: { false: ['只绘制总览图', 'Overview only'], true: ['总览图和各问流程图', 'Overview and a flowchart for each subproblem'] },
  editable_pptx: { false: ['不额外导出幻灯片', 'Skip slide export'], true: ['导出可编辑幻灯片', 'Export editable PowerPoint slides'] },
  figure_3d_mode: { off: ['仅二维图', '2D figures only'], layered_overlay: ['三维底图叠加矢量标注', '3D base with vector annotations'] },
  diagram_palette: {
    auto: ['跟随流程图风格', 'Match the diagram style'], ink: ['墨白', 'Ink on white'], blue: ['期刊蓝', 'Journal blue'],
    mist: ['雾蓝灰', 'Misty blue-gray'], print: ['黑白打印', 'Monochrome print'],
  },
  illustration_style: {
    auto: ['按项目自动选择', 'Match the project'], rich: ['细节丰富的插画', 'Detailed illustration'],
    clean: ['简洁线稿', 'Clean line drawing'], journal: ['期刊扁平插画', 'Flat journal illustration'],
    inkline: ['线描点彩', 'Stippled line drawing'], flatshape: ['块面剪影', 'Flat silhouettes'], technical: ['工程线图', 'Technical drawing'],
  },
  writing_style: {
    preset: ['按赛制推荐风格写作', 'Use the recommended contest style'],
    personal_cumcm: ['我的国赛论文风格', 'My CUMCM paper style'], personal_mcm: ['我的美赛论文风格', 'My MCM paper style'],
    derivation: ['侧重推导与理论分析', 'Emphasize derivations and theory'], data: ['侧重实验与数据分析', 'Emphasize experiments and data'],
    engineering: ['侧重工程设计与应用', 'Emphasize engineering applications'],
    international: ['国际学术报告风格', 'International research report'], reference: ['参考所提供的论文', 'Follow the supplied reference paper'],
  },
  citation_style: {
    preset: ['按赛制模板引用', 'Follow the contest template'], numeric: ['顺序编号', 'Numbered citations'], author_year: ['作者与年份', 'Author and year'],
  },
  template_mode: {
    preset: ['使用内置赛制模板', 'Built-in contest template'], custom_latex: ['自定义 LaTeX 模板', 'Custom LaTeX template'],
    custom_docx: ['自定义 Word 模板', 'Custom Word template'],
  },
  stats_en_abstract: { false: ['仅中文摘要', 'Chinese abstract only'], true: ['中英文摘要', 'Chinese and English abstracts'] },
  code_delivery: {
    click_to_run: ['独立的一键运行目录', 'Self-contained folder with a one-click launcher'],
    workspace: ['保留工作区脚本、依赖与说明', 'Keep workspace scripts, dependencies and instructions'],
  },
  submission_channel: {
    electronic: ['电子提交', 'Electronic submission'], paper: ['纸质提交', 'Printed submission'],
    both: ['纸质和电子稿', 'Print and electronic copies'], research: ['赛后研究或练习', 'Research or practice'],
  },
  ai_disclosure: {
    record: ['按赛制记录人工智能使用情况', 'Record AI use under contest rules'],
    template: ['使用指定声明模板', 'Use the required disclosure template'],
    verify: ['先核实使用限制和披露要求', 'Check restrictions and disclosure requirements first'],
  },
  deliverables: {
    paper: ['论文成稿', 'Final paper'], code: ['可复现代码与结果', 'Reproducible code and results'], figures: ['论文图表与报告', 'Figures and plot report'],
    tables: ['独立数据表', 'Standalone tables'], slides_pptx: ['可编辑幻灯片', 'Editable PowerPoint slides'],
    submission_data: ['竞赛提交数据', 'Submission data files'], support_zip: ['支撑材料压缩包', 'Supporting materials archive'],
  },
  submission_check: {
    official_strict: ['严格检查官方要求', 'Check official requirements'],
    official_plus_support_zip: ['另查支撑材料清单与大小', 'Also check supporting files and archive size'],
  },
  literature_mode: {
    free_public: ['经同意联网查询公开文献', 'Search public databases with permission'],
    aminer_if_configured: ['优先使用已配置的 AMiner', 'Prefer AMiner when configured'],
    offline_provided: ['仅使用已提供的离线文献', 'Use supplied references offline'],
  },
  ai_diagram_opt_in: {
    offline_vector: ['仅在本机绘制矢量图', 'Draw vector diagrams locally'],
    external_if_configured: ['允许已配置的外部模型绘制示意图', 'Use the configured external model for diagrams'],
  },
  vision_qc_mode: {
    host_and_deterministic: ['当前助手看图并运行本地检查', 'Review figures with the current agent and local checks'],
    external_if_configured: ['优先使用已配置的视觉模型', 'Prefer the configured vision model'],
    deterministic_only: ['只运行本地图表检查', 'Run local figure checks only'],
  },
  reviewer_mode: {
    host_self_review: ['当前助手自审与本地质检', 'Self-review with local checks'],
    independent_host: ['在独立会话中盲审', 'Blind review in a separate session'],
    external_if_configured: ['优先使用已配置的外部评审', 'Prefer the configured external reviewer'],
  },
  qa_gate_mode: {
    strict_stage_gates: ['每个阶段都做质量检查', 'Run quality checks at every stage'],
    strict_plus_eval_judge: ['阶段检查后增加六维终审', 'Add a final review across six criteria'],
  },
  impact_audit: {
    snapshot_and_check: ['记录里程碑并在修改后核对一致性', 'Save milestones and verify consistency after changes'],
    continuous_strict: ['每阶段结束和编译前都核对', 'Check after every stage and before compilation'],
  },
  claim_trace: {
    strict_l1_l4: ['核验参数来源、实验与结论', 'Trace parameters, experiments and claims'],
    strict_plus_deliverables_audit: ['另查交付文件与抽样说明', 'Also audit deliverables and sampling disclosures'],
  },
  compile_mode: {
    preset_auto: ['按模板自动编译或导出', 'Compile or export using template defaults'],
    compile_and_compliance: ['编译后核查赛制与交付要求', 'Compile and verify contest and delivery requirements'],
  },
}

/** Kit descriptions are primarily Chinese and may themselves contain API identifiers. */
export function intakeChoiceLabel(
  locale: Locale, field: IntakeField, value: string | boolean | number, kitChoiceLabels?: Record<string, string>,
): string {
  const key = String(value)
  const choices: Labels | undefined = labels[field]
  if (choices && Object.hasOwn(choices, key)) return choices[key]![locale === 'en-US' ? 1 : 0]
  const hint = kitChoiceLabels && Object.hasOwn(kitChoiceLabels, key) ? kitChoiceLabels[key]?.trim() : undefined
  const text = hint && (locale === 'zh-CN' || !/\p{Script=Han}/u.test(hint)) ? hint : key
  return text.replace(/_+/g, ' ').replace(/^[a-z]/, first => first.toUpperCase())
}

// Nested contest rules and figure settings are part of the confirmation summary.
const details: Labels = {
  no_in_figure_suptitle: ['不在图内添加总标题', 'Omit titles inside figures'],
  grid_2x2: ['两行两列布局', 'Two-by-two layout'], minimum_gap_pt: ['最小间距（磅）', 'Minimum gap (pt)'],
  column_mm: ['栏宽（毫米）', 'Column width (mm)'],
  official_site: ['官方网站', 'Official site'], organizer: ['主办方', 'Organizer'], checked_year: ['核对年份', 'Year checked'],
  body_page_limit: ['正文页数上限', 'Body page limit'], total_page_limit: ['总页数上限', 'Total page limit'],
  char_limit: ['字数上限', 'Character limit'], summary_max_pages: ['摘要页数上限', 'Abstract page limit'],
  require_toc: ['必须有目录', 'Table of contents required'], forbid_header: ['禁止页眉', 'Headers prohibited'],
  forbid_identity: ['必须匿名', 'Anonymity required'], exclude_cover_in_electronic_pdf: ['电子版不含封面', 'Omit cover from PDF'],
  ai_disclosure: ['人工智能使用声明', 'AI disclosure'], max_pdf_mb: ['论文大小上限（MB）', 'PDF size limit (MB)'],
  max_support_mb: ['支撑材料上限（MB）', 'Supporting files limit (MB)'],
  require_source_code_in_appendix: ['附录必须含源码', 'Source code required in appendix'],
  typography: ['排版要求', 'Typography'], deliverables: ['交付要求', 'Deliverables'],
  rule_status: ['核实状态', 'Verification status'], context: ['参赛信息', 'Contest information'],
  conflicts: ['规则冲突', 'Conflicts'], unresolved: ['待核实事项', 'Open questions'],
  ignored_sources: ['未采用的来源', 'Excluded sources'], sources: ['采用的来源', 'Sources'],
  aigc_limit_pct: ['人工智能生成内容比例上限（%）', 'AI content limit (%)'],
  plagiarism_limit_pct: ['重复率上限（%）', 'Similarity limit (%)'],
  year: ['年份', 'Year'], language: ['语言', 'Language'], mode: ['场景', 'Mode'], kind: ['类别', 'Category'],
  source: ['来源', 'Source'], locator: ['出处', 'Location'], division: ['组别', 'Division'],
  ai_used: ['使用了人工智能', 'AI used'], independent_work: ['独立完成', 'Independent work'],
  independent_review: ['独立评审', 'Independent review'], human_verified: ['人工核验', 'Human verification'],
}
const detailValues: Record<string, Labels> = {
  grid_2x2: { warn: ['提示检查', 'Warn'], forbid: ['禁止', 'Disallow'], allow: ['允许', 'Allow'] },
  mode: { practice: ['练习', 'Practice'], research: ['研究', 'Research'], official: ['正式比赛', 'Official contest'] },
  language: { zh: ['中文', 'Chinese'], en: ['英文', 'English'] },
  kind: { rules: ['规则', 'Rules'], notice: ['通知', 'Notice'] },
  rule_status: { unverified: ['待核实', 'Unverified'], verified: ['已核实', 'Verified'] },
  ai_disclosure: {
    required: ['必须声明', 'Required'], recommended: ['建议声明', 'Recommended'],
    required_exempt_from_page_limit: ['必须声明，声明页不计入页数', 'Required and excluded from the page limit'],
  },
}

export function intakeDetailsLabel(locale: Locale, value: unknown, key = ''): string {
  if (value == null) return '—'
  const i = locale === 'zh-CN' ? 0 : 1
  if (typeof value === 'boolean') return (value ? ['是', 'Yes'] : ['否', 'No'])[i]!
  if (Array.isArray(value)) return value.map(v => intakeDetailsLabel(locale, v, key)).join(i ? ', ' : '、') || '—'
  if (typeof value === 'object') {
    return Object.entries(value).map(([name, item]) => {
      const label = details[name]?.[i] ?? name.replaceAll('_', ' ')
      return label + ' · ' + intakeDetailsLabel(locale, item, name)
    }).join(key ? ' / ' : '\n') || '—'
  }
  const raw = String(value)
  if (Object.hasOwn(detailValues, key)) return detailValues[key]?.[raw]?.[i] ?? raw.replaceAll('_', ' ')
  if (Object.hasOwn(labels, key) && Object.hasOwn(labels[key as IntakeField]!, raw)) {
    return intakeChoiceLabel(locale, key as IntakeField, raw)
  }
  return raw
}

/** Preserve user-entered strings (including paths and titles) verbatim. */
export function intakeAnswerLabel(locale: Locale, question: IntakeQuestion, value: unknown): string {
  if (value == null || value === '') return ''
  if (Array.isArray(value)) return value.map(item => intakeAnswerLabel(locale, question, item)).join(locale === 'zh-CN' ? '、' : ', ')
  if (typeof value === 'object') return intakeDetailsLabel(locale, value)
  const { type, key, choices, choice_labels } = question
  const raw = String(value)
  if (type === 'enum' || type === 'boolean' || choices?.includes(raw) ||
      Object.hasOwn(labels[key] ?? {}, raw) || Object.hasOwn(choice_labels ?? {}, raw)) {
    return intakeChoiceLabel(locale, key, raw, choice_labels)
  }
  return raw
}
