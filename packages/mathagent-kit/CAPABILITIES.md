# MathAgent 2.0 能力目录

本页由登记表生成。使用 `mma capabilities <目录>` 查参数与来源，使用 `mma capabilities --check` 检查覆盖范围。

| 目录 | 能力 | 条目 | CLI | MCP |
|---|---|---:|---|---|
| startup | 启动选择 | 89 | `mma intake` | `get_startup_checklist` |
| contests | 赛制与模板 | 23 | `mma presets` | `get_contest_spec` |
| topic_triage | 多题横评决策表 | 1 | `mma model triage` | `recommend_modeling_methods` |
| modeling | 建模方法 | 96 | `mma model` | `recommend_modeling_methods` |
| laboratory | 专项求解与复算 | 115 | `mma model examine` | `recommend_modeling_methods` |
| algorithms | 算法与求解器 | 32 | `mma model algo-spec` | `recommend_modeling_methods` |
| figures | 图库与出版 | 13 | `mma figure catalog` | `browse_figure_gallery` |
| writing | 写作与审稿 | 9 | `mma evidence review` | `manage_evidence` |
| services | 外部服务 | 4 | `mma config list` | `get_credential_guide` |
| routes | 按需任务指南 | 8 | `mma capabilities routes` | `browse_capabilities` |
| skills | 跨宿主技能 | 1 | `mma setup --check` | `get_startup_checklist` |
| workflow | 执行与交付 | 17 | `mma workflow` | `manage_execution` |

## 1. 赛题与规则

赛别、年份、题目和问题范围，展示对应规则。

- **交互方式** `control_mode`　recommended、grouped、expert、history。先选择参与程度。推荐项需要确认，任何一组都可展开或返回修改。
- **分问参与方式** `execution_rhythm`　integrated、subproblem_co_research。整体推进还是逐问看数据、审核推导与图表方案再运行？逐问共创会在每次初次方案及方案改变时停下等待确认。
- **竞赛年份** `contest_year`　string。采用预设标注的规则版本，或给出年份。超出收录范围需另核原文。
- **使用场景与规则依据** `contest_context`　object。练习、研究还是正式参赛？按当届原文核对组别、语言、独立完成、工具披露、文件命名和页数。请说明是否需要隔离审阅。
- **赛制文件** `rules_documents`　string_list。另有格式、提交细则或 AI 使用规范吗？可指定本地 .doc、.docx、PDF 或 HTML 存档，仅作为核对依据，不运行其中的脚本。
- **竞赛与成稿预设 / Contest Preset** `preset`　cumcm、cumcm-docx、mcm、mcm-docx、huawei、huawei-docx、mathorcup、mathorcup-docx、mathorcup-bigdata、apmcm、apmcm-docx、apmcm-zh、stats、stats-docx、shuweibei、diangongbei、wuyi、changsanjiao、dongsansheng、huashubei、huazhong、default-zh、default-en。请选择本次任务的竞赛与成稿格式预设（共 23 套 2025–2026 官方规则预设，决定语言、LaTeX/Word 及官方页数/字符/匿名/AI声明红线）。
- **赛题或项目标题 / Problem or Project Title** `title`　string。请提供本次赛题简名或项目标题（例如 '2025国赛A题：光伏储能优化调度' 或 'MCM 2026 Problem C'）。
- **求解子问题范围 / Problem Scope** `problem_scope`　string。需要求解哪些子问题？全题填 'all'，部分题填逗号分隔的正整数编号（如 '1,2' 或 'q1,q2'）。

## 2. 数据与授权

来源、清洗、缺失值和补充数据权限。

