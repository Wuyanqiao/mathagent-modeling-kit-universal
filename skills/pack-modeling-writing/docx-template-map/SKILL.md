---
name: docx-template-map
description: "分析用户上传的 .docx/.dotx 模板，识别占位段位置，生成 _template_map.json，并通过「试填→自检→修复」循环验证映射正确性。Use when user says \"分析 word 模板\", \"识别模板占位\", \"docx-template-map\"."
argument-hint: [template-path]
---

# DOCX 模板占位映射器（带试填自检循环）

> **Cross-Agent Compatibility Note (MathAgent Modeling Kit)**: Ensure the workspace was initialized via `mma init <dir> --preset <preset>` (or MCP `init_workspace`), which creates `data/`, populates `_utils/` & `_templates/`, and writes `.mh/writing_spec.json` (single source of truth for `fast_mode`, `bigdata`, `stats_mode`, `problem_scope`, `preset`, mirrored into `AGENTS.md`/`CLAUDE.md`). **Always run Python scripts via `mma python <script.py>`** (uses the bundled 254+ pkg scientific runtime); treat `data/` and `user_data/` interchangeably (prefer `data/` when populated). Ignore any legacy desktop-backend/Modex wording below (`TaskOutput`, `后台自动还原`); invoke kit commands via `mma <subcommand>` or the `mathagent-modeling` MCP tools.

把用户上传的 `.docx` / `.dotx` 模板转换成 `docx_template_fill.py` 能用的「占位映射 JSON」，并通过「生成→试填→分析→修复」循环确保映射正确，让 docx-export 用上的 map 是已验证的。

## 输入

- **TEMPLATE_PATH**：从 `$ARGUMENTS` 传入；否则用 `.env_skill` 里的 `MH_TEMPLATE_FILE`（新建页“格式模板”上传、后台识别出的那份，放在 `user_template/`）；再没有才自动检测 `user_template/`、`user_data/` 下首个 `.docx` / `.dotx`（老工作流）
- **WORKSPACE**：当前工作区（含 `paper/main.md` 或 `COURSE_PAPER.md` 等已生成的 markdown）

## 输出

- `_template_map.json`（**必须**，工作区根目录）— 已验证可用
- `_template_structure.txt`（中间产物，模板段落清单）
- `_template_test_filled.docx`（中间产物，试填验证用，最后会保留以便检查）
- `_template_check_report.md`（中间产物，记录每轮自检发现的问题）

## 核心原则

1. **不要凭推理就交付** — 必须真实跑过 `fill_template`，并验证结果 docx 是否含残留占位/示例/说明文字
2. **idx 是硬约束** — 一旦 anchor idx 错位，整个填充失败，所以每轮都要打印实际段落对照
3. **删除冲突要避免** — `delete_paragraph_indices` 不能包含任何 `*_anchor_para_idx` 的值，否则 anchor 段被删，对应 section 整段消失
4. **最多 3 轮自检** — 第 3 轮还失败就如实记录，让后续 docx-export 退到正则启发式

## ⛔⛔⛔ 完成铁律（最高优先级）

**本步骤必须产出 `_template_map.json`（合法 JSON，含 anchor_para_idx 字段）+ `_template_check_report.md`（自检报告）**。

⛔ **结束前必跑产出验证**：
```bash
PASS=true
[ -f _template_map.json ] && SZ=$(wc -c < _template_map.json) || SZ=0
if [ "$SZ" -ge 100 ] && python3 -m json.tool _template_map.json > /dev/null 2>&1; then
    echo "✅ _template_map.json ($SZ bytes, 合法 JSON)"
else
    echo "❌ _template_map.json 缺失或不是合法 JSON"
    PASS=false
fi
[ -f _template_check_report.md ] && echo "✅ _template_check_report.md" || { echo "❌ _template_check_report.md 缺失"; PASS=false; }
[ "$PASS" != true ] && echo "⛔ 产出验证失败 — 必须补全后重新跑验证, 不要结束本步骤"
```

## 工作流程

### Step 1：定位模板 + 源 markdown

