# 盲审和实际使用说明

先读开工确认单的届次、题号、AI 允许范围与独立性要求。只在用户同意的范围运行。命令为 `mma evidence <action> --workspace <项目> --payload <JSON文件>`，在 MCP 下用 `manage_evidence` 传同一 action 和 payload。

## 送审时隔离作者

先在本机匿名检查和逐页读 PDF，清除私人信息。题面、原始表头、程序标识符也要检查。Word 须先按最终版面导出 `paper/main.pdf`。用 `blind_review` 的 `isolate` 固定评委、题号和原稿。下列值只表示结构，所有人工确认标记都须在实际检查后才可改为 true。

```json
{"op":"isolate","id":"first","author_session":"writer","reviewers":["r1"],"questions":["q1"],"scope_checked":false,"problem":"input/question.pdf","tables":["data/observations.csv"],"code":["code/estimate.py"]}
```

- 未批准外发时只向独立读者提供返回的 packet 目录，包含原题、原始表格统计摘要、程序清单、PDF 渲染页与阅读要求。由宿主用不继承父会话的全新会话读图。禁止子代理时可交由获许可的独立人工读者。自审单列，不能代填。对话隔离不能证明读者身份或模型异构。
- 已批准外部看图审稿时，准备包时用 `models` 显式登记评委编号到服务所配型号的映射。确认收件方、可读全部页面、费用和授权，再用 `review_start(workspace, blind={id,reviewer,digest,consent})` 或 `blind_review` 的 `dispatch` 发出同一包。不得传作者分析、历史线程或旧评语。按 `review_status(job_id)` 轮询，完成用 `collect` 传 id 与 reviewer 登记。无效回复、超时或限流不自动换模型。
- 本地评审用 `receipt` 原样登记 id、reviewer、session、model、digest、fresh、status=reviewed。正文含逐题 questions、conservative，逐项摘要 abstract_audit 列出 page、claim、evidence_pages、verdict、conservative、reason。verdict 可为 supported、overstated、contradicted、not_shown。另填 all_abstract_claims、recalculation、counterexample、alternatives、validity、limitations、eligibility、report、deductions。扣分每项写 cause、points、dimension、evidence。按 instructions.json 量表，资格与学术意见分开。无原始行就不能宣称复现实验。
- 缺席记录 status=unavailable 与原因。收全用 `freeze`，随后读取 `status`。先保留首轮，再用 `debrief` 记录修订。凡有材料变化，重新检查并说明 revision_reason。禁止按分数挑选评委。用证据解决不支持的摘要主张，独立审稿任务还需提交 INDEPENDENT_REVIEW.md。

## 只陈述实际发生的使用

`ai_usage` 的默认 `status` 区分工具操作、模型辅助和参赛队员核对。CLI 与 MCP 在确认工作区记下成功操作的类别，不记录参数、原始对话或账号。不能观察到宿主内每次生成、自动补全、翻译、直接调用外部工具等行为。请主动核实和补记。记录缺失不能证明未使用。

| op | 如何使用 |
|---|---|
| record | 每一项实际使用给出匿名 id、tool、model、stage、where、use、interaction、adoption、verification。可用 stage 有 literature、data、model、code、statistics、figure、writing、review、translation、other。仅填脱敏简述，检查后标 reviewed_for_privacy。编程须以 files 指定受辅助的相对脚本路径。按需提供 provider、release（YYYY-MM-DD）。旧记录保留，新 id 加 supersedes 指明更新对象。 |
| confirm | 队员确实逐项审查后才可记录 event 指纹、human_reviewed 和 method，说明真实检查方法。 |
| draft | 仅在 .mh/disclosure 下生成本次的独立材料，不修改论文。按当前题面复核草稿、插入位置、格式和文献。核查是否有漏项。 |
| approve | 参赛队阅读成稿并明确同意后才可转记原 status 的 paper、basis，以及 human_reviewed、all_tools_reported、requirements_reviewed 和 manual_review。必要时补 interaction_policy_checked。不能代签或推断。若使用记录或成稿变化，重新检查。 |

2026 年已核对的范围如下。其他年份查当届文件。

- [国赛试行规定](https://www.mcm.edu.cn/html_cn/node/fef94648f2836ab6cc81586f4c38512b.html)要求参赛队主导和逐项人工核实。参考文献前放声明，有使用时另将详情 PDF 放在支撑包。
- [COMAP 政策](https://contest.comap.com/undergraduate/contests/mcm/flyer/Contest_AI_Policy.pdf)和[当届题面示例](https://contest.comap.com/undergraduate/contests/mcm/contests/2026/problems/2026_MCM_Problem_C.pdf)分别规定内容和提交形式。正文与参考文献标明工具，用英文填简述。若使用，同一 PDF 文末另页放 Report on Use of AI Tools。核对问答、翻译和辅助补全的区别。由队员检查允许公开的原文，再以 dialogue 引用 disclosure 目录内由 query、output 组成的 JSON 对象数组。程序不会从聊天记录自动采集。涉及敏感信息时请队员处理，不用概述冒充完整原文。
- [华为杯开赛公告](https://cpipc.acge.org.cn/cw/contestNews/detail/4/2c90801ca06f016101a0a47e06b77d9b?page=1)的[附件 4](https://cpipc.acge.org.cn/sysFile/downFile.do?fileId=4fc024f7a1504abb87fc056440c64a28)分用途规定了分析结果附近与程序开头的标注。程序改动后重新运行并重新登记。不能把生成结果当作推导或正式文献的替代。按题目核对补充材料。
