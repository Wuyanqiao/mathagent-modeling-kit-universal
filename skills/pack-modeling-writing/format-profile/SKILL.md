---
name: format-profile
description: "根据用户的文字格式要求或上传的格式说明文档，生成 docx-export 用的样式 profile JSON。Claude 自主理解中文字号术语、字体、行距、缩进等参数。"
argument-hint: [format-description-or-doc]
---

# 格式 profile 生成

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.

读取用户的文字格式要求，生成 `_text_profile.json` 供 docx-export 使用。

## 输入来源（按优先级）

1. **`FORMAT_REQUIREMENTS.md`**（工作区根目录）— 用户在前端输入的纯文字格式要求
2. **`CUSTOM_REQUIREMENTS.md`** — 用户上传的要求文档（学校撰写规范、老师要求）或写的自定义要求。学校规范多半把"写什么"和"怎么排"写在同一份里，**整份读完**，把排版要求挑出来
3. **`user_data/*_extracted.md`**（旧版是 `*_extracted.txt`）— 用户当素材上传的文档的提取文本，里面若有格式规范也要用
4. **`_derived_profile.json`** — 已从用户上传的模板派生的 profile（如有）
5. **`_base_profile.json`** — 这次导出用的基础样式（后台按论文类型选好的：学位论文、期刊、课程论文……）

**以哪份为基础**：有 `_derived_profile.json` 用它，没有用 `_base_profile.json`，都没有才用下面 Schema 里的默认值。
在基础上**只改要求里写到的项**，没写到的保持基础里的值（尤其是学位论文基础样式里的 `thesis_layout`、章标题居中等，不要改回 Schema 默认）。

## 硬约束

1. **本步骤只输出一个 JSON 文件**：`_text_profile.json`（写到工作区根目录）
2. **必须严格遵守 docx_export 的 profile schema**（下面给出）
3. **不要写正文，不要修改其他文件**
4. **未明确提及的字段** → **保留默认值**（不要瞎猜）
5. JSON 必须可被 `python -m json.tool` 解析

## docx_export profile Schema（必须遵守）

```json
{
  "profile_name": "用户文字要求派生样式",
  "_derived_from": "text-description",
  "_matched_items": ["列出你识别到的格式要点，便于用户审查"],
  "page": {
    "size": "A4",
    "margin_top_cm": 2.5,
    "margin_bottom_cm": 2.5,
    "margin_left_cm": 2.5,
    "margin_right_cm": 2.5
  },
  "fonts": {
    "chinese_heading": "SimHei",
    "chinese_body": "SimSun",
    "latin": "Times New Roman",
    "monospace": "Consolas"
  },
  "headings": {
    "level1_pt": 16,
    "level2_pt": 14,
    "level3_pt": 12,
    "level4_pt": 11,
    "bold": true,
    "level1_alignment": "center",
    "level2_alignment": "left",
    "level3_alignment": "left",
    "level1_page_break_before": false,
    "level2_page_break_before": false,
    "level3_page_break_before": false
  },
  "body": {
    "font_size_pt": 12,
    "line_spacing": 1.5,
    "first_line_indent_chars": 2,
    "space_before_pt": 0,
    "space_after_pt": 0
  },
  "title": {
    "font_size_pt": 18,
    "bold": true,
    "alignment": "center",
    "font_family": "SimHei"
  },
  "table": {
    "top_border_pt": 1.5,
    "header_border_pt": 0.75,
    "bottom_border_pt": 1.5,
    "font_size_pt": 10.5,
    "header_bold": true,
    "cell_alignment": "center"
  },
  "references": {
    "hanging_indent_cm": 0.74,
    "font_size_pt": 10.5,
    "numbering_style": "bracket"
  },
  "image": {
    "max_width_cm": 14,
    "alignment": "center"
  },
  "code_block": {
    "font_size_pt": 9,
    "line_spacing": 1.0,
    "background_color": "F5F5F5"
  },
  "header": {
    "text": "",
    "font": "SimSun",
    "font_size_pt": 10.5,
    "alignment": "center",
    "bottom_rule": false
  }
}
```

学位论文的基础样式（`_base_profile.json` 里有 `thesis_layout` 段）还多一段，按要求改，没提到的保持基础值：

```json
"thesis_layout": {
  "toc": true,
  "toc_title": "目录",
  "abstract_page_break": true,
  "chapter_page_break": true,
  "front_matter_numbering": "upperRoman",
  "body_numbering": "decimal"
}
```