- **模拟器和实测条件** `simulation_mode`　none、local、official_live、local_surrogate、archived、official。是否依赖官方平台、实验设备或本地仿真？核实开放时间、账号是否可用和操作边界，勿发送账号或口令。
- **仿真边界和脱敏** `simulation_contract`　object。官方实测请给出公开 HTTPS 路径、专用环境变量名、配额、带时区截止时间。离线代理请给出适用条件和外推边界。仅在支撑存档保留标识，不发送凭据值。
- **数据清洗** `cleaning_policy`　traceable、inspect_only、provided。保留原始文件，如何记录异常和清洗？
- **缺失值** `missing_policy`　diagnose、keep、drop、impute。数据核查后按何种原则处理缺失？
- **外部数据** `additional_data`　provided_only、ask、public。是否允许补充数据？仍需遵守比赛和来源限制。
- **赛题与附件数据位置 / Problem & Data Location** `data_source`　string。请提供赛题文档与附件数据的本地文件/目录路径，或显式说明：'pasted'（在对话中直接粘贴题面/数据）、'none'（无外部数据文件）、'workspace_data'（文件已在工作区 data/ 中）。
- **附件数据复制策略 / Data Copy Policy** `data_copy_policy`　copy_to_data、reference_only。当 data_source 为本地路径时，如何处理原始附件？
- **统计数据不足时的处理 / Missing Statistical Data** `stats_data_fallback`　provided_only、public_only、simulation_only、public_then_simulation。统计建模任务缺少可用数据时，允许查找公开数据或以模拟数据演示方法吗？

## 3. 建模与验证

方法与算法、候选模型、风险和验证计划。

- **建模复杂度** `model_depth`　compact、balanced、advanced。希望如何权衡推导难度与验证成本？
- **分问验证** `subproblem_plans`　object。按题选预测、分类、优化、动力学、机理、评价、政策、情景、理论、描述或变化检测。不同子问题需要不同验证方法、对照、灵敏度或求解器吗？可指定论证、真实模拟、时序留出、优化可行性、连续系统、网格加密、静态圆覆盖证书、同信息预测对照、参数反演、移动控制体、在线任务回放、跨期储能调度、多因素交叉试验、精确证明证书、热网络独立复算、强基线回测、方程结构搜索与独立留出。贡献检验可选 comparison（可比对照）或 ablation（机制消融）。基准豁免需给出理由，未填项沿用全局。
  - `validation` 可选 proof、model_discovery、simulation、temporal_holdout、optimization、continuous_system、evaluation、cv_and_diagnostics、mechanistic_conservation、comprehensive、mesh_refinement、rectangle_coverage、paired_forecast、inverse_fit、moving_balance、mission_replay、storage_dispatch、factorial_replay、proof_certificate、baseline_arena、physical_replay、heldout、derivation、sample_summary、zero_change、common_support、alert_coverage、indicator_stability、allocation_rounding、decision_stress、structural_sensitivity、cohort_controls、policy_replay、nash_response、follower_ties、coalition_split、weight_switch、goal_program、conditional_forecast、state_transition、prototype_grade、stationary_rank、frontier_efficiency、grade_aggregation、field_accuracy、incidence_balance、block_prediction、ordination、latent_regression、distance_map、table_geometry、reference_test、two_blocks、margin_bracket、interpolant_audit、planar_support、response_range、convex_flow、activity_schedule、crash_cost、path_switch、event_tail、lp_certificate、network_paths、network_flow、spanning_forest、linear_feasibility、shift_roster、route_audit、pareto_reference、pareto_set、discrete_response、saturation_state、linear_response、grid_accuracy、heat_equation、scenario_constraints、controlled_contrast、passage、variance_assumption、response_intervals、crossed_design、fitted_gaussian、resampling_law、case_sensitivity、probability_audit、classification_trials、forecast_trials、at_origin、join_balance、rate_support、integral_support、parameter_equivalence、decision_boundary
  - `paradigm` 可选 prediction、classification、optimization、dynamics、mechanism、evaluation、policy、scenario、theory、description、change
  - `baseline` 可选 strict_arena、multi_candidate_arena、exempt、not_applicable
  - `solver` 可选 auto、python、scipy_highs、ortools、gurobi、matlab、r
  - `sensitivity` 可选 oat_and_l4、global_sobol_mc
  - `contribution` 可选 comparison、ablation