```bash
TEMPLATE=""
source .env_skill 2>/dev/null || true
if [ -n "$ARGUMENTS" ] && [ -f "$ARGUMENTS" ]; then
    TEMPLATE="$ARGUMENTS"
elif [ -n "$MH_TEMPLATE_FILE" ] && [ -f "$MH_TEMPLATE_FILE" ]; then
    # 新建页“格式模板”上传的 Word 模板（.docm 已去宏另存为 .docx），后台识别时点名的就是它
    TEMPLATE="$MH_TEMPLATE_FILE"
else
    # 先找格式模板目录，再找 user_data/（老工作流），最后扫工作区根
    for cand in user_template/*.docx user_template/*.dotx user_template/*/*.docx user_template/*/*.dotx \
                user_data/*.docx user_data/*.dotx *.docx *.dotx; do
        [ -f "$cand" ] || continue
        # 跳过我们自己生成的
        case "$cand" in
            *converted.docx|*test_filled.docx|*paper/main.docx|paper/*.docx) continue;;
        esac
        TEMPLATE="$cand"; break
    done
fi
[ -z "$TEMPLATE" ] && { echo "未找到模板"; exit 1; }
echo "Template: $TEMPLATE"

# 源 markdown — 先尝试已生成的论文 / 报告
SOURCE=""
for cand in paper/main.md PROPOSAL.md LITERATURE_REVIEW.md COURSE_PAPER.md COURSE_REPORT.md; do
    [ -f "$cand" ] && { SOURCE="$cand"; break; }
done
[ -z "$SOURCE" ] && echo "⚠ 未找到源 markdown，只能生成 map 不能试填"
echo "Source MD: $SOURCE"
```

### Step 2：dump 模板结构

⛔ 工具文件：复制到 `_utils/` 目录（`docx_template_analyze.py` / `docx_template_fill.py` / `docx_export.py`）。统一用 `python _utils/<tool>.py` 调用。

```bash
python _utils/docx_template_analyze.py \
    --template "$TEMPLATE" \
    --output _template_structure.json \
    --summary _template_structure.txt
```

`_template_structure.txt` 形如：

```
=== 模板结构清单（语言：zh）===
[段   1]     标题（此处换成论文的标题）
[段   2]     摘要
[段   3]     (说明：以下开始写摘要...)
[段  38]     正文内容(原则上不能超过20页)
[段  43]     参考文献 （可另起一页）
[段  52]     附录（另起一页）
```

### Step 2.5：表格式模板（开题报告表、任务书一类）走格子填法

`_template_structure.txt` 开头出现"=== 表格式模板：认出 N 个填写格 ==="时，这是一张大表、每个格子写一部分的模板（高校开题报告表多是这样）。段落占位在这种模板里找不到位置，**不要**按 Step 3 找 anchor：导出时 `docx_template_fill.py` 按格子的标签把报告各节（`## 一、……`）填进对应格子，论文题目填进题目格，姓名、学号、导师、日期和各级意见、签字栏原样留给作者和老师。

1. 用 **Write** 写 `_template_map.json`（下面原样，anchor 都写 null）：
```text
{
  "language": "zh",
  "table_form": true,
  "title_anchor_para_idx": null,
  "abstract_anchor_para_idx": null,
  "body_anchor_para_idx": null,
  "references_anchor_para_idx": null,
  "appendix_anchor_para_idx": null,
  "en_abstract_anchor_para_idx": null,
  "keep_for_user_paragraph_indices": [],
  "delete_paragraph_indices": [],
  "preserve_table_indices": []
}
```
2. 跳到 Step 4 跑合法性自检，再按 Step 5 试填。试填的 log 里应有一行 `Table-form template filled: N cell(s), empty=[...]`：
   - `empty` 里列出的是学校模板有、报告里没有对应内容的格子：在 `_template_check_report.md` 写明是哪几格，提醒作者在报告里补上这一部分（标题照模板写）后再导出；这一步不改报告正文；
   - 用 Step 6 的分析看试填结果：每个填写格里都有内容、填写说明（如"（不少于 3000 字）"）已经去掉、题目格有题目、意见栏和签字栏没被改动。
