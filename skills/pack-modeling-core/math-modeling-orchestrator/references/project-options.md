# 按课题调用的项目选项

只读当前步骤。普通用户用自然语言确认，助手负责生成结构。先确认是否在正式赛期及允许使用的资源。后文的 mma 指套件入口。工作流与证据操作都支持 `--workspace 工作区 --payload 本地JSON文件`，亦可用 manage_execution、manage_evidence 的 action 与 payload。先用 `mma evidence help` 取当前示例。

## 选择研究问题

- 有多题备选时用 recommend_modeling_methods 的 topic_triage 模式或 `mma model triage --payload 选题.json`。先比较所需资源、目标与实际能拿到的证据，再讨论权重。信息缺口给范围，排名区间相交就说什么新信息能改变判断，禁止预测获奖概率。
- 选 prior_strategy 时先确认许可。scout 以数学结构和领域应用两条检索式找先例。网络不可用时报告缓存和缺口。provided_only 限定用户提供的原件。见 [研究设计](research.md)。引文元数据不能证明正文采用过某个方程。读原文后按页码或节号核对条件。对最接近的工作逐项列原方法、适用条件、本题中会失效的原因、只改哪一项、预计什么现象会随之改变。方程、参数、强参照分别核对。没有证据时保留缺口，放弃优先权断言。
- 仅经允许才在项目目录执行 `mma kb mount 本地目录`。先看 status 和 options。只在用户选定原件和页码后用 prefer 与 --confirmed，未经确认保留草稿。用 revoke 撤销单项，disable 暂停，unmount 清理挂载。对话只展示泛化方法与允许的出处信息，不把私有原文、题解或作者身份写进模板和提交包。

## 逐问共创与协作

用户选择 execution_rhythm=subproblem_co_research 后，按 status 实际返回的步骤处理依赖。每次执行 claim 取本问输出位置与要求，工作区中的旧文件不能代替本次完成。独立问题可以并行，有依赖的只读已批准版本。

1. micro_eda 用 probe 检查开发数据和上游结果。解释每行含义、单位、样本范围、异常对假设的影响。禁止借此查看最终留出。
2. proposal_card 用自然语言展示推导、沿用与改动、强参照、反证方法、求解路线和每张图要回答的问题。停下等用户决定，再对对应版本 approve。生成提议不等于获批。
3. solve_and_plot 只写所领文件。实际运行，保留不利结果。将参数、单位、依赖与提供给下问的结果写入指定交接文件，避免下问从论文抄数字。
4. result_critique 由另一视角从题面、预测时点、原始值和图检验。必要时 revise 回退，最多两次。改动传播后只重做受影响的工作。
5. 需要论文时再 write_question。末尾合并共同假设、变量和局限。先检验各问使用的参数是否仍对应同一份结果。

委派前调用 context，只给任务必需输入。共享文件由总控合并，不重叠写目录。中断登记 handoff，接替前检查版本，使用 takeover。先读 status 返回的待办和原因，不凭旧进度继续。

## 仿真和输出

- official_live 与 local_surrogate 的来源、次数、时间和动作边界分别登记。用 simulator 的 status 核对剩余条件，按真实请求、响应和最终提交登记。仅做离线近似时，在表名、图注、正文中明确近似条件，不能据此宣称获得平台分数。平台凭据与身份号不进入日志或论文。使用外部系统另需有效授权。
- 编译较长时选 compile_paper 的 async_mode 或 `mma compile --async-mode`。保存 job_id，用 build_status 轮询，核对完整日志和 PDF。文献引擎按文档实际声明，编译结束查未解引用、参考条目和附录边界。旧项目可先看质量检查的辅助脚本差异，确认后再用 sync_utils。自改脚本保留。
- 选 code_delivery=click_to_run 时，用 evidence export 的 scripts、inputs、parameters、expected 明确重现范围。先读脚本和依赖。经授权对可信工作区执行 `mma evidence export --trust-workspace --payload 导出.json`，核对独立目录下无参数运行结果。工作脚本按 `python code/solve.py` 调用，不能把 code 当作包。交付后在新目录检查压缩包。
- 选 plot_bridge 时用同名证据操作登记来源表、列、单位和图名。MATLAB/Origin 桥接文件带 unverified_external_engine 标记，仅作辅助，未经单独运行、数值核对和图像审阅不得替代已验证结果。没有对应软件时明确说明。
- [盲审与 AI 说明](review.md) 独立执行。交付前查隐藏链接、文档属性、修订、字体及编译版式。最后核对电子与纸质提交渠道、附加材料、当年披露和匿名要求。