- **指定方法** `method_ids`　string_list。可按领域查看全部方法卡，留空由数据与假设决定。
- **指定算法** `algorithm_ids`　string_list。从算法和专项实验两份目录选实现。留空按任务推荐。
- **开题先例** `prior_strategy`　scout、matrix、provided_only。建模前先比较数学结构和领域机理吗？文献来源另行确认，离线可用本地记录。未查到原文须说明空缺。
- **建模方法路线偏好 / Modeling Method Preference** `model_preference`　auto_hmml、interpretable_first、optimization_first、ml_hybrid、statistical_causal、classic、mechanistic、innovation、ensemble、efficient。先确认问题结构、可观测信息和资源限制。希望优先比较哪类方法？
- **基线与改进对比策略 / Baseline & Arena Strategy** `baseline_strategy`　adaptive、strict_arena、multi_candidate_arena。本问要判断哪个方案更好，还是识别机制、证明命题或描述现象？
- **风险探测与数学合理性校验 / Risk Probe & Math Sanity** `risk_and_sanity`　strict_both、strict_with_critic。请选择编码前的风险探测与数学校验策略。
- **模型验证方案 / Validation Plan** `validation_plan`　adaptive、cv_and_diagnostics、comprehensive、mechanistic_conservation。请选择求解与验证阶段重点执行的检验组合。
- **灵敏度与稳健性分析 / Sensitivity & Robustness** `sensitivity_mode`　oat_and_l4、global_sobol_mc。请选择灵敏度分析深度（L4 假定参数均须覆盖扰动扫描）。
- **关键建模决策确认点 / Human Gate Decision Checkpoints** `decision_checkpoints`　key_decisions、every_stage、milestone_summary。请选择 Human Gate（DECISION_LOG.md）的确认节奏。

## 4. 资源与协作

截止时间、预算、并发和子代理。

- **求解工具** `solver_stack`　auto、python、scipy_highs、ortools、gurobi、matlab、r。是否限制软件或求解器？选择商业求解器不会自动安装或授权。
- **交付时间** `deadline`　string。填写包含时区的 ISO 时间，如 2027-09-01T20:00+08:00，留空则未设定。
- **总耗时预算** `budget_minutes`　integer。允许多少分钟？0 表示未另设上限。
- **并发上限** `max_parallel`　integer。最多允许同时执行多少项任务？关闭子代理时实际为 1。
- **计算预算** `compute_budget`　economy、balanced、full。在授权范围内如何安排计算费用与可选实验？
- **流水线执行节奏 / Execution Run Mode** `run_mode`　auto、checkpoint。请选择六阶段流水线的推进方式。
- **子代理并行模式 / Subagent Parallelism Mode** `subagent_mode`　off、auto、parallel。请选择宿主原生子代理的并发策略。
- **快速出稿模式 / Fast Mode** `fast_mode`　False、True。是否开启快速模式（精简次要消融轮次以加速出稿，仍保留核心赛制与质量门禁）？
- **大数据专项模式 / Big-Data Mode** `bigdata`　False、True。是否启用大数据专项处理（分块/流式读取、内存控制与显式抽样披露）？

## 5. 数据图

先看离线版式和色卡，再按图确认用途、图型和数量。

- **未指定图型数** `default_variants`　integer。未点名的图始终只出一种，比较方案在逐图计划中指定。
- **逐图计划** `figures`　object。每张图要回答什么问题，什么观测会推翻判断？请展示适用的合成样图，确认变量、单位、表达、单图或多面板、入稿宽度和候选总数。默认每图一版。
  - `data_profile.kind` 可选 time_series、distribution、optimization、spatial、field、pde、matrix、explanation、sensitivity、classification、regression、paired、network、multivariate、comparison、composition、association
  - `types` 可选 seasonality、joint、calibration、frontier、paired、trajectory、interval、distribution、matrix