3. 格子对错了（比如两节挤进同一格而另一格空着），在报告里写清楚是哪几节、哪几格，**不要**改回段落占位（把 `table_form` 改成 false 会让整篇正文落到表格外面）；报告各节的标题和学校模板的标签说法一致时，对位最准。
4. 写 Step 8 的报告时，"anchor 映射"一节换成"格子对位"：列出每个填写格的标签和填进去的报告章节。

### Step 3：用 Read 工具读 _template_structure.txt，按语义判断占位

按以下顺序识别每个 anchor：

| anchor | 识别特征 |
|---|---|
| `title_anchor_para_idx` | 含「标题」/「题目」/「Title」+「此处」/「填」/「换成」/「__」 |
| `abstract_anchor_para_idx` | 段是「摘要」/「Abstract」/「[摘 要]」/「摘 要」 |
| `body_anchor_para_idx` | 段是「正文内容(...)」/「正文」/「绪论」/「Body」 |
| `references_anchor_para_idx` | 段是「参考文献」/「References」/「Bibliography」 |
| `appendix_anchor_para_idx` | 段是「附录」/「Appendix」/「Annex」（可选） |
| `en_abstract_anchor_para_idx` | 中文摘要之后单独的英文摘要占位：段是「Abstract」/「[Abstract]」，或含 “Abstract:” 加说明文字（可选，中文期刊常见） |

**中文期刊 Word 模板常见的、要作者自己填的项**（事实，软件不编）：中图分类号、文献标识码、文章编号、DOI、收稿日期 / 修回日期、基金项目、作者简介、通信作者、作者姓名与单位（含英文的）。
- 这些段的 idx 全部放进 `keep_for_user_paragraph_indices`：**不删、不填**，原样留给作者；
- 它们**不能**出现在 `delete_paragraph_indices` 里；填充脚本也会把它们当成摘要清理的停止边界；
- 交付报告里逐项列出来，提醒作者填写。

收集 `delete_paragraph_indices`：
- 起头 `(注：` `（说明：` `(示例：` 的提示段
- 含「请删除」/「看完后删除」/「示例段落」
- 含「[编号] 作者」/「书籍的表述方式」/「参考文献著录格式」
- **模板示例正文**（如果模板含完整示例论文）：示例的章节标题、正文段落、图题表题、示例的代码——清单里有字的示例段都要列，一段不漏
  - 夹在这些段中间的示例表格（清单里的 `[表 N]`）、示例图片和公式、空行（清单里的 `<空>`）不用列：导出时它们跟着两边的示例段一起删掉
  - 漏列一段有字的示例段，它会留在成品里，还会把示例切成两截；哪一截里一段都没列，那一截的表格和空行就不会清
- **格式说明区**（如「装订格式」「撰写格式要求」等独立章节及其下属段落）
- **多余空段**：摘要 anchor 之后到正文 anchor 之间的空段（fill 会替换）

`preserve_table_indices`（清单里 `[表 N]` 的 N）：正文位置之后，到「参考文献 / 附录 / 致谢」为止（后面没有这些标题就到文末），夹在要删的示例段中间的表格、最后一段示例之后的表格都当示例删掉；其中确实是模板固定内容、要留下的才把序号写进来。
- 表格里写着成绩、评分、评语、意见、签字、盖章这类字、**而且留着空格子待填**的（成绩评定表、评语表），工具自己认得出来、不会删，写不写都行；格子都填满了的（多半是样例论文里的统计表）不算，要留就写进来；
- 别的要留的固定表格（实验记录表、任务安排表……）一定要写进来；模板最后面（最后一段示例之后）的固定表格尤其别漏：不写会被当成示例最后那张表删掉；
- 正文位置之前的表格（封面信息表等）和「参考文献」之后的表格不会被删，不用写；
- 图片不用写：夹在示例段中间的示例图会删；文末、分节符之前那一块里的图（落款、印章、校徽）不删；
- 带分节符的示例段（它后面换了页面设置：横排页、另起页码、换页眉）照样列进 `delete_paragraph_indices`：工具只清掉它的文字、留着分节符，页面设置不会乱；
- 「撰写格式要求」这类讲排版的条目（“正文用小四号宋体”）列进 `delete_paragraph_indices` 就行，它们不算示例正文，旁边的表格不会跟着删；
- 没有要留的就写 `[]`，不要照抄别处的数字。

