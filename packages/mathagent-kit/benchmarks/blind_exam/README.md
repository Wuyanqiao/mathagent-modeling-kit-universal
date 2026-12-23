# L1-L6 题族隔离盲测考场

这个目录提供公开的考场协议和不含答案的题族索引。题面翻译、原题解、变式答案和私有评审表必须放在仓库外的受控目录。公开 `manifest.json` 只登记题族、层级、数据来源和负例属性。

## 隔离规则

- 原题、翻译、只改数字的变式和同一底表的新问法归入同一个 `family_id`。
- `development`、`calibration`、`holdout` 只按题族分割，不能把同一题族拆到不同集合。
- 开发者看过的题目自动降级为回归集，不计入独立盲测。
- 公开索引不含 `answer`、`solution`、`gold`、`expected` 或私有答案路径。
- 每轮只记录首次回答。后续重跑属于诊断或回归，不能覆盖首答。
- 负例必须允许拒答或收窄结论。足以推翻核心结论的反例直接阻断交付。

## 运行考场准备

在正式套件根目录运行：

```powershell
.\runtime\python\python.exe -c "from pathlib import Path; from mathagent_kit.blind_exam import prepare_exam; print(prepare_exam(Path('benchmarks/blind_exam/manifest.json'), Path('../engineering-archive/m4-exam-packet')))"
```

该命令只生成题族分割和公共考场协议，不生成答案。真实的 `holdout` 题面和答案键应由考场管理员单独注入。

## 跨题型实验

以下 runner 使用 SciKit-Learn、Statsmodels 和 NetworkX 的本地公开嵌入数据集，以及一个受控的冷却方程数值实验。它采用相同随机种子、数据切分、离线预算和网络设置，对强基线与候选模型分别运行。结果写到仓库外：

```powershell
.\runtime\python\python.exe benchmarks\blind_exam\run_m4_experiments.py `
  --output ..\engineering-archive\m4-cross-domain-<run-id> `
  --seed 20261219 --budget-seconds 900
```

`M4_RAW_EXPERIMENTS.json` 保存原始指标，`M4_COMPARISON.md` 只做同预算事实对照。候选模型在某一题变差时必须保留该结果，不能用事后调参抹掉。

## 真人读图和 L6 论文验收

用 `create_reader_packet` 将最终栏宽下的图表随机化为 `F01`、`F02` 等别名。读者只打开 `reader_packet/figures/`，填写关键读数、例外、不能支持的结论和找数耗时。读者答案单独保存，不放进公开仓库。

`paper_quality_acceptance` 只检查交付材料是否齐全。它不会伪造真人读图结果，也不会把工程完整度分数当作数学质量或获奖预测。

## 五类验收维度

1. 题意理解和必要信息覆盖
2. 程序相对强基线的净贡献
3. 数学可靠性与反例拦截
4. 真人读图的准确性和找数耗时
5. 干净环境的数值、图片和论文复现

软件回归与数学盲测分开统计。历史三道 CUMCM 真题的文件、运行结果和评分不在本考场中修改。
