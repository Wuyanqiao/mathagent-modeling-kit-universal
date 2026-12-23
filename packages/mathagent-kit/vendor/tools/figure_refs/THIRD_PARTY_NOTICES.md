# 第三方素材声明（tools/figure_refs）

本目录随安装包分发下面 7 张第三方图片，装好后在 `resources/app/tools/figure_refs/`。它们都来自按
知识共享署名 4.0 国际许可（CC BY 4.0，https://creativecommons.org/licenses/by/4.0/ ，许可全文
https://creativecommons.org/licenses/by/4.0/legalcode ）发表的期刊论文。我们改过其中几张（裁剪、抹掉面板字母和二维码、
转灰度、转 PNG），每张改了什么写在下面；这份声明就是许可第 3(a)(1) 条要求的署名、版权行、许可链接和修改说明。

用途：AI 生图（第 4 版画法）里，软件在规格生图时把对应构图的那一张当“构图骨架参考图”随请求发给生图服务：对话、画廊
由后端发；美赛全自动的画图步骤由生图工具发，跑这一步时这些图连同本声明和 `refs.json` 一起拷进项目的 `_utils/figure_refs/`。
提示词写明只借构图骨架，图里的文字、数据、具体图形和颜色一概不照搬。用户论文里画出来的图不是这些图的改编作品，
不用署名。

几点说明：

- 这些图按 CC BY 4.0 原样许可提供给你，本软件的版权声明不限制你按 CC BY 4.0 使用它们；我们没有对它们加任何技术措施或额外限制。
- 原作者不提供任何担保（见许可第 5 节）。
- 本软件与原作者、期刊、出版方都没有关联，使用这些图不代表他们认可本软件或用它画出的图。
- 原作者要求时，我们会按许可第 3(a)(3) 条删掉署名。
- 每个文件按 `refs.json` 里的 sha256 钉住，软件发图前都核对，对不上就不发、改用只用文字的提示词。

## 1. `ref_en1_hero_orbit__S18b.png`（构图：主角居中环绕 hero_orbit）

- 文章：Belsky DW, Caspi A, Arseneault L, et al. Quantification of the pace of biological aging in humans through a blood
  test, the DunedinPoAm DNA methylation algorithm. eLife, 2020. Figure 1（只取下半）。
- DOI：https://doi.org/10.7554/eLife.54870
- 版权：© 2020, Belsky et al
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）
- 改动：只裁下半（中心齿轮和五个卫星），去掉上半的时间轴、折线图和分隔横线；去掉透明通道；转成 PNG。

## 2. `ref_en2_ring_cycle__S05a_flat.png`（构图：粗环闭环 ring_cycle）

- 文章：M Bran A, Cox S, Schilter O, et al. Augmenting large language models with chemistry tools. Nature Machine
  Intelligence, 2024. Fig. 1a（只取中间的环）。
- DOI：https://doi.org/10.1038/s42256-024-00832-8
- 版权：© The Author(s) 2024
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）
- 改动：只裁 a 栏中间的环（含进环、出环的短箭头和下方说明框），约 5:4；转成灰度，环带的紫到粉渐变和其他饱和色块压成一档平灰；
  去掉透明通道；转成 PNG。
- 原图 a 栏右侧另有一张第三方照片（图注署名 IBM Research，许可 CC BY-ND 2.0，不随文章的 CC BY）。这张照片在裁剪框外，
  已裁掉，没有分发；原图 S05 不进软件。

## 3. `ref_en3_mosaic_panels__S01.png`（构图：不等大拼版 mosaic_panels）

- 文章：Jin S, Guerrero-Juarez CF, Zhang L, et al. Inference and analysis of cell-cell communication using CellChat.
  Nature Communications, 2021. Fig. 1（整张）。
- DOI：https://doi.org/10.1038/s41467-021-21246-9
- 版权：© The Author(s) 2021
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）
- 改动：抹去面板字母 a–e 和二维码（涂白）；按长边 1536 像素缩小；转成 PNG。

## 4. `ref_zh3_cutaway_zoom__S01a.png`（构图：剖面放大 cutaway_zoom）

- 文章：同第 3 条（Jin S et al., Nature Communications, 2021），Fig. 1 只取 a 栏。
- DOI：https://doi.org/10.1038/s41467-021-21246-9
- 版权：© The Author(s) 2021
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）
- 改动：只裁 a 栏；抹去二维码（涂白）；转成 PNG。

## 5. `ref_en4_time_spine__S12a.png`（构图：时间脊柱 time_spine）

- 文章：Kotani D, Oki E, Nakamura Y, et al. Molecular residual disease and efficacy of adjuvant chemotherapy in patients
  with colorectal cancer. Nature Medicine, 2023. Fig. 1a（只取 a 栏）。
- DOI：https://doi.org/10.1038/s41591-022-02115-4
- 版权：© The Author(s) 2023
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）
- 改动：只裁 a 栏（时间轴研究设计），去掉 b 栏 CONSORT 流程和字母 a；按长边 1536 像素缩小；转成 PNG。

## 6. `ref_zh2_map_canvas__S28.png`（构图：底图叠模型 map_canvas）

- 文章：Gatto M, Bertuzzo E, Mari L, et al. Spread and dynamics of the COVID-19 epidemic in Italy: Effects of emergency
  containment measures. Proceedings of the National Academy of Sciences (PNAS), 2020. Fig. 5（整张）。
- DOI：https://doi.org/10.1073/pnas.2004978117
- 版权：Copyright © 2020 the Author(s). Published by PNAS.
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）
- 改动：抹去面板字母 A、B、C（涂白）；转成 PNG。

## 7. `ref_zh4_ribbon_flow__S02.png`（构图：色带主干 ribbon_flow）

- 文章：Zhou Y, Zhou B, Pache L, et al. Metascape provides a biologist-oriented resource for the analysis of
  systems-level datasets. Nature Communications, 2019. Fig. 1（整张）。
- DOI：https://doi.org/10.1038/s41467-019-09234-6
- 版权：© The Author(s) 2019
- 许可：CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）
- 改动：没改内容，只转成 PNG。

## 没有放进来的

- “场景带 + 方法带”（scene_strip）这种构图没有参考图，只用文字画。试验时用过的 Science 2020 那张（Ferretti L et al.,
  doi:10.1126/science.abb6936, Fig. 4）的许可说明自相矛盾（标 CC BY 4.0，说明句又带一句非商业用途），软件是商用的，
  所以不放。以后要放，先请用户拍板，最好再拿到出版方的书面确认。
- 顶会论文的图（作者保留版权、arXiv 非独占许可）一张都不放。