⛔ 关键约束（必须自检）：
- `delete_paragraph_indices` **不能**含任何 anchor idx，也不能含 `keep_for_user_paragraph_indices` 里的 idx
- 例如 `body_anchor_para_idx=36`，那 36 不能在 `delete_paragraph_indices` 里

### Step 4：写出 _template_map.json（v1）

⛔ 先用 **Write** 工具把下面的内容原样存成文件，再运行后面的命令；不要改回 heredoc（`<< 'EOF'`）——本机 Bash 会把成对的反斜杠 `\\` 吃成一个（加引号也一样），正则、LaTeX 换行会被悄悄改坏。

（1）用 **Write** 原样写入 `_template_map.json`：
```text
{
  "language": "zh",
  "title_anchor_para_idx": <N>,
  "abstract_anchor_para_idx": <N>,
  "body_anchor_para_idx": <N>,
  "body_anchor_mode": "delete",
  "references_anchor_para_idx": <N>,
  "appendix_anchor_para_idx": <N or null>,
  "en_abstract_anchor_para_idx": <N or null>,
  "keep_for_user_paragraph_indices": [...],
  "delete_paragraph_indices": [...],
  "preserve_table_indices": [...]
}
```

这份映射对应哪一份模板，由导出工具自己记在旁边的 `_template_map.stamp.json` 里（照映射填成一份以后写的），不用看也不要改它。
⛔ 项目文件夹里已经有一份 `_template_map.json` 时也要重新写一遍（用 Write 整份重写，哪怕核对下来序号都不用变）：试填的 log 里要是有“`_template_map.json` 是另一份模板的……这次不用”，说明模板换过了，旧文件原样留着的话工具不会用它。

写完后立即用 Bash 自检 anchor 与 delete 列表无冲突：

⛔ 先用 **Write** 工具把下面的内容原样存成文件，再运行后面的命令；不要改回 heredoc（`<< 'EOF'`）——本机 Bash 会把成对的反斜杠 `\\` 吃成一个（加引号也一样），正则、LaTeX 换行会被悄悄改坏。

（1）用 **Write** 把下面的脚本存成 `_tmp/docx-template-map-1.py`：
```python
import json
m = json.load(open('_template_map.json', encoding='utf-8'))
del_set = set(m.get('delete_paragraph_indices') or [])
anchors = {k: m.get(k) for k in [
    'title_anchor_para_idx', 'abstract_anchor_para_idx', 'en_abstract_anchor_para_idx',
    'body_anchor_para_idx', 'references_anchor_para_idx',
    'appendix_anchor_para_idx',
]}
for k, v in anchors.items():
    if v is not None and v in del_set:
        print(f"❌ {k}={v} 在 delete_paragraph_indices 里 — 必须移除")
        import sys; sys.exit(1)
keep = set(m.get('keep_for_user_paragraph_indices') or [])
if keep & del_set:
    print(f"❌ 留给作者填的段 {sorted(keep & del_set)} 在 delete_paragraph_indices 里 — 必须移除")
    import sys; sys.exit(1)
print("OK: anchors、留给作者填的段与 delete_paragraph_indices 无冲突")
```

然后运行：
```bash
python3 _tmp/docx-template-map-1.py
```

### Step 5：试填一次

```bash
[ -z "$SOURCE" ] && exit 0  # 没源 md 就交付当前 map

python _utils/docx_template_fill.py \
    --template "$TEMPLATE" \
    --source "$SOURCE" \
    --output _template_test_filled.docx \
    --workspace . 2>&1 | tee _template_fill.log
```

