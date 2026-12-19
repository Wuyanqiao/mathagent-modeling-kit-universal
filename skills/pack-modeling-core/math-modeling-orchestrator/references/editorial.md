# 摘要与决策页的证据工作流

\`evidence editorial\` 是正文完成后的抽取与版面校样路线。它不会改写模型、寻找缺失结果或把观察升级为因果结论。

## 1. 先登记正文中的计算量

每个要用于摘要或简报的数字先用 \`evidence bind\` 对准工作区 JSON 输出、脚本和实际输入。再用 \`evidence claim\` 把它绑定到正文同一段的原句，并让 claim 依赖对应的独立 \`verify\` 记录。 \`evidence editorial\` 的 \`sources\` 会列出可用 claim。过期、改稿后失效、单位不一致和只出现在摘要里的数字不会进入候选。

## 2. 五要素摘要

\`synopsis\` 要提供 \`question\`、\`method\`、\`finding\`、\`check\`、\`boundary\`。每一段中的数值用 \`{{claim_id}}\`，文字必须和正文同段的可见表述一致。生成的是候选摘要和三元题名，作者仍需确认限定词、赛制语言和匿名要求。

## 3. 一页式 Memo / Letter

启动时在 \`decision_page\` 确认 \`genre\`、\`audience\`、\`stock\` 和 \`formats\`。\`proof\` 只接受一或两条建议。每条建议必须写 \`instruction\`、\`condition\`、含 \`{{claim_id}}\` 的 \`reason\` 和 \`fallback\`。比较图只能使用同一复算的同口径非负指标，工程平面图要求真实长度、同一单位和分区加总关系。

proof 生成 \`proof.png\`、\`gray.png\` 和选择的 PDF、DOCX、PPTX。人工查看彩印、灰印和可编辑文件后，用 \`accept\` 填入实际读回的行动、退路、数值标签和版面记录。 \`audit\` 会在编译和交付门禁中重查来源和文件哈希，正文或证据改变后必须重新出样。

决策页只概括已经存在的证据，不能代替论文、数学证明、独立评阅、官方规则核对或真人读图。