- **可复用绘图数据** `plot_bridge`　python_only、tables、matlab_script、origin_bundle、both。除正式绘图外还需哪些可编辑数据或脚本？外部软件脚本须另行实跑和读图，初始只作参考。
- **数据图视觉风格 / Data Figure Style** `figure_style`　academic、clean_open、soft_grid、framed_journal、minimal_bare、bold_edge、crisp_dark、nature。请先展示同数据版式样图。哪些风格、留白、线条与标记适合正文？参考图片中哪些元素需要沿用或避开？
- **图表证据链角色 / Figure Evidence Roles** `figure_roles`　purpose_driven、evidence_first、triplet_required、triplet_plus_eda。请选择每问核心图表的证据链角色配置。
- **兼容配置 · 期望数据图类型列表 / Requested Chart Types** `figure_types`　string_list。请指定期望使用的具体数据图类型列表（如 ['折线图', '热力图', '帕累托前沿图']），或填 ['auto'] 结合实测数据自主设计或匹配配方。
- **兼容配置 · 指定目标图的对比图型总数 / Distinct Chart Types per Variant Target** `figure_variants`　integer。每张目标图需要几种图型供挑选？默认只出一种。选择 3 种，就只生成 3 种，其中 1 种入稿。
- **兼容配置 · 需生成多图型对比的目标图名 / Variant Target Figure Stems** `variant_targets`　string_list。哪些图需要比较几种画法？可直接说“第 1 问结果图”等，由 Agent 映射为无后缀图名并回显确认。只出一种时留空 []。
- **图表配色方案 / Figure Color Palette** `figure_palette`　auto_cns、soft、tableau、npg、nejm、science、colorblind、journal、elegant、nature、okabe_ito、tol_muted、tol_vibrant、nord、morandi、sunburst、ocean、coral、spring、retro、dutch_field、wine、pastel、earth_forest、teal_orange、candy、sage_rose、plum_gold、cobalt_coral、moss_clay、flamingo、desert、peacock、aurora、vivid_bold、mint_lav、cns_nature_2025_pmc11711098、cns_nature_2025_pmc12119340、cns_nature_2025_pmc12222024、cns_nature_2025_pmc12727508、cns_science_2026_pmc13322399、cns_science_2025_pmc12288761、cns_science_2025_pmc13698566、cns_cell_2025_pmc12340670、cns_cell_2025_pmc12790861、cns_cell_2024_pmc10965243、cns_bio_med、cns_phys_eng、cns_energy_env、cns_mat_chem、cns_ai_comp、cns_inter_soc、cns_nature_flagship、cns_science_flagship、cns_cell_flagship、random、custom。先展示全部编号色卡，每行三套。可按编号、名称、色值指定，也可选择自动或随机。
- **图内标注语言 / Figure Label Language** `figure_language`　follow_preset、zh、en。请选择坐标轴、图例与图内标注语言。
- **图表版式与面板组织 / Figure Layout & Panels** `figure_layout`　single_and_multipanel、multipanel_first、single_panel_only、twocolumn_aware。请选择单图与多面板组合图（GridSpec a/b/c）的版式偏好。
- **构图参考与模板库 / Composition Reference & Contact Sheets** `figure_reference`　offline_gallery、cns_contact_sheet、none。请选择绘图时的离线模板缩略图与 CNS 构图参考策略。
- **图表导出格式 / Figure Export Format** `figure_format`　preset_auto、pdf_and_png、png_only、svg_and_pdf。请选择图表导出文件格式。
- **标准学术版式** `figure_style_family`　auto、clean_open、soft_grid、framed_journal、minimal_bare、bold_edge、crisp_dark。可直接在 figure_style 选具体版式。仅需细化 academic 时填写，Nature 不使用此项。
- **高级版式** `figure_style_custom`　object。需要微调边框、网格、线宽、字号、图例或背景吗？空对象沿用已选择的版式。Nature 只开放网格和线宽。
- **自定义色值** `figure_colors`　string_list。按顺序提供至少两个不同的 #RRGGBB 颜色。
- **出版方与栏宽** `journal_profile`　preset_auto、nature_single、nature_one_and_half_min、nature_one_and_half_max、nature_full、science_single、science_double、science_full、cell_single、cell_one_and_half、cell_full、plos_minimum、plos_text_column、plos_full、elsevier_minimum、elsevier_single、elsevier_one_and_half、elsevier_full、ieee_single、ieee_full、bmc_half、bmc_full、acs_single、acs_full。采用赛制默认宽度，还是指定出版方和具体栏宽？
- **纸面版式约束** `visual_profile`　object。是否把标题移到题注？四格图提醒、避免或允许？可指定成稿栏宽上限与标签最小间距。
- **数据表达目的** `figure_purposes`　比大小、看分布、看关系、看分群、看趋势、看构成、看地理、看模型效果、看效应和检验、其他。希望说明哪些关系或结论？可多选，空列表表示自动匹配。
- **图型组** `figure_groups`　string_list。需要优先采用哪些图型组？可按表达目的浏览，空列表表示自动匹配。
- **具体绘图配方** `figure_recipes`　string_list。需要指定哪些配方？可浏览样图后按编号选。选配方不增加出图数量。空列表表示自动匹配。
- **构图参考来源** `reference_domain`　auto、ai、cns。优先从哪个图库查找构图参考？
- **指定构图参考** `reference_ids`　string_list。可从 AI 顶会图例和 CNS 图注索引逐条指定参考。空列表为自动匹配，浏览索引不会下载图片。