**重点关注 log 中的：**
- `Title replaced via template_map: '...'`  → 标题命中
- `Abstract (N paras) + keywords inserted`  → 摘要命中
- `Body (N elements) inserted (anchor_mode=delete)`  → 正文命中
- `References (N items) inserted`  → 参考文献命中
- `Appendix (N elements) inserted`  → 附录命中（可选）
- `Deleted N sample leftover(s) between them: T table(s), P picture / formula paragraph(s), B blank paragraph(s)`  → 夹在示例段中间的表格、图片、空行清掉了多少（模板是完整示例论文时才有这一行）

**如果 log 里有** `_template_map.json 是另一份模板的（模板换过，还没重新识别占位），这次不用`：这一轮试填没有用上映射（上面几行会全部缺失）。回到 Step 4，对着现在的 `_template_structure.txt` 用 Write 把 `_template_map.json` 整份重写，再试填。

**如果某条 log 缺失**，说明对应 anchor 错位 / 已被删除。需要修 map：
- 缺 `Body` → `body_anchor_para_idx` 不对，重新核对实际正文起点段
- 缺 `Abstract` → `abstract_anchor_para_idx` 不对
- log 含 `body_p anchor: ... has_parent=False` → anchor 被某个 `delete_paragraph_indices` 误删

### Step 6：分析试填后的 docx，定量检查残留

```bash
python _utils/docx_template_analyze.py \
    --template _template_test_filled.docx \
    --output _template_filled_structure.json \
    --summary _template_filled_structure.txt
```

读 `_template_filled_structure.txt`，逐项检查：