- `front_matter_numbering`：摘要、目录这些前置部分的页码，`upperRoman`（Ⅰ、Ⅱ）/ `lowerRoman`（i、ii）/ `decimal` / `none`（不编页码）
- `body_numbering`：正文页码（从 1 起），一般 `decimal`
- `chapter_page_break`：每章另起一页；`toc`：摘要后插目录
- 基础样式没有 `thesis_layout` 段（期刊、课程论文等）就**不要加**这一段

### ⛔ 标题层级和字段的对应（最容易填错）

写作稿是 Markdown，导出引擎按 `#` 的个数取字段：

| 稿子里 | 规范里一般叫 | 填到 |
|---|---|---|
| `# 论文题目` | 论文题目 / 题名 | `title` |
| `## 第1章 绪论` | 一级标题（章） | `headings.level2_pt`、`headings.level2_alignment` |
| `### 1.1 研究背景` | 二级标题（节） | `headings.level3_pt`、`headings.level3_alignment` |
| `#### 1.1.1 ……` | 三级标题 | `headings.level4_pt` |

`headings.level1_*` 只给正文里再出现的 `#` 用，学位论文和期刊稿都没有，**不要把"一级标题"填到 level1**。
"摘要""Abstract"这两个标题的字号填 `abstract.label_size_pt`。

## 中文字号 → pt 参考表（你需要熟练掌握）

| 中文字号 | pt | 中文字号 | pt |
|---------|----|---------|----|
| 初号 | 42 | 三号 | 16 |
| 小初 | 36 | 小三 | 15 |
| 一号 | 26 | 四号 | 14 |
| 小一 | 24 | 小四 | 12 |
| 二号 | 22 | 五号 | 10.5 |
| 小二 | 18 | 小五 | 9 |

## 字体术语 → 系统字体名

| 术语 | 系统名 |
|------|--------|
| 宋体 | SimSun |
| 黑体 | SimHei |
| 仿宋 / 仿宋_GB2312 | FangSong / FangSong_GB2312 |
| 楷体 / 楷体_GB2312 | KaiTi / KaiTi_GB2312 |
| 微软雅黑 / 雅黑 | Microsoft YaHei |
| 等线 | DengXian |
| 华文宋体 / 华文中宋 / 华文黑体 / 华文楷体 | STSong / STZhongsong / STHeiti / STKaiti |
| Times New Roman | Times New Roman |

## 字段对齐说明

- 对齐值：`"center" | "left" | "right" | "justify"`
- 行距：`1.0`(单倍) / `1.15` / `1.25` / `1.5`(常用) / `2.0`(双倍) — 也可以是固定 pt 值（行距 22 磅 → 22/12 ≈ 1.83）
- 首行缩进：以**字符数**为单位（中文论文常用 `2`，即 2 个汉字宽度）
- 边距：cm 为单位

## ⛔⛔⛔ 完成铁律（最高优先级）

**本步骤必须产出 `_text_profile.json`（合法 JSON，≥ 300 字节）**。

⛔ **结束前必跑产出验证**：
```bash
[ -f _text_profile.json ] && SZ=$(wc -c < _text_profile.json) || SZ=0
if [ "$SZ" -ge 300 ] && python3 -m json.tool _text_profile.json > /dev/null 2>&1; then
    echo "✅ _text_profile.json ($SZ bytes, 合法 JSON)"
else
    echo "❌ _text_profile.json 缺失或过小或不是合法 JSON — 必须补全后重新跑验证, 不要结束本步骤"
fi
```

## 工作流程

### Step 1: 读取所有可能的格式来源

```bash
echo "=== 检查格式来源 ==="

# 1. 用户在前端直接输入的文字要求
[ -f FORMAT_REQUIREMENTS.md ] && { echo "--- FORMAT_REQUIREMENTS.md ---"; cat FORMAT_REQUIREMENTS.md; }

# 2. 要求文档（学校规范、老师要求）：整份读，排版要求常和内容要求写在一起，只 grep 关键词会漏掉页眉、页码、题目字号
[ -f CUSTOM_REQUIREMENTS.md ] && { echo "--- CUSTOM_REQUIREMENTS.md ---"; cat CUSTOM_REQUIREMENTS.md; }

# 3. 当素材上传的文档里若有格式规范
for f in user_data/*_extracted.md user_data/*_extracted.txt; do
    [ -f "$f" ] || continue
    echo "--- 来自 $f 的格式段落 ---"
    grep -E '正文|宋体|黑体|楷体|仿宋|字号|字体|行距|缩进|边距|对齐|页面|页眉|页脚|页码|标题|目录|罗马' "$f" | head -50
done

# 4. 基础：有模板派生的用它，没有用这次导出的基础样式
if [ -f _derived_profile.json ]; then echo "--- _derived_profile.json（基础值）---"; cat _derived_profile.json;
elif [ -f _base_profile.json ]; then echo "--- _base_profile.json（基础值）---"; cat _base_profile.json; fi
```