## 6. 图示与插画

流程图、机制图、模板、3D 和 PPTX。

- **流程/架构图引擎 / Diagram Engine** `diagram_engine`　html、drawio、tikz、ai-schematic。请选择技术路线图、算法流程图与系统架构图的默认绘制引擎。
- **流程图与架构图风格 / Diagram Style** `diagram_style`　warm_brown、indigo、mono。技术路线图、流程图和架构图采用哪种风格？这项选择独立于数据图色板。
- **逐问流程图 / Per-Problem Flowcharts** `flow_per_problem`　False、True。除了整体技术路线图，还需要为求解范围内的每一问分别绘制流程图吗？
- **同步导出原生可编辑 PPTX / Export Editable PPTX** `editable_pptx`　False、True。是否将 HTML 架构图/流程图/3D 叠加图额外导出为原生可编辑 PowerPoint（.pptx）？
- **3D 分层可编辑机制图 / Layered 3D Mechanism Diagrams** `figure_3d_mode`　off、layered_overlay。是否启用分层可编辑 3D 科研机制图工作流（网格标尺锚点 + 矢量叠加层）？
- **图示模板配色** `diagram_palette`　auto、ink、blue、mist、print。图示模板要使用哪套配色？可独立于数据图设置。
- **流程图与架构图模板** `diagram_templates`　string_list。要指定哪些模板？可看样图后多选，空列表表示自动。
- **科研插画画法** `illustration_style`　auto、rich、clean、journal、inkline、flatshape、technical。如需插画，偏好哪种画法？选择画法不会授予外部生图权限。

## 7. 论文写作

语言随赛制，确认模板、结构、论述风格和引用。