| 检查项 | 命中（fail）即为 bug |
|---|---|
| **占位符未替换** | 含「(此处换成」「请输入」「____」「[摘 要]」「<TITLE>」 |
| **模板示例正文残留** | 含模板原本的示例标题（"职场不败玫瑰" / "1.1文献综述" / "2.1创建文档" 等） |
| **示例表格 / 图片 / 空行残留** | 「参考文献」之前的 `[表 N]` 比源 md 里的表格多，或者正文结束到「参考文献」之间还有一长串 `<空>`（示例图片在清单里也是 `<空>`） |
| **格式说明残留** | 含「[编号] 作者」「装订格式」「撰写格式要求」「参考文献著录格式说明」 |
| **应有内容缺失** | 检查源 md 的章节标题在 filled docx 中是否出现 |
| **封面字段保留** | 检查模板原有的封面字段（学院 / 学号 / 学校 / 参赛编号 等）仍在 |
| **模板固定表格保留** | `_template_structure.txt` 里正文位置之后那些不是示例的表格（成绩评定表、评语表、实验记录表……），在试填结果里一张都不能少 |
| **作者填写项保留**（中文期刊） | `keep_for_user_paragraph_indices` 里每一段（中图分类号、文献标识码、基金、作者简介、收稿日期……）在试填结果里都还在、原样没被填 |
| **英文摘要**（中文期刊） | 源 md 有英文 Abstract 时，试填结果里英文摘要和 Key words 都在，并且在模板的英文摘要位置（log 有 `English abstract`） |

```bash
# 残留占位检查
echo "=== 残留占位 ==="
grep -nE '(此处|请输入|请填写|____|\[摘 要\]|<.*>)' _template_filled_structure.txt | grep -v '^=' || echo "OK 无占位残留"

# 残留示例 / 格式说明（用户根据模板特征自行补充关键词）
echo "=== 残留示例 ==="
grep -nE '(职场不败玫瑰|1\.1文献综述|2\.1创建文档|装订格式|参考文献著录格式|\[编号\] 作者)' \
    _template_filled_structure.txt || echo "OK 无示例残留"

# 应有内容（源 md 的章节标题）
echo "=== 源 md 章节是否在 filled 里 ==="
grep -E '^##\s' "$SOURCE" | sed 's/^## *//' | while read title; do
    [ -z "$title" ] && continue
    if grep -qF "$title" _template_filled_structure.txt; then
        echo "  ✅ $title"
    else
        echo "  ❌ 缺失: $title"
    fi
done
```

### Step 7：如有问题，调整 _template_map.json 重试

把 Step 6 的发现写到 `_template_check_report.md`，然后用 Edit 工具修 map。常见修复：

| 现象 | 修复 |
|---|---|
| Body 章节缺失 | 核对 `_template_structure.txt` 中正文起点段的真实 idx，更新 `body_anchor_para_idx` |
| 示例正文残留（如"绪论 / 1.1文献综述"） | 把它们的 idx 加到 `delete_paragraph_indices` |
| 示例表格 / 图片 / 一长串空行残留 | 它两边还有没列进 `delete_paragraph_indices` 的示例段（有字的），补进去；确实要留的表格把序号写进 `preserve_table_indices` |
| 格式说明残留（如"装订格式" 整章） | 找到该段及其后所有相关段，全部加到 `delete_paragraph_indices` |
| 摘要被删（"Abstract 0 paras"）| `abstract_anchor_para_idx` 不对，或 anchor 被 `delete_paragraph_indices` 误删 |
| 封面字段消失 | `delete_paragraph_indices` 误把封面段（学院/学号等）也删了，移除 |
| 模板的固定表格不见了 | 它夹在要删的示例段中间，被当成示例清掉了：把它在清单里的 `[表 N]` 序号写进 `preserve_table_indices` |

修完 map 后回到 Step 4 的合法性自检 → Step 5 重试。**最多循环 3 次**，第 3 次仍失败也保存当前 map 让 docx-export 自己处理（fill_template 内部有 fallback）。

### Step 8：清理 + 输出报告

试填验证通过后，用 **Write** 写最终报告 `_template_check_report.md`（结构如下，把 `$TEMPLATE`、`$SOURCE`、`$title_idx` 等换成实际值；⛔ 不要用 Bash heredoc 写——本机会把成对的反斜杠吃成一个，不加引号时 `$` 和反引号还会被 shell 展开）：

```markdown
# DOCX 模板占位映射报告

**模板**：`$TEMPLATE`
**源 markdown**：`$SOURCE`
**自检轮数**：N / 3
**最终状态**：✅ 通过 / ⚠️ 部分通过 / ❌ 未通过

## anchor 映射

| 区域 | idx | 命中段文本 |
|------|-----|------------|
| 标题 | $title_idx | ... |
| 摘要 | $abs_idx | ... |
| 正文起点 | $body_idx | ... |
| 参考文献 | $ref_idx | ... |
| 附录 | $app_idx | ... |

## 删除段（共 N 个）

按类别归类：
- 标题占位说明：[idx 列表]
- 摘要说明：[idx 列表]
- 模板示例正文：[idx 列表]
- 格式说明区：[idx 列表]

## 自检结果

- ✅/❌ 占位符全部替换
- ✅/❌ 模板示例残留清除
- ✅/❌ 格式说明清除
- ✅/❌ 应有正文章节齐全
- ✅/❌ 封面字段保留

## 留给作者填写的项

（逐项列出 `keep_for_user_paragraph_indices` 里的段：中图分类号、文献标识码、文章编号、收稿日期、基金项目、作者简介、作者与单位……软件不编这些事实）

## 仍需人工处理

（如有残留无法自动修，列在此处）
```

保留 `_template_test_filled.docx`（用户可下载查看预览），让后续 docx-export 步骤跑正式版。

## 注意事项

1. **不要硬编码模板字段名** — 全部按段落内容语义判断
2. **anchor 找不到的占位 → null** — 让 fill 退到正则兜底
3. **多语言模板（中英对照）** — 取占字符多的那个作为 `language`
4. **示例正文要彻底清理** — 用户绝不希望看到模板自带的"职场不败玫瑰"之类示例文字
5. **不要扩大删除范围** — 只删确认是说明 / 示例的段，宁可漏删也不要误删用户上传内容
6. **最多 3 轮** — 防止陷入死循环；第 3 轮仍失败时保存当前 map，让 fill_template 退到正则