### Step 2: 提取并理解格式要求

对每条格式要求，识别它属于哪个角色（正文/各级标题/表格/参考文献/封面标题/代码/图题等）：

| 要求示例 | 解析 |
|---------|------|
| "正文小四宋体，1.5 倍行距，首行缩进 2 字符" | body: 12pt SimSun，1.5 倍，缩进 2 |
| "论文题目黑体二号居中" | title.font_size_pt=22, title.font_family=SimHei, title.alignment=center |
| "一级标题（章）三号黑体居中加粗" | headings.level2_pt=16, level2_alignment=center, fonts.chinese_heading=SimHei, bold=true |
| "二级标题（节）四号黑体顶格" | headings.level3_pt=14, level3_alignment=left |
| "三级标题小四黑体" | headings.level4_pt=12 |
| "页边距上下 2.54cm，左右 3.17cm" | page.margin_top/bottom=2.54, left/right=3.17 |
| "参考文献小五号" | references.font_size_pt=9 |
| "表格内容五号宋体" | table.font_size_pt=10.5 |
| "页眉居中写'××大学本科毕业论文'，五号宋体" | header.text="××大学本科毕业论文", header.font=SimSun, header.font_size_pt=10.5, header.alignment=center |
| "页眉下加一条横线" | header.bottom_rule=true |
| "摘要、目录页码用罗马数字，正文页码从 1 开始" | thesis_layout.front_matter_numbering=upperRoman, body_numbering=decimal（只在基础里有 thesis_layout 时）|
| "页码居中宋体五号" | （docx_export 默认页码居中，无需特殊处理）|
| "图、表按章编号（图 3-1）""表题在上、图题在下""三线表" | 不是样式字段：编号和题注位置是写作步骤的事，三线表是默认；记进 `_matched_items` 说明已知晓即可 |

### Step 3: 构建 JSON

1. 基础：`_derived_profile.json` 存在就用它，否则用 `_base_profile.json`，都没有才用上面 Schema 的默认值
2. 把识别出来的字段**逐一覆盖**到对应位置（标题层级按上面的对应表，章 = level2）
3. 没识别到的字段**保留基础值**，不要乱改；基础里有、Schema 里没有的段（如 `thesis_layout`、`abstract`）原样保留
5. 在 `_matched_items` 数组里按顺序列出你识别到的每条规则（用人类可读的中文）

### Step 4: 输出

把构建好的 JSON 用 `Write` 工具写到 `_text_profile.json`：

```bash
# 验证 JSON 合法性
python3 -m json.tool _text_profile.json > /dev/null && echo "✅ JSON 合法" || echo "❌ JSON 不合法"

# 显示识别到的项
python3 -c "
import json
p = json.load(open('_text_profile.json', encoding='utf-8'))
print('识别到的格式要点:')
for item in p.get('_matched_items', []):
    print('  -', item)
"
```

### Step 5: 自检

确保：
- [ ] `_text_profile.json` 文件存在
- [ ] JSON 合法
- [ ] 所有识别出的格式都体现在了对应字段
- [ ] 未提到的字段是默认值（没有瞎改）
- [ ] `_matched_items` 列出至少 1 条（如果用户真的描述了格式）

## 输出文件

- `_text_profile.json` — 派生的样式 profile，docx-export 步骤会读取并应用

## 关键规则

1. **只产出 `_text_profile.json`**，不写任何其他文件，不修改正文
2. **不要瞎猜**：用户没明确说的字段保留默认值，别自作主张
3. **字号必须用 pt**（不是中文字号术语），字体必须用系统字体名
4. **JSON 必须合法**，否则 docx-export 会回退到默认 profile
5. **在 `_matched_items` 里详细列出识别到的项**，便于用户验证