- **论文风格** `writing_style`　preset、personal_cumcm、personal_mcm、derivation、data、engineering、international、reference。选一种组织方法。个人模式读取本次明确指定的本地论文，只保留结构统计。题型、模型和结论由新题决定。
- **本地参考论文** `writing_reference`　path_or_object。个人模式请指定相应的 PDF。现场定制也接受 DOCX、Markdown、TXT 或 TeX。核对结构和需看原页的位置。
- **英文决策页** `decision_page`　object。题面是否要求 Memo、Letter、工程推荐、政策简报或风险沟通页？说明读者及需要的单页格式。另制的简报仍需核对是否须并入论文和计页。
- **论文章节** `paper_sections`　string_list。是否指定自定义章节顺序？空列表随赛制规划，保留所有必需章节。
- **引用样式** `citation_style`　preset、numeric、author_year。在模板允许的范围内选择引用样式。
- **论文模板来源 / Paper Template Source** `template_mode`　preset、custom_latex、custom_docx。请选择论文排版模板来源。
- **自定义模板路径 / Template File** `template_path`　string。自定义模板须为本地 .tex 或 .docx / .dotx。旧版 .doc 格式说明放入 rules_documents，内置模板无需填写路径。
- **统计建模英文摘要 / English Abstract** `stats_en_abstract`　False、True。统计建模论文是否同时提供英文摘要和关键词？

## 8. 服务、验收与交付

外部服务逐项授权，确认审稿、编译、追溯和交付物。

- **代码复现方式** `code_delivery`　click_to_run、workspace。需要可独立运行的 Python 代码包吗？先审核脚本，再在本机明确允许无参复算。选择其他语言时保留原语言的复现命令。
- **提交场景** `submission_channel`　electronic、paper、both、research。电子稿、纸质稿或赛后研究？按本届要求分开处理承诺书、编号页、匿名稿与支撑材料。
- **指定提交文件** `submission_files`　string_list。按题面复核附件中的必交文件名，列出 submission 目录内的精确文件名。未规定则留空。
- **AI 使用记录** `ai_disclosure`　record、template、verify。按本届规定核实可用范围及披露位置。记录实际工具、版本、用途、人工复核和必要材料，不填写身份或凭据。
- **目标交付物清单 / Target Deliverables** `deliverables`　paper、code、figures、tables、slides_pptx、submission_data、support_zip。请选择除官方赛制强制交付物外需重点产出的交付内容（多选）。
- **赛制合规校验级别 / Official Submission Compliance** `submission_check`　official_strict、official_plus_support_zip。请选择提交合规核查范围（官方页数/字符/匿名/AI 声明红线始终强制生效）。
- **真实文献检索模式 / Real Literature & BibTeX Mode** `literature_mode`　free_public、aminer_if_configured、offline_provided。请选择参考文献检索来源（严禁编造文献或假 DOI）。
- **外部 AI 生图开关 / External AI Schematic Opt-In** `ai_diagram_opt_in`　offline_vector、external_if_configured。是否允许在概念示意图/3D 无字底图环节调用外部 [image] 模型？
- **图表视觉质检方式 / Figure Vision QC Mode** `vision_qc_mode`　host_and_deterministic、external_if_configured、deterministic_only。请选择出图后的视觉质量检查方式。
- **论文终审方式 / Paper Review Mode** `reviewer_mode`　host_self_review、independent_host、external_if_configured。请选择成稿后的批判性审稿方式。
- **质量门禁与评审级别 / Quality Gate & Judge Mode** `qa_gate_mode`　strict_stage_gates、strict_plus_eval_judge。请选择阶段质量门禁与综合评分运行策略。
- **全链路修改牵连审计 / Change-Impact Audit** `impact_audit`　snapshot_and_check、continuous_strict。请选择修改参数/模型/代码/图表后的全链路牵连同步策略。
- **论文数字溯源与参数分级 / Claim Trace & L1–L4 Audit** `claim_trace`　strict_l1_l4、strict_plus_deliverables_audit。请选择实验台账与论文断言双向溯源核验级别。
- **编译与成稿交付方式 / Compile & Export Mode** `compile_mode`　preset_auto、compile_and_compliance。请选择论文编译/导出与终检方式。

## 技能入口

- [math-modeling-orchestrator](skills/pack-modeling-core/math-modeling-orchestrator/SKILL.md)
