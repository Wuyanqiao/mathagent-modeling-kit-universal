#!/usr/bin/env node
/**
 * md_to_docx.js — Markdown → DOCX 转换器（中文学术格式）
 * 基于 docx.js 库，支持公式、三线表、自动编号、上标引用、参考文献。
 *
 * 用法：
 *   node md_to_docx.js --source paper.md --output paper.docx [--workspace .]
 */

'use strict';

const fs = require('fs');
const path = require('path');

const docx = require('docx');
const {
  Document, Packer,
  Paragraph, TextRun,
  Footer, Header,
  PageNumber, AlignmentType, LineRuleType, HeadingLevel,
  BorderStyle, WidthType, ShadingType, VerticalAlign, VerticalMergeType,
  HorizontalPositionRelativeFrom, VerticalPositionRelativeFrom, TextWrappingType,
  ImageRun,
  Table, TableRow, TableCell, TableLayoutType,
  MathRun,
  TableOfContents, PageBreak,
} = docx;

// 版式标记（仅 profile.layout_markers=true 时启用，如市调报告）：
// 单独一行的 <!-- pagebreak --> 分页、<!-- toc --> 插入目录域。必须在剥 HTML 注释前换成占位符。
const PAGEBREAK_SENTINEL = '\x00MH_PAGEBREAK\x00';
const TOC_SENTINEL = '\x00MH_TOC\x00';
// 美赛摘要页表头：单独一行 <!-- summary-sheet problem=B [control=…] [year=…] -->（同样只在 layout_markers 时生效）
const SHEET_SENTINEL = '\x00MH_SHEET\x00';
let _summarySheet = null;  // 解析出的表头值；队号也给页眉 {CONTROL} 用

// 正文段前间距（仅 profile.body.paragraph_space_before_pt 存在时生效，旧 profile 不受影响）
// 行距见 bodyLine：正文固定值 / 最小值照写，否则按倍数（11-16 内测前排查 B2）
function bodySpacing(fontPt, lineMulValue) {
  const spacing = bodyLine(fontPt, lineMulValue);
  const before = PROFILE.body && PROFILE.body.paragraph_space_before_pt;
  if (typeof before === 'number' && before > 0) spacing.before = Math.round(before * 20);
  return spacing;
}

// 按级别取标题字体/加粗（profile.headings.levelN_font / levelN_bold，缺省沿用旧行为）
function headingFont(level) {
  const h = PROFILE.headings || {};
  return h['level' + level + '_font'] || PROFILE.fonts.chinese_heading;
}
function headingBold(level) {
  const h = PROFILE.headings || {};
  const v = h['level' + level + '_bold'];
  return typeof v === 'boolean' ? v : !!h.bold;
}

// 图题/表题样式（profile.caption 存在时生效；缺省为旧的宋体五号加粗）
// keepWithNext：表题在表格上方，要和表格排在同一页（不让表题孤零零留在上一页页底）
const CAPTION_MATH = /\$[^$\n]+\$|\\\(|\\\[/;
function captionParagraph(text, keepWithNext) {
  const cap = PROFILE.caption || {};
  const style = {
    font: { eastAsia: cap.font || 'SimSun', ascii: PROFILE.fonts.latin, hAnsi: PROFILE.fonts.latin },
    size: cap.size_pt ? pt2half(cap.size_pt) : 21,
    bold: typeof cap.bold === 'boolean' ? cap.bold : true,
    color: '000000',
  };
  // 图题、表题里有 $\alpha$ 这类行内公式时照正文一样转成 Word 公式（曾原样印出“Cronbach's $\alpha$ 系数”，10-25 市调实测）；
  // 没有公式的照旧整行一段字（走正文那套会把“表1 受访者”里的空格换成不断行空格，表题文字就和原来不一样了）
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    keepNext: !!keepWithNext,
    indent: { firstLine: 0 },
    spacing: { before: 60, after: 120 },
    children: CAPTION_MATH.test(String(text))
      ? parseInlineWithMath(String(text), style, { keepSpaces: true })
      : [new TextRun({ text: cleanInline(text), ...style })],
  });
}

// 图片下面紧跟的一行图题（"图 1 本研究技术路线"、"**图 4-1：方法对比**"、"Figure 2. Overview"）。
// 格式自检会把列表里的图注、alt 里的图题改成图片下面单独一行；这时 alt 再当图题，Word 里同一个图题出现两次
// （开题实测 10-13）。只认短的一行：带句号、"显示/表明"的是正文里讲图的句子，不算；和 alt 里的图号不一致也不算。
const FIG_CAPTION_LINE = /^(?:图|Figure|Fig\.?)\s*([0-9A-Za-z]+(?:[-.．—–][0-9]+)*)(?:\s|[:：．.、]|$)/;
function captionLineAfter(lines, i, alt) {
  for (let j = i + 1; j < lines.length && j <= i + 3; j++) {
    const s = lines[j].trim();
    if (!s) continue;
    const text = s.replace(/^\*\*(.*)\*\*$/, '$1').trim();
    const m = text.match(FIG_CAPTION_LINE);
    if (!m || text.length > 60 || /[。！？；]|显示|表明|可以看出|可见|说明了/.test(text)) return null;
    const altNum = (alt || '').trim().match(FIG_CAPTION_LINE);
    if (altNum && altNum[1] !== m[1]) return null;
    return { text, index: j };
  }
  return null;
}

// 表格上方单独一行的表题（“表 1 样本的描述统计”“**表 2-1 回归结果**”“续表 1”“Table 3. Results”）。以前只有市调档案
// （caption.detect_table_caption）认表题，别的论文里这一行按正文排：左对齐、带首行缩进、正文字号（10-14 量成品版式时
// 看到）。现在都认，但要下面紧跟着表格、这一行又不像句子——“表 1 给出了……”“表 2 列出了……”是正文里讲表的话。
const TABLE_CAPTION_LINE = /^(?:续表|表|Table)\s*([0-9A-Za-z]+(?:[-.．—–][0-9]+)*)(?:\s|[:：．.、]|$|(?=[\u4e00-\u9fff]))/;
const TABLE_CAPTION_SENTENCE = /^\s*(?:中的|中所|里的|所示|给出|列出|展示|显示|表明|说明|反映|描述|对比|比较|汇总|总结|呈现|统计了|可以|可见|是|为|的)|^\s*(?:shows?|presents?|lists?|illustrates?|summari[sz]es?|compares?|reports?|gives?|displays?|contains?|provides?|is|are|was|were)(?:\s|$)/i;
function tableCaptionAbove(lines, i, stripped) {
  const text = stripped.replace(/^\*\*(.*)\*\*$/, '$1').trim();
  const m = text.match(TABLE_CAPTION_LINE);
  if (!m || text.length > 60 || /[。！？；]/.test(text)) return null;
  if (TABLE_CAPTION_SENTENCE.test(text.slice(m[0].length))) return null;
  for (let j = i + 1; j < lines.length && j <= i + 3; j++) {
    const s = lines[j].trim();
    if (!s) continue;
    return s.startsWith('|') ? text : null;
  }
  return null;
}
const DocxMath = docx.Math;

const { mathmlToDocxChildren, temmlSafeLatex } = require('./mathml-to-docx');
const temml = require('temml');

// 常量
const PAGE_W = 11906;
const PAGE_H = 16838;

const THICK = { style: BorderStyle.SINGLE, size: 12, color: '000000' };
const THIN  = { style: BorderStyle.SINGLE, size: 6,  color: '000000' };
const NONE  = { style: BorderStyle.NONE,   size: 0,  color: 'FFFFFF' };

let _chapter = 0;

// ===== 块级公式定界符判据（⛔ 提取成模块级：单行与多行两条路径共用同一份，
//       ⛔ 不许各写一份 —— 旧版就是两份各自写死"严格数字编号"，改一处漏一处）=====

/**
 * 是否为块级公式的闭合行。
 * ⛔⛔ 判据方向：【只要 trim 后以 $$ 开头，就认作闭合】，
 *    ⛔ 不要去枚举"合法的编号形态"——尾巴形态是无穷的，枚举必漏。
 *    旧版只认严格数字 /\(\d+(?:\.\d+)?\)/，于是这些全部漏判：
 *      `$$ (8′)` 撇号编号（实测事故：一篇论文 17 处块级公式全中招）
 *      `$$ （5）` 全角括号 / `$$ 8` 裸编号 / `$$ (6) 补充说明` 编号后带字
 *    漏判的后果不是"编号丢失"而是【吞后文】：收不到闭合行就一路吞到文件尾，
 *    后续正文、公式、![](figures/x.png) 图片引用全被当成数学内容 →
 *    公式一个字一个字竖排、图片加载失败。
 * ⛔ 与 skills/patent-build/tools/math_render.py 的 _match_block_close()
 *    逐字同款判据，两处都要改。宁可多认，绝不少认。
 */
function isBlockEndLine(s) {
  const t = String(s == null ? '' : s).trim();
  if (t.startsWith('$$')) return true;
  // 内容行末尾闭合 "...latex... $$"
  if (t.endsWith('$$')) return true;
  return false;
}

/**
 * 从闭合行的尾巴里尽力提取编号，返回已带括号的 label（如 "(8′)"）或 ''。
 * ⛔ 与闭合判定【解耦】：提不出编号也绝不把该行改判成非闭合，只是丢弃尾巴。
 */
function extractTailLabel(tail) {
  const t = String(tail == null ? '' : tail).trim();
  if (!t) return '';
  // 尾巴里写成 \tag{n} 的（如 `$$ \tag{8}`）优先
  const mTag = t.match(/\\tag\{([^}]*)\}/);
  // 半角 ( ) 与全角 （ ）内的任意编号：8 / 3.14 / 8′ / A-1 / 2.3
  const mParen = t.match(/[(（]\s*([^)）]{1,24}?)\s*[)）]/);
  // 裸编号：`$$ 8`、`$$ 8′`
  const mBare = t.match(/^([0-9][0-9A-Za-z.\-′']*)$/);
  const num = ((mTag && mTag[1]) || (mParen && mParen[1]) ||
               (mBare && mBare[1]) || '').trim();
  return num ? '(' + num + ')' : '';
}

// 默认样式参数（与 LaTeX cumcmthesis.cls 对标：A4, 25mm, 12pt SimSun, 1.5 倍行距, 2em 首行缩进）
const DEFAULT_PROFILE = {
  page: { margin_top_cm: 2.5, margin_bottom_cm: 2.5, margin_left_cm: 2.5, margin_right_cm: 2.5 },
  fonts: { chinese_heading: 'SimHei', chinese_body: 'SimSun', latin: 'Times New Roman', monospace: 'Consolas' },
  body: { font_size_pt: 12, line_spacing: 1.5, first_line_indent_chars: 2 },
  headings: { level1_pt: 16, level2_pt: 14, level3_pt: 12, level4_pt: 11, bold: true,
              level1_alignment: 'center', level2_alignment: 'left', level3_alignment: 'left' },
  table: { font_size_pt: 10.5, header_bold: true, top_border_pt: 1.5, header_border_pt: 0.75, bottom_border_pt: 1.5 },
  references: { hanging_indent_cm: 0.74, font_size_pt: 10.5 },
  abstract: { label_size_pt: 14, body_size_pt: 12, label_bold: true, label_alignment: 'center' },
  keywords: { label_size_pt: 12, label_bold: true, font: 'SimHei' },
  code_block: { font_size_pt: 9, line_spacing: 1.0, background_color: 'F5F5F5' },
};

let PROFILE = JSON.parse(JSON.stringify(DEFAULT_PROFILE));

// 两种颜色按比例混合（六位十六进制，t=0 是 a、t=1 是 b）：表格主题色的浅色表头、隔行底色、组间细线用
function mixHex(a, b, t) {
  const pa = String(a).replace('#', ''), pb = String(b).replace('#', '');
  let out = '';
  for (let k = 0; k < 6; k += 2) {
    const v = Math.round(parseInt(pa.slice(k, k + 2), 16) * (1 - t) + parseInt(pb.slice(k, k + 2), 16) * t);
    out += Math.max(0, Math.min(255, v)).toString(16).padStart(2, '0');
  }
  return out.toUpperCase();
}

// 辅助函数：pt → half-points（docx.js 用半磅作字号单位）
const pt2half = (pt) => Math.round(pt * 2);
// pt → twips（用于行距和字符间距）
const pt2twips = (pt) => Math.round(pt * 20);
// 行距倍数 → 240ths（AUTO 模式 line 字段单位 = 1/240 倍数，240=1.0 倍）
// ⛔ v1.4.3 修复：旧公式 `mul * baseSize * 20` 在 baseSize≠12 时把"倍数"算成绝对 twip，
// 配 LineRuleType.AUTO 时被 Word 解释为 (mul*baseSize*20)/240 = mul*baseSize/12 倍 → 标题行距巨大
// 新公式：忽略 baseSize（保留参数仅为向后兼容签名），统一返回 mul × 240
// 旧调用方影响（baseSize=12 不变；baseSize≠12 行距变小到正确值）：
//   body 12pt × 1.5 → 之前 360 / 改后 360 = 1.5 倍（不变）
//   h2 18pt × 1.5 → 之前 540 (2.25倍) / 改后 360 = 1.5 倍（修正）
//   code 9pt × 1.0 → 之前 180 (0.75倍) / 改后 240 = 1.0 倍（修正过紧）
//   refs 10.5pt × 1.25 → 之前 262 (1.09倍) / 改后 300 = 1.25 倍（修正过紧）
const lineMul = (mul, _baseSize) => Math.round(mul * 240);
// 行距的合理范围（11-16 内测前排查 B2）：用户 Word 模板正文“固定值 20 磅”以前被量成 254000“倍”，乘 240 按多倍写进 Word，
// 行距离谱。倍数不在 0~5 倍之间的当没写、用默认；正文固定值 / 最小值（profile.body.line_spacing_rule = exact / at_least，
// line_spacing_pt = 磅数）按 LineRuleType.EXACT / AT_LEAST 写，twips = 磅 × 20；磅数不在 6~100 之间的当没写、按倍数
const LINE_MUL_MAX = 5;
const LINE_PT_MIN = 6;
const LINE_PT_MAX = 100;
function saneLineMul(value, fallback) {
  const v = (typeof value === 'number' || typeof value === 'string') ? Number(value) : NaN;
  return Number.isFinite(v) && v > 0 && v <= LINE_MUL_MAX ? v : fallback;
}
// 正文的倍数行距（标题、摘要标题、文档默认段落也用它）
function bodyLineMul() {
  return saneLineMul(PROFILE.body && PROFILE.body.line_spacing, DEFAULT_PROFILE.body.line_spacing);
}
// 正文的固定值 / 最小值行距 { line, lineRule }；没写、写得不对返回 null（按倍数）
function bodyFixedLine() {
  const body = PROFILE.body || {};
  const rule = String(body.line_spacing_rule || '').toLowerCase().replace(/[^a-z]/g, '');
  const pt = (typeof body.line_spacing_pt === 'number' || typeof body.line_spacing_pt === 'string')
    ? Number(body.line_spacing_pt) : NaN;
  if (!Number.isFinite(pt) || pt < LINE_PT_MIN || pt > LINE_PT_MAX) return null;
  if (rule === 'exact' || rule === 'exactly') return { line: pt2twips(pt), lineRule: LineRuleType.EXACT };
  if (rule === 'atleast') return { line: pt2twips(pt), lineRule: LineRuleType.AT_LEAST };
  return null;
}
// 正文类段落（正文、摘要正文、关键词）的行距
function bodyLine(fontPt, lineMulValue) {
  return bodyFixedLine()
    || { line: lineMul(saneLineMul(lineMulValue, DEFAULT_PROFILE.body.line_spacing), fontPt), lineRule: LineRuleType.AUTO };
}
// cm → twips
const cm2twips = (cm) => Math.round(cm * 567);

// 页面正文总宽（twips）：A4 21cm - 左右边距。按 PROFILE 实时算，替代写死的 CONTENT_W。
function contentWidthTwips() {
  const left = PROFILE.page.margin_left_cm != null ? PROFILE.page.margin_left_cm : 2.5;
  const right = PROFILE.page.margin_right_cm != null ? PROFILE.page.margin_right_cm : 2.5;
  return PAGE_W - cm2twips(left) - cm2twips(right);
}
// 栏数（默认 1）
function columnCount() {
  const n = parseInt(PROFILE.page.columns, 10);
  return Number.isFinite(n) && n >= 2 ? n : 1;
}
// 单栏可用宽（twips）：双栏时 = (正文宽 - 栏间距×(n-1)) / n；单栏时 = 正文宽。
// 表格/图片都缩到这个宽度，防止双栏下冲破栏界。
function colBodyWidthTwips() {
  const n = columnCount();
  const total = contentWidthTwips();
  if (n < 2) return total;
  const spacing = cm2twips(PROFILE.page.column_spacing_cm != null ? PROFILE.page.column_spacing_cm : 0.6);
  return global.Math.floor((total - spacing * (n - 1)) / n);
}
// 首行缩进（按字符数 × 字号，1 字 = 字号 pt × 20 twips/pt）
const firstLineTwips = (chars, sizePt) => Math.round(chars * sizePt * 20);

// 加载 profile JSON 并合并到全局 PROFILE
function loadProfile(profilePath) {
  if (!profilePath || !fs.existsSync(profilePath)) return;
  try {
    const data = JSON.parse(fs.readFileSync(profilePath, 'utf-8'));
    PROFILE = deepMerge(DEFAULT_PROFILE, data);
  } catch (e) {
    console.error('Failed to load profile:', e.message);
  }
}

function deepMerge(base, override) {
  const out = { ...base };
  for (const k of Object.keys(override)) {
    if (override[k] && typeof override[k] === 'object' && !Array.isArray(override[k])
        && base[k] && typeof base[k] === 'object' && !Array.isArray(base[k])) {
      out[k] = deepMerge(base[k], override[k]);
    } else {
      out[k] = override[k];
    }
  }
  return out;
}

// CLI 参数解析
function parseArgs() {
  const args = { source: null, output: null, workspace: null, profile: null };
  const argv = process.argv.slice(2);
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--source' || argv[i] === '-s') args.source = argv[++i];
    else if (argv[i] === '--output' || argv[i] === '-o') args.output = argv[++i];
    else if (argv[i] === '--workspace' || argv[i] === '-w') args.workspace = argv[++i];
    else if (argv[i] === '--profile' || argv[i] === '-p') args.profile = argv[++i];
  }
  if (!args.source || !args.output) {
    console.error('Usage: node md_to_docx.js --source <md> --output <docx> [--workspace <dir>] [--profile <json>]');
    process.exit(1);
  }
  args.workspace = args.workspace || path.dirname(args.source);
  return args;
}


// Markdown 的反斜杠转义（\* \_ \` \# \| \~）：先换成私用区占位符，去完加粗、斜体记号再还原成字面字符。
// 曾把“\**p* < 0.05，\*\**p* < 0.01”（*p < 0.05、**p < 0.01 的显著性说明）印成“\p < 0.05，\\p < 0.01”（10-25 市调实测）。
// 公式（$…$、\(…\)）在 parseInlineWithMath 里先切出去，不经过这里，LaTeX 的反斜杠不受影响。
const MD_ESCAPE_CHARS = '*_`#|~';
function protectMdEscapes(text) {
  return String(text).replace(/\\([*_`#|~])/g, (_m, ch) => String.fromCharCode(0xE011 + MD_ESCAPE_CHARS.indexOf(ch)));
}
function restoreMdEscapes(text) {
  return String(text).replace(/[-]/g, (ch) => MD_ESCAPE_CHARS[ch.charCodeAt(0) - 0xE011]);
}

// 清理行内 Markdown 标记 + 修正 LaTeX 风格引号 + ASCII 直引号 → 中文弯引号
function cleanInline(text) {
  return restoreMdEscapes(cleanInlineMarks(protectMdEscapes(text)));
}

function cleanInlineMarks(text) {
  return text
    // 先处理 LaTeX 风格的引号（在 inline code 之前，避免反引号被误处理）
    .replace(/``([^`'\n]+?)''/g, '\u201c$1\u201d')  // ``...'' → "..."
    .replace(/(^|[\s（(])`([^`'\n]+?)'(?=[\s，。、；：！？)）]|$)/g, '$1\u2018$2\u2019')  // `...' → '...'（避免误吞 inline code）
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/__(.+?)__/g, '$1')
    .replace(/(?<!\*)\*(?!\*)([^*\n]+)\*(?!\*)/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    // ⛔ ASCII 直引号 → 中文弯引号 (仅在中文上下文)
    // 必须在去除 markdown 后做, 避免误改 [text](url) 里的引号
    // 启发式: 引号内或外侧 80 字符内有中文/中文标点 → 中文弯引号; 否则保留 ASCII (代码/英文)
    .replace(/"([^"\n]{1,500}?)"/g, function (match, inner) {
      // offset 处获取上下文判断
      var idx = arguments[arguments.length - 2];
      var src = arguments[arguments.length - 1];
      // 1. 引号内含中文/中文标点 → 转
      if (/[\u4e00-\u9fa5\u3000-\u303f\uff00-\uffef]/.test(inner)) {
        return '\u201c' + inner + '\u201d';
      }
      // 2. 引号外侧 ±60 字符有中文 → 转 (例如 '"abc"研究')
      var leftCtx = src.substring(Math.max(0, idx - 60), idx);
      var rightCtx = src.substring(idx + match.length, idx + match.length + 60);
      if (/[\u4e00-\u9fa5]/.test(leftCtx) || /[\u4e00-\u9fa5]/.test(rightCtx)) {
        return '\u201c' + inner + '\u201d';
      }
      return match;
    })
    // 单引号同理 (但要避免误改英文 it's / don't)
    .replace(/'([^'\n]{1,500}?)'/g, function (match, inner) {
      var idx = arguments[arguments.length - 2];
      var src = arguments[arguments.length - 1];
      if (/[\u4e00-\u9fa5\u3000-\u303f\uff00-\uffef]/.test(inner)) {
        return '\u2018' + inner + '\u2019';
      }
      var leftCtx = src.substring(Math.max(0, idx - 60), idx);
      var rightCtx = src.substring(idx + match.length, idx + match.length + 60);
      if (/[\u4e00-\u9fa5]/.test(leftCtx) || /[\u4e00-\u9fa5]/.test(rightCtx)) {
        return '\u2018' + inner + '\u2019';
      }
      return match;
    })
    .trim();
}

// 行内公式 + 上标引用解析
// textStyle: 可选，给纯文本 TextRun 应用的样式（字体/字号/加粗/颜色），公式 / 上标节点不受影响
function renderNativeMath(latex, displayMode) {
  try {
    const mathml = temml.renderToString(temmlSafeLatex(latex), { displayMode, throwOnError: true });
    if (/<merror\b/.test(mathml)) throw new Error('MathML contains an error');
    const kids = mathmlToDocxChildren(mathml);
    if (!kids || !kids.length) throw new Error('empty native equation');
    return new DocxMath({ children: kids });
  } catch (e) {
    throw new Error('DOCX_FORMULA_ERROR: ' + String(e.message || e).slice(0, 240)
      + '；公式片段：' + latex.slice(0, 160));
  }
}

// profile.typography.keep_numbers_together（市调报告）：负号不与数字分开（Word 会在“-”后折行，
// 曾排成“置信区间 -”/“34.5~-22.0”“β=-”/“0.174”），换成同形的不断行连字符 U+2011；
// 数字与后面的汉字单位之间的空格换成不断行空格（“60–69”/“岁”）。字形不变，只改折行位置。
function keepNumbersTogether(s) {
  if (!(PROFILE.typography && PROFILE.typography.keep_numbers_together)) return s;
  return String(s).replace(/(?<![\dA-Za-z])-(?=\d)/g, '\u2011')
    .replace(/(\d)[ \t]+(?=[\u4E00-\u9FFF])/g, '$1\u00A0');
}

// 11-16 内测前排查 B11：方括号里的数是不是文献引用。口径和 tools/scholar_fetch.py 的 _bracket_kind、
// skills/shared-scripts/survey_numbering.py 的 bracket_kind 一致，改一处要一起改（对照测试
// web/backend/tests/test_numeric_brackets_word_1116.py）：含 0 的、四位数的（[0,1]、[2010-2020]）、∈ = 后面的、
// “取值在[1,3]之间”“[1,3]以内”这类数值区间不当引用；拿不准的（“研究[1,3]之间”“取[2,3]较好”）也照正文排、不排成上标
// （宁可不动）。只看紧挨着的字：前 12 个、后 8 个。
const CITE_IV_BEFORE = /(?:(?<![A-Za-z])(?:[Cc][Ii]|[Ii][Nn][Tt][Ee][Rr][Vv][Aa][Ll]|[Rr][Aa][Nn][Gg][Ee])|置信区间|区间|范围|值域|定义域|取值|介于|属于|位于|处于|落在|落入|限定在|限定于|限制在|限制于|控制在|映射到|映射至|归一化到|归一化至|缩放到|缩放至|标准化到|标准化至|变换到|变换至|服从|设为|设置为|设定为|取为|值为|值是|值在)\s*(?:为|是|在|于|到|至)?\s*$/;
const CITE_IV_AFTER = /^\s*(?:之间|之内|以内|范围|区间|内(?![容涵部在])|个(?![别人体性])|次(?![之要])|倍|%|％|分(?![别析类为布开成化])|年(?![代份度鉴报])|岁|元(?![素分])|天(?![然气津])|小时|分钟|个月|上(?:连续|单调|可导|可微|可积|有界|均匀|服从|取值)|中(?:取值|取整|随机|均匀)|的(?:整数|实数|随机数|均匀分布|取值|区间|范围))/;
const CITE_MATH_BEFORE = /(?:∈|∉|=|＝|∪|∩|×)\s*$/;           // x∈[2,5]、区间=[1,2]、[1,3]∪[5,7]
const CITE_MATH_AFTER = /^\s*(?:∪|∩|×)/;
const CITE_NEAR_BEFORE = /(?:在|于|为|取|是|到|至)\s*$/;       // 只有一个字的线索：前后都有才算区间，只有一边的拿不准
const CITE_NEAR_AFTER = /^\s*(?:中|上|里)/;
const CITE_LIKE_BEFORE = /(?:文献|研究|学者|等人|等|见|参见|详见|参考|参阅|引自|综述|工作|方法|模型|理论|观点|成果|结论|报告|如|例如|比如|诸如|et al\.?)\s*$/;
const CITE_LIKE_AFTER = /^\s*(?:等|指出|表明|认为|发现|提出|证明|证实|研究|分析|探讨|讨论|采用|利用|使用|构建|建立|基于|总结|综述|也|均|都|分别|进一步|中(?:提出|指出|给出|讨论|研究|分析|采用|使用)|的(?:研究|工作|方法|模型|结论|观点|基础|思路|框架|成果|做法|结果))/;
const CITE_HEAD_INTERVAL = /区间|范围|值|上下限|界限|range|interval|value/i;   // 表格里整格就是方括号：看表头和这一行第一格
const CITE_HEAD_CITE = /文献|来源|出处|引用|研究|reference|source|citation/i;

// 'cite' 排成上标；'skip'（数值区间、公式写法）、'unsure'（拿不准）照正文排。
// label：表格单元格才有，这一列的表头和这一行的第一格（整格就是这个方括号时按它们认）。
function citeKind(text, start, bracket, label) {
  const inner = bracket.slice(1, -1);
  const raw = inner.match(/\d+/g) || [];
  if (raw.some(n => n.startsWith('0') || n.length > 3)) return 'skip';
  const pair = raw.length === 2 && !/[\-–—~～]/.test(inner);
  const end = start + bracket.length;
  if (label !== undefined && !text.slice(0, start).trim() && !text.slice(end).trim()) {
    if (pair && CITE_HEAD_INTERVAL.test(label)) return 'skip';
    return raw.length === 1 || CITE_HEAD_CITE.test(label) ? 'cite' : 'unsure';
  }
  const before = text.slice(Math.max(0, start - 12), start).replace(/[*_]/g, '');
  const after = text.slice(end, end + 8).replace(/[*_]/g, '');
  if (CITE_MATH_BEFORE.test(before) || CITE_MATH_AFTER.test(after)) return 'skip';
  if (raw.length !== 2) return 'cite';
  const like = CITE_LIKE_BEFORE.test(before) || CITE_LIKE_AFTER.test(after);
  const nearB = CITE_NEAR_BEFORE.test(before), nearA = CITE_NEAR_AFTER.test(after);
  if (CITE_IV_BEFORE.test(before) || CITE_IV_AFTER.test(after) || (nearB && nearA)) return pair && !like ? 'skip' : 'unsure';
  if (nearB || nearA) return like || !pair ? 'cite' : 'unsure';
  return 'cite';
}

function parseInlineWithMath(text, textStyle, opts) {
  const parts = [];
  const ts = textStyle || {};
  // opts.keepSpaces：图题、表题用，字照原样（不做 keepNumbersTogether 的空格替换，和不带公式的题注一致）
  const tidy = opts && opts.keepSpaces ? (s) => cleanInline(s) : (s) => keepNumbersTogether(cleanInline(s));
  // 支持四种公式定界符：
  //   $...$       （Markdown 风格行内）
  //   \(...\)     （LaTeX 原生行内）
  //   $$...$$     （Markdown 风格块级，单行）
  //   [n] / [1,2] / [1-3]  （上标引用，纯数字方括号）
  //   <sup>...</sup>       （HTML 上标）
  //   <sub>...</sub>       （HTML 下标）
  // 注意 \\(...\\) 在 JS 字符串里要写 \\\\(...
  const re = /((?<!\\)\$\$[^$\n]+\$\$)|((?<![\\$])\$(?!\$)[^$\n]+(?<!\\)\$)|(\\\([\s\S]*?\\\))|(\\\[[\s\S]*?\\\])|(\[\d+(?:[,\-]\d+)*\])|(<sup>[\s\S]*?<\/sup>)|(<sub>[\s\S]*?<\/sub>)|(`[^`\n]*`)/gi;
  let lastIdx = 0;
  let m;

  // Pair emphasis before math splits the text into runs. Ignore literal stars
  // inside equations, code, escaped characters and significance annotations.
  if (text.includes('**') && !opts?.strongParsed) {
    const free = text.replace(re, token => 'x'.repeat(token.length));
    const marks = [...free.matchAll(/(?<![\\*])\*\*(?!\*)/g)];
    let start = 0;
    for (let i = 0; i + 1 < marks.length; i++) {
      const a = marks[i].index, b = marks[i+1].index;
      if (b <= a+2 || /\s/.test(free[a+2]) || /\s/.test(free[b-1])) continue;
      const sub = (from, to, style) => {
        if (to <= from) return;
        parts.push(...parseInlineWithMath(text.slice(from, to), style,
          {...opts, strongParsed: true, edges: {
            lead: from > 0 || opts?.edges?.lead, trail: to < text.length || opts?.edges?.trail
          }}));
      };
      sub(start, a, ts);
      sub(a+2, b, {...ts, bold:true});
      start = b+2;
      i++;
    }
    if (start) {
      if (start < text.length) parts.push(...parseInlineWithMath(text.slice(start), ts,
        {...opts, strongParsed:true, edges:{...opts?.edges, lead:true}}));
      return parts;
    }
  }

  const renderMath = renderNativeMath;

  const makeTextRun = (txt, extraStyle) => new TextRun({
    text: tidy(txt),
    color: '000000',
    ...ts,
    ...(extraStyle || {}),
  });
  // 公式、引用标号、粗体把一句话切成几段，每段两头的空格以前一律去掉（cleanInlineMarks 最后的 trim）：中文稿看不出来，
  // 英文稿里词就粘在一起了——11-18 小白真跑美赛 Word 版，“where $p(i)$ is one of”排成 wherep(i)is one of，摘要里
  // “REML **linear mixed models** with”排成 REMLlinear mixed modelswith（一篇 11 处粗体、几十处公式）。
  // 现在：段和段之间的那个空格留一个——挨着空格的是西文字母、数字才留；挨着汉字、全角标点的照旧不留（中文里公式两边
  // 不空格），空格后面紧跟逗号句号、前面紧跟左括号的也不留。整段话最前、最后的空格照旧去掉（opts.edges 说明这一段前后
  // 还接着别的字时除外，见 parseAbstractInline）。
  const edges = (opts && opts.edges) || {};
  const WIDE = /[\u2E80-\u9FFF\uF900-\uFAFF\u3000-\u303F\uFF00-\uFFEF]/;
  // tight：后面紧跟的是上标引用（“pairing [10].”排成 pairing 加上标的 10，标号前面不空格，和以前一样）
  const pieceRun = (from, to, tight) => {
    const raw = text.slice(from, to);
    const body = tidy(raw);
    const hasLead = /^\s/.test(raw) && (from > 0 || edges.lead);
    const hasTrail = !tight && /\s$/.test(raw) && (to < text.length || edges.trail);
    if (!body) {
      // 两个公式之间只隔着空格（“$a$ $b$”）：留一个；后面紧跟上标引用的（“$\bar\eta_i$ [9]”）不留
      const inner = (from > 0 || edges.lead) && (to < text.length || edges.trail);
      return new TextRun({ text: raw && inner && !tight ? ' ' : '', color: '000000', ...ts });
    }
    const lead = hasLead && !WIDE.test(body[0]) && !/[,.;:!?)\]}%]/.test(body[0]) ? ' ' : '';
    const last = body[body.length - 1];
    const trail = hasTrail && !WIDE.test(last) && !/[(\[{]/.test(last) ? ' ' : '';
    return new TextRun({ text: lead + body + trail, color: '000000', ...ts });
  };

  while ((m = re.exec(text)) !== null) {
    // 11-16 内测前排查 B11：数值区间（“取值在[1,3]之间”“[0,1]”）、拿不准的照正文排，不排成上标
    const kind = m[5] ? citeKind(text, m.index, m[5], opts && opts.citeLabel) : '';
    if (m.index > lastIdx) {
      parts.push(pieceRun(lastIdx, m.index, kind === 'cite' || !!m[6]));
    }
    if (m[1]) {
      // $$...$$ → 块公式（在行内还原成行内显示）
      parts.push(renderMath(m[1].slice(2, -2), false));
    } else if (m[2]) {
      // $...$ → 行内
      parts.push(renderMath(m[2].slice(1, -1), false));
    } else if (m[3]) {
      // \(...\) → 行内
      parts.push(renderMath(m[3].slice(2, -2), false));
    } else if (m[4]) {
      // \[...\] → 块（在行内显示）
      parts.push(renderMath(m[4].slice(2, -2), false));
    } else if (m[5]) {
      // 上标引用 [n] — 强制 superScript，但保留字体/字号（kind 在上面算过）
      parts.push(kind === 'cite' ? makeTextRun(m[5], { superScript: true }) : makeTextRun(m[5]));
    } else if (m[6]) {
      // <sup>...</sup> HTML 上标 — 提取内部文本作为上标 (Claude 常输出 <sup>[2]</sup>)
      const _supInner = m[6].replace(/^<sup>/i, '').replace(/<\/sup>$/i, '');
      parts.push(makeTextRun(_supInner, { superScript: true }));
    } else if (m[7]) {
      // <sub>...</sub> HTML 下标
      const _subInner = m[7].replace(/^<sub>/i, '').replace(/<\/sub>$/i, '');
      parts.push(makeTextRun(_subInner, { subScript: true }));
    } else if (m[8]) {
      parts.push(new TextRun({text:m[8].slice(1, -1), font:PROFILE.fonts.monospace, color:'000000', ...ts}));
    }
    lastIdx = m.index + m[0].length;
  }
  if (lastIdx < text.length) {
    parts.push(pieceRun(lastIdx, text.length));
  }
  if (parts.length === 0) parts.push(pieceRun(0, text.length));
  return parts;
}

// extraBeforeTwips：额外的段前距（表格后紧跟的正文段用，见 profile.table.space_after_pt）
function bodyPara(text, extraBeforeTwips) {
  const fontPt = PROFILE.body.font_size_pt;
  const lineMulValue = PROFILE.body.line_spacing;
  const indentChars = PROFILE.body.first_line_indent_chars;
  const spacing = bodySpacing(fontPt, lineMulValue);
  if (extraBeforeTwips > 0) spacing.before = (spacing.before || 0) + extraBeforeTwips;
  return new Paragraph({
    children: parseInlineWithMath(text),
    indent: { firstLine: firstLineTwips(indentChars, fontPt) },
    spacing,
  });
}

// 表注段落（profile.note：font_size_pt 缺省取表格字号，line_spacing 缺省 1.0）：两端对齐、不缩进、段后留半行
function notePara(text) {
  const note = PROFILE.note || {};
  const sizePt = note.font_size_pt || tableFontPtFor(PROFILE);
  return new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    indent: { firstLine: 0 },
    spacing: { before: 60, after: 120, line: lineMul(saneLineMul(note.line_spacing, 1.0), sizePt), lineRule: LineRuleType.AUTO },
    children: parseInlineWithMath(text, {
      font: { eastAsia: PROFILE.fonts.chinese_body, ascii: PROFILE.fonts.latin, hAnsi: PROFILE.fonts.latin },
      size: pt2half(sizePt),
      color: '000000',
    }),
  });
}

// 摘要正文行内解析：把 **加粗** 段解析成 bold 的 run，其余段正常；
// 加粗段内部仍走 parseInlineWithMath（公式/上下标照常渲染，文本 run 叠加 bold）。
// 与 python 侧 _add_runs_with_inline_bold 对齐（同样的 .+? 非贪婪切分）。仅摘要正文用。
function parseAbstractInline(text) {
  const out = [];
  const parts = text.split(/(\*\*.+?\*\*)/);
  for (let i = 0; i < parts.length; i++) {
    const seg = parts[i];
    if (!seg) continue;
    const m = seg.match(/^\*\*(.+?)\*\*$/);
    if (m) {
      // 加粗段：textStyle 传 {bold:true}，makeTextRun 会把文本 run 设为加粗；公式 run 不受影响
      for (const child of parseInlineWithMath(m[1], { bold: true })) out.push(child);
    } else {
      // 粗体前后的那个空格留着（11-18：英文摘要里粗体前后的词粘在一起），见 parseInlineWithMath 的 pieceRun
      const edges = { lead: parts.slice(0, i).some(Boolean), trail: parts.slice(i + 1).some(Boolean) };
      for (const child of parseInlineWithMath(seg, undefined, { edges })) out.push(child);
    }
  }
  if (out.length === 0) {
    for (const child of parseInlineWithMath(text)) out.push(child);
  }
  return out;
}

// 摘要正文段落：段落格式与 bodyPara 完全一致（首行缩进/行距），仅 children 换成
// 支持 **加粗** 的 parseAbstractInline。用于竞赛摘要加粗关键方法名/关键结果数值。
function abstractBodyPara(text) {
  const fontPt = PROFILE.body.font_size_pt;
  const lineMulValue = PROFILE.body.line_spacing;
  const indentChars = PROFILE.body.first_line_indent_chars;
  return new Paragraph({
    children: parseAbstractInline(text),
    indent: { firstLine: firstLineTwips(indentChars, fontPt) },
    spacing: bodySpacing(fontPt, lineMulValue),
  });
}

function h1(text, isFirst) {
  _chapter++;
  const titleCfg = PROFILE.title || {};
  // 第一个 H1 用 title 样式（论文标题，居中、加粗），替代封面
  // 字号 / 行距 / 段前段后 都从 titleCfg 读，让各 profile 可控
  if (isFirst && titleCfg) {
    const sizePt = titleCfg.font_size_pt || 22;
    const align = titleCfg.alignment === 'left' ? AlignmentType.LEFT : AlignmentType.CENTER;
    // ⛔ 行距：用 240ths（AUTO 模式 line 字段单位 = 1/240 倍数，240=1.0倍）
    // 之前 lineMul(mul, sizePt) = mul*sizePt*20，在 22pt × 1.5 时返回 660 → Word 解释为 660/240 = 2.75 倍行距 → 标题两行间距巨大
    const lineSpacing = saneLineMul(titleCfg.line_spacing, 1.15);
    const lineTwentieths = Math.round(lineSpacing * 240);
    // 段前段后：默认 12pt / 6pt（240/120 twip），原 480/360 让标题占用过大空间
    const spaceBeforeTwip = (titleCfg.space_before_pt != null ? titleCfg.space_before_pt : 12) * 20;
    const spaceAfterTwip = (titleCfg.space_after_pt != null ? titleCfg.space_after_pt : 6) * 20;
    return new Paragraph({
      heading: HeadingLevel.HEADING_1,
      indent: { firstLine: 0 },
      alignment: align,
      spacing: { before: spaceBeforeTwip, after: spaceAfterTwip, line: lineTwentieths, lineRule: LineRuleType.AUTO },
      children: [new TextRun({
        text: cleanInline(text),
        bold: titleCfg.bold !== false,
        font: { ascii: PROFILE.fonts.latin,
                eastAsia: titleCfg.font_family || PROFILE.fonts.chinese_heading,
                hAnsi: PROFILE.fonts.latin },
        size: pt2half(sizePt),
        color: '000000',
      })],
    });
  }
  const sizePt = PROFILE.headings.level1_pt;
  const align = PROFILE.headings.level1_alignment === 'left' ? AlignmentType.LEFT : AlignmentType.CENTER;
  return new Paragraph({
    heading: HeadingLevel.HEADING_1,
    indent: { firstLine: 0 },
    alignment: align,
    spacing: { before: 240, after: 120, line: lineMul(bodyLineMul(), sizePt), lineRule: LineRuleType.AUTO },
    children: [new TextRun({
      text: cleanInline(text), bold: !!PROFILE.headings.bold,
      font: { ascii: PROFILE.fonts.latin, eastAsia: PROFILE.fonts.chinese_heading, hAnsi: PROFILE.fonts.latin },
      size: pt2half(sizePt),
      color: '000000',
    })],
  });
}

// 章、节标题的装饰（profile.heading_deco，市调报告有视觉主题时导出脚本按主题色写；没有这一项时标题和原来一字不差）：
//   h2（章）：band 整条主题色底、白字、左端一截辅色；tint 浅色底加左侧粗条；rule 标题下粗细双线；sandwich 上下两道线夹住
//   h3（节）：bar 左侧一道色条；underline 下面一道细线；plain 只把字换成主题深色
// 只用段落自己的底色和边线，字体、字号、对齐都不动（大赛统一格式照旧）。左边线画在缩进外侧，所以左缩进 = 线宽 + 间隔，
// 色条的左沿正好齐正文左边。
function headingDeco(level) {
  const d = PROFILE.heading_deco;
  if (!d || typeof d !== 'object' || Array.isArray(d) || (level !== 2 && level !== 3)) return null;
  const hex = (v, dflt) => (/^[0-9A-Fa-f]{6}$/.test(String(v || '')) ? String(v).toUpperCase() : dflt);
  const main = hex(d.color, null);
  if (!main) return null;
  const second = hex(d.second, main), ink = hex(d.ink, main), pale = hex(d.pale, mixHex(main, 'FFFFFF', 0.88));
  const line = (size, color, space, style) => ({ style: style || BorderStyle.SINGLE, size, color, space: space || 0 });
  if (level === 2) {
    if (d.h2 === 'band') {
      return { color: 'FFFFFF', fill: main, indent: { left: 240 }, before: 260, after: 150,
        border: { top: line(16, main), bottom: line(16, main), left: line(48, second, 6) } };
    }
    if (d.h2 === 'tint') {
      return { color: ink, fill: pale, indent: { left: 240 }, before: 260, after: 150,
        border: { top: line(12, pale), bottom: line(12, pale), left: line(48, main, 6) } };
    }
    if (d.h2 === 'sandwich') {
      return { color: ink, before: 260, after: 150, border: { top: line(12, main, 4), bottom: line(6, second, 4) } };
    }
    if (d.h2 === 'rule') {
      return { color: ink, before: 220, after: 150, border: { bottom: line(18, main, 4, BorderStyle.THIN_THICK_SMALL_GAP) } };
    }
    return { color: ink };
  }
  if (d.h3 === 'bar') return { color: ink, indent: { left: 210 }, border: { left: line(36, main, 6) } };
  if (d.h3 === 'underline') return { color: ink, border: { bottom: line(6, mixHex(main, 'FFFFFF', 0.45), 2) } };
  return { color: ink };
}

function headingDecoProps(deco) {
  if (!deco) return {};
  return {
    ...(deco.border ? { border: deco.border } : {}),
    ...(deco.fill ? { shading: { type: ShadingType.CLEAR, color: 'auto', fill: deco.fill } } : {}),
  };
}

function h2(text, sizeOverridePt) {
  const sizePt = sizeOverridePt || PROFILE.headings.level2_pt;
  const align = PROFILE.headings.level2_alignment === 'center' ? AlignmentType.CENTER : AlignmentType.LEFT;
  const deco = headingDeco(2);
  return new Paragraph({
    heading: HeadingLevel.HEADING_2,
    indent: { firstLine: 0, ...((deco && deco.indent) || {}) },
    alignment: align,
    spacing: { before: (deco && deco.before) || 180, after: (deco && deco.after) || 90, line: lineMul(bodyLineMul(), sizePt), lineRule: LineRuleType.AUTO },
    ...headingDecoProps(deco),
    children: [new TextRun({
      text: cleanInline(text), bold: headingBold(2),
      font: { ascii: PROFILE.fonts.latin, eastAsia: headingFont(2), hAnsi: PROFILE.fonts.latin },
      size: pt2half(sizePt),
      color: deco ? deco.color : '000000',
    })],
  });
}

function h3(text) {
  const sizePt = PROFILE.headings.level3_pt;
  const align = PROFILE.headings.level3_alignment === 'center' ? AlignmentType.CENTER : AlignmentType.LEFT;
  const deco = headingDeco(3);
  return new Paragraph({
    heading: HeadingLevel.HEADING_3,
    indent: { firstLine: 0, ...((deco && deco.indent) || {}) },
    alignment: align,
    spacing: { before: 120, after: 60, line: lineMul(bodyLineMul(), sizePt), lineRule: LineRuleType.AUTO },
    ...headingDecoProps(deco),
    children: [new TextRun({
      text: cleanInline(text), bold: headingBold(3),
      font: { ascii: PROFILE.fonts.latin, eastAsia: headingFont(3), hAnsi: PROFILE.fonts.latin },
      size: pt2half(sizePt),
      color: deco ? deco.color : '000000',
    })],
  });
}

// H4/H5/H6 共用样式
function h4(text) {
  const sizePt = PROFILE.headings.level4_pt || 11;
  return new Paragraph({
    heading: HeadingLevel.HEADING_4,
    indent: { firstLine: 0 },
    alignment: AlignmentType.LEFT,
    spacing: { before: 100, after: 50, line: lineMul(bodyLineMul(), sizePt), lineRule: LineRuleType.AUTO },
    children: [new TextRun({
      text: cleanInline(text), bold: headingBold(4),
      font: { ascii: PROFILE.fonts.latin, eastAsia: headingFont(4), hAnsi: PROFILE.fonts.latin },
      size: pt2half(sizePt),
      color: '000000',
    })],
  });
}

function tableFontPtFor(profile) {
  return (profile && profile.table && profile.table.font_size_pt) || 10.5;
}

// Word clips a non-wrapping equation at the cell edge, even with a valid
// fixed table width. Reserve space for the widest math token in each column.
// Units here are twips. Estimate Cambria Math at the body size, since Word
// can ignore a cell's text size on native OMML runs.
function mathCellWidth(value) {
  const formula = /\$([^$\n]+)\$|\\\((.*?)\\\)|\\\[(.*?)\\\]/g;
  const pt = Math.max(tableFontPtFor(PROFILE), PROFILE.body.font_size_pt || 12);
  let required = 0;
  for (const [,a,b,c] of String(value).matchAll(formula)) {
    const visible = (a || b || c || '')
      .replace(/\\(?:text|mathrm|mathbf|mathit|operatorname|left|right|displaystyle)\b/g, '')
      .replace(/\\([a-zA-Z]+)/g, 'X').replace(/\\(?:,|;|:|!| )/g, ' ')
      .replace(/\\%/g,'%').replace(/[{}_^]/g, '');
    let em = 0;
    for (const ch of visible) {
      em += /[\u3000-\u9fff%MW]/.test(ch) ? 1 : /[\s.,]/.test(ch) ? 0.3 :
        /[+−=\-<>]/.test(ch) ? 1.0 : /[\d]/.test(ch) ? 0.59 : 0.68;
    }
    required = Math.max(required, Math.ceil(em * pt * 20) + 280);
  }
  return required;
}

function tableSections(headers, rows) {
  const available = colBodyWidthTwips();
  const required = headers.map((header, i) => rows.reduce(
    (width, row) => Math.max(width, mathCellWidth(row[i])), mathCellWidth(header)));
  if (!required.some(Boolean)) return [threeLineTable(headers, rows)];
  const widths = required.map(w => Math.max(w, 4 * 20 * tableFontPtFor(PROFILE) + 180));
  const groups = [];
  let chosen = [0], used = widths[0];
  for (let i = 1; i < headers.length; i++) {
    if (used + widths[i] > available && chosen.length > 1) {
      groups.push(chosen);
      chosen = [0];
      used = widths[0];
    }
    chosen.push(i);
    used += widths[i];
  }
  groups.push(chosen);
  const blocks = [];
  for (const [j, indices] of groups.entries()) {
    const floors = indices.map(i => widths[i]);
    if (floors.reduce((a,b) => a+b, 0) > available) {
      throw new Error('DOCX_TABLE_ERROR: ' + indices.map(i => headers[i]).join(' / '));
    }
    if (j) {
      const title = headers.some(h => /[\u4e00-\u9fff]/.test(h)) ? '续表' : 'Table continued';
      blocks.push(captionParagraph(title + ' (' + (j+1) + '/' + groups.length + ')', true));
    }
    const project = row => indices.map(i => row[i]);
    blocks.push(threeLineTable(project(headers), rows.map(project), floors));
  }
  return blocks;
}

function threeLineTable(headers, rows, floors = null) {
  const colCount = headers.length;
  // ⛔ 双栏时表宽必须锁到单栏栏宽，否则冲破栏界。colBodyWidthTwips 单栏=正文宽（无回归）。
  const tableW = colBodyWidthTwips();
  const colW = global.Math.floor(tableW / colCount);
  let colWidths = Array(colCount).fill(colW);
  colWidths[colCount - 1] = tableW - colW * (colCount - 1);
  // profile.table.auto_widths：按各列实际需要的宽度分配列宽（未开启的样式保持等宽，不影响其他工作流）。
  // 等宽时长文字列被挤成竖条、“%”被挤到下一行；只按字数比例分又会把“0.037”“<0.001”这类数字列挤成两行，
  // 表头“非标准化系数 B”曾被挤成三行；反过来硬让表头排一行，又把“变量”列压到四个字宽、标签折成三行。
  // 宽度以半个字宽为单位（汉字算 2，西文按 Times New Roman 粗估）：
  //   1. 表头、单元格都排一行放得下 → 按需要的宽度比例摊开；
  //   2. 放不下 → 数字列不折行；文字列统一设上限，从宽往窄找第一个放得下的。表头排一行、表头允许折两行
  //      （在汉字间、空格处断，“B”“β”不单独掉到下一行）各算一种方案，取整张表总行数少的，一样多时取表头一行；
  //   3. 两种都放不下（列太多）→ 按需要的宽度比例缩。
  // 会折行的文字列，表身单元格左对齐（长文字居中排列参差不齐）；表头、数字列和短文字列仍居中。
  const wrapCols = new Set();
  let cellSide = 120;                             // 单元格左右边距（twips）
  if (PROFILE.table && PROFILE.table.auto_widths && colCount > 1) {
    // 只去掉成对的 **加粗** 记号：“0.566***”里的星号是显著性标记，曾被当成加粗记号删掉两颗，列宽算窄、Word 把最后一颗星折到下一行
    const clean = (s) => String(s == null ? '' : s).replace(/\$[^$]*\$/g, 'xxxx').replace(/\*\*(.+?)\*\*/g, '$1').trim();
    // 全角：汉字与全角标点，以及中文排版里按全角排的破折号、弯引号、省略号、箭头、圈码
    const isWide = (ch) => /[\u2E80-\uFFFF\u2014\u2018-\u201F\u2026\u2190-\u21FF\u2460-\u27BF]/.test(ch);
    const charUnits = (ch) => {
      if (isWide(ch)) return 2;
      if (ch === ' ') return 0.5;
      if (ch === '%') return 1.7;
      if (/[MW]/.test(ch)) return 1.9;
      if (/[A-Z]/.test(ch)) return 1.45;
      if (/[mw]/.test(ch)) return 1.5;
      if (/[iljtfr.,:;!|']/.test(ch)) return 0.6;
      return 1;
    };
    const dispLen = (s) => {
      let n = 0;
      for (const ch of clean(s)) n += charUnits(ch);
      return n;
    };
    // 折成两行时较宽那一行的宽度：汉字之间、空格处可断，连在一起的字母数字不拆；行首不放闭合标点；
    // 每行至少两个字宽（“标准/误”“非标准化系数/B”这种只掉下一个字的折法不算），没有合适断点就不折
    const twoLineLen = (s) => {
      const chars = [...clean(s)];
      const total = dispLen(s);
      let best = total;
      let acc = 0;
      for (let k = 0; k < chars.length - 1; k++) {
        const a = chars[k];
        const c = chars[k + 1];
        acc += charUnits(a);
        if (!(/\s/.test(a) || /\s/.test(c) || isWide(a) || isWide(c))) continue;
        if (/[，。、；：！？）》」』】,.;:!?)\]%]/.test(c) || /[（《「『【(\[]/.test(a)) continue;
        const left = acc - (/\s/.test(a) ? charUnits(a) : 0);
        const right = total - acc - (/\s/.test(c) ? charUnits(c) : 0);
        if (left < 3.9 || right < 3.9) continue;
        best = Math.min(best, Math.max(left, right));
      }
      return best;
    };
    // 按给定宽度从左往右能排下的最长前缀（Word 的折行方式），用来判断折行表头第二行会不会只剩一个字
    const greedyRest = (s, w) => {
      const chars = [...clean(s)];
      const total = dispLen(s);
      let acc = 0;
      let lastBreak = 0;
      for (let k = 0; k < chars.length; k++) {
        const u = charUnits(chars[k]);
        if (acc + u > w + 1e-9) break;
        acc += u;
        const nxt = chars[k + 1];
        if (nxt === undefined || /\s/.test(nxt) || isWide(chars[k]) || isWide(nxt)) lastBreak = acc;
      }
      return total - lastBreak;
    };
    const numericCell = (s) => /^[\s\d.,%+\-−–—~～<>≤≥=*†×/()（）[\]]*$/.test(clean(s));
    // 按 Word 的折行切成“词”：汉字（全角字符）一个一个，连在一起的字母、数字、小数点、箭头算一个词（不拆开），
    // 空格单独一个；闭合标点并到前一个词上（不放行首），开括号、开引号并到后一个词上（不放行末）
    const tokensOf = (s) => {
      const raw = clean(s).match(/[^\s\u2E80-\uFFFF\u2014\u2018-\u201F\u2026\u2460-\u27BF]+|\s+|[\s\S]/gu) || [];
      const toks = [];
      let open = '';
      for (const t of raw) {
        if (/^[，。、；：！？）》」』】”’]$/.test(t) && toks.length && !/^\s+$/.test(toks[toks.length - 1])) {
          toks[toks.length - 1] += t;
        } else if (/^[（《「『【“‘]$/.test(t)) {
          open += t;
        } else {
          toks.push(open + t);
          open = '';
        }
      }
      if (open) toks.push(open);
      return toks.map((t) => (/^\s+$/.test(t) ? { space: true, w: 0.5 } : { space: false, w: dispLen(t) }));
    };
    // 给定列宽（半字宽）时一格排几行：逐词往行里放，放不下换行；比列还宽的词只能硬断
    const linesOf = (toks, w) => {
      let lines = 1;
      let cur = 0;
      for (const t of toks) {
        if (t.space) { if (cur > 0) cur += t.w; continue; }
        if (cur + t.w <= w + 1e-9) { cur += t.w; continue; }
        if (cur > 0) { lines++; cur = 0; }
        if (t.w <= w + 1e-9) { cur = t.w; continue; }
        const extra = Math.ceil(t.w / Math.max(w, 1) - 1e-9) - 1;
        lines += extra;
        cur = t.w - extra * w;
      }
      return lines;
    };
    const unit = tableFontPtFor(PROFILE) * 10;   // 半个字宽（twips）
    let pad = 280;                                // 单元格左右边距 120+120，再留一点
    const BOLD = 1.06;                            // 表头加粗，字略宽
    const cols = headers.map((h, i) => {
      const lens = rows.map((r) => dispLen(r[i]));
      return { lens, toks: rows.map((r) => tokensOf(r[i])), body: Math.max(0, ...lens),
               head1: dispLen(h) * BOLD, head2: twoLineLen(h) * BOLD, text: !rows.every((r) => numericCell(r[i])) };
    });
    const sum = (arr) => arr.reduce((a, b) => a + b, 0);
    const twips = (units) => units.map((u) => u * unit + pad);
    // 宽表（≥7 列，一行排不下）：单元格左右边距收窄到 60 twips（0.1 cm），省出的宽度给文字列
    //（因子载荷表 9 列，光边距就占了表宽三成，题项列只剩几个字宽）。字号不缩：市调要求表内小四或五号
    if (colCount >= 7 && sum(cols.map((c) => Math.max(4, c.body, c.head1))) * unit + colCount * pad > tableW) {
      cellSide = 60;
      pad = 160;
    }
    const MIN_TEXT = 8;                           // 文字列最窄 4 个汉字宽
    // wrapHead：允许折两行的表头所在列；其余表头排一行
    const plan = (wrapHead, cap) => cols.map((c, i) => {
      const head = wrapHead.has(i) ? c.head2 : c.head1;
      return c.text && cap !== null ? Math.max(4, head, Math.min(c.body, cap)) : Math.max(4, c.body, head);
    });
    const memo = new Map();
    const lineCount = (r, i, w) => {
      const key = r + ',' + i + ',' + Math.round(w * 100);
      if (!memo.has(key)) memo.set(key, linesOf(cols[i].toks[r], w));
      return memo.get(key);
    };
    const tableLines = (units) => {
      let n = cols.some((c, i) => c.head1 > units[i] + 1e-9) ? 2 : 1;
      for (let r = 0; r < rows.length; r++) n += Math.max(...cols.map((c, i) => lineCount(r, i, units[i])));
      return n;
    };
    let chosen = null;
    let capUsed = null;
    if (sum(twips(plan(new Set(), null))) <= tableW) {
      chosen = plan(new Set(), null);
    } else {
      // 逐个组合试“哪几列的表头折两行”（表头比内容宽的列才有得选；超过 6 列只试全不折、全折两种），
      // 取总行数最少的；一样多时取折行表头少的（“标准/误”这种折法能免则免），再一样取文字列更宽的
      const longest = Math.max(MIN_TEXT, ...cols.filter((c) => c.text).map((c) => c.body));
      const loose = cols.map((c, i) => i).filter((i) => cols[i].head1 > Math.max(4, cols[i].body) + 1e-9);
      const subsets = [];
      if (loose.length <= 6) {
        for (let m = 0; m < (1 << loose.length); m++) subsets.push(new Set(loose.filter((_, k) => m & (1 << k))));
      } else {
        subsets.push(new Set(), new Set(loose));
      }
      const lexLess = (x, y) => {
        for (let k = 0; k < x.length; k++) if (x[k] !== y[k]) return x[k] < y[k];
        return false;
      };
      let best = null;
      for (const wrapHead of subsets) {
        for (let cap = Math.ceil(longest); cap >= MIN_TEXT; cap--) {
          const units = plan(wrapHead, cap);
          if (sum(twips(units)) > tableW) continue;
          const score = [tableLines(units), cols.filter((c, i) => c.head1 > units[i] + 1e-9).length, -cap];
          if (!best || lexLess(score, best.score)) best = { score, units, cap, wrapHead };
          break;
        }
      }
      if (best) {
        chosen = best.units.slice();
        capUsed = best.cap;
        // 统一上限对特别长的列（如“考核指标”）不公平：在文字列之间挪宽度，表格变矮就挪
        // （每列不窄于自己的表头、不宽于自己最长的内容）。比较时先看总行数，一样再看各格行数之和——
        // 一行的高度由最高的那格决定，只看总行数时挪一列很少立刻见效，搜索会卡在原地
        const textIdx = cols.map((c, i) => i).filter((i) => cols[i].text);
        const floorOf = (i) => Math.max(4, best.wrapHead.has(i) ? cols[i].head2 : cols[i].head1);
        const cellLines = (units) => {
          let n = 0;
          for (let r = 0; r < rows.length; r++) cols.forEach((c, i) => { n += lineCount(r, i, units[i]); });
          return n;
        };
        const shape = (units) => [tableLines(units), cellLines(units)];
        for (let guard = 0; guard < 300; guard++) {
          const cur = shape(chosen);
          let moved = false;
          for (const step of [1, 2, 3, 4, 6]) {
            for (const i of textIdx) {
              for (const j of textIdx) {
                if (i === j || chosen[i] - step < floorOf(i) || chosen[j] >= cols[j].body) continue;
                chosen[i] -= step;
                chosen[j] += step;
                if (lexLess(shape(chosen), cur)) { moved = true; break; }
                chosen[i] += step;
                chosen[j] -= step;
              }
              if (moved) break;
            }
            if (moved) break;
          }
          if (!moved) break;
        }
      }
    }
    if (chosen) {
      const units = chosen.slice();
      let room = tableW - sum(twips(units));
      // 富余的宽度先把折了行的表头恢复成一行（差得少的先恢复）
      const wrappedHeads = cols.map((c, i) => i).filter((i) => cols[i].head1 > units[i] + 1e-9)
        .sort((x, y) => (cols[x].head1 - units[x]) - (cols[y].head1 - units[y]));
      for (const i of wrappedHeads) {
        const need = (cols[i].head1 - units[i]) * unit;
        if (need <= room) { units[i] = cols[i].head1; room -= need; }
      }
      const base = twips(units);
      if (capUsed !== null) cols.forEach((c, i) => { if (c.text && c.body > units[i] + 1e-9) wrapCols.add(i); });
      // 剩下的：都排一行时按比例摊给各列（与旧版相同）；有文字列折行时只摊给折行的文字列；
      // 否则摊给表头没折行的列——折行表头的列再放宽，第二行可能只剩一个字（“非标准化系数/B”）
      const headOk = base.map((w, i) => (cols[i].head1 <= units[i] + 1e-9
        || greedyRest(headers[i], units[i] / BOLD) >= 3.9 ? w : 0));
      const wrapGrow = base.map((w, i) => (wrapCols.has(i) ? w : 0));
      const grow = capUsed !== null && sum(wrapGrow) > 0 ? wrapGrow : (sum(headOk) > 0 ? headOk : base);
      colWidths = base.map((w, i) => global.Math.floor(w + room * grow[i] / sum(grow)));
    } else {
      const want = twips(plan(new Set(cols.map((c, i) => i)), MIN_TEXT));
      colWidths = want.map((w) => global.Math.floor(w * tableW / sum(want)));
      cols.forEach((c, i) => { if (c.text) wrapCols.add(i); });
    }
    colWidths[colCount - 1] = tableW - sum(colWidths.slice(0, -1));
    if (colWidths.some((w) => !Number.isFinite(w) || w < 200)) {   // 兜底：算出怪值就退回等宽
      colWidths = Array(colCount).fill(colW);
      colWidths[colCount - 1] = tableW - colW * (colCount - 1);
      wrapCols.clear();
    }
  }

  if (floors) {
    // Spread the remaining room without taking width away from math cells.
    const spare = tableW - floors.reduce((a,b) => a+b, 0);
    const wishes = floors.map((w, i) => Math.max(0, colWidths[i] - w));
    const total = wishes.reduce((a,b) => a+b, 0);
    colWidths = floors.map((w, i) => w + Math.floor(spare * (total ? wishes[i]/total : 1/floors.length)));
    colWidths[colCount-1] += tableW - colWidths.reduce((a,b) => a+b, 0);
  }
  const tableFontPt = PROFILE.table.font_size_pt;
  const headerBold = PROFILE.table.header_bold !== false;
  const topSize = Math.round(PROFILE.table.top_border_pt * 8);
  const headerSize = Math.round(PROFILE.table.header_border_pt * 8);
  const bottomSize = Math.round(PROFILE.table.bottom_border_pt * 8);
  // profile.table.style（市调报告由用户选，别的档案不写 = classic，和原来一样）：
  //   classic 黑色三线表；tint 三线表的线换成主题色、表头铺主题色的浅色；header 表头铺深色主题色配白字、按组（或按行）隔一层浅色底
  // profile.table.accent 主题色（六位十六进制）；group_rows：第一列只在每组第一行写组名（“性别 | 男”“ | 女”）时把组名合并居中、组间加细线
  const T = PROFILE.table || {};
  const tStyle = T.style === 'tint' || T.style === 'header' ? T.style : 'classic';
  const accent = /^#?[0-9A-Fa-f]{6}$/.test(String(T.accent || '')) ? String(T.accent).replace('#', '').toUpperCase() : '000000';
  // profile.table.colors（用户自己搭配的，导出脚本写；黑色三线表不用）：head 表头底色、stripe 隔行底色、line 线条颜色，
  //   head_text / stripe_text 是这两种底色上的字用黑还是白。写了就照它，不再从 accent 推
  const hex6 = (v) => (/^#?[0-9A-Fa-f]{6}$/.test(String(v || '')) ? String(v).replace('#', '').toUpperCase() : null);
  const OWN = tStyle !== 'classic' && T.colors && typeof T.colors === 'object' ? T.colors : {};
  const ownHead = hex6(OWN.head), ownStripe = hex6(OWN.stripe), ownLine = hex6(OWN.line);
  const lineColor = tStyle === 'classic' ? '000000' : (ownLine || accent);
  // profile.table.rich（整份报告带装饰时导出脚本写）：浅色表头那一种表头的颜色再实一点、数据行也隔一层极浅的底色
  const rich = T.rich === true && tStyle === 'tint';
  const headFill = ownHead || (tStyle === 'header' ? accent : (tStyle === 'tint' ? mixHex(accent, 'FFFFFF', rich ? 0.76 : 0.86) : null));
  const headColor = ownHead ? (hex6(OWN.head_text) || '000000') : (tStyle === 'header' ? 'FFFFFF' : '000000');
  const zebraFill = ownStripe || (tStyle === 'header' ? mixHex(accent, 'FFFFFF', 0.93) : (rich ? mixHex(accent, 'FFFFFF', 0.95) : null));
  const zebraColor = ownStripe ? (hex6(OWN.stripe_text) || '000000') : '000000';
  const SEP_T = { style: BorderStyle.SINGLE, size: 2, color: tStyle === 'classic' ? 'BFBFBF' : mixHex(lineColor, 'FFFFFF', 0.55) };
  const THICK_T = tStyle === 'header' ? NONE : { style: BorderStyle.SINGLE, size: topSize, color: lineColor };
  const THIN_T = tStyle === 'header' ? NONE : { style: BorderStyle.SINGLE, size: headerSize, color: lineColor };
  const BOTTOM_T = { style: BorderStyle.SINGLE, size: bottomSize, color: lineColor };

  // auto_widths 的表格：“69 岁”“5 个”这类数字与汉字之间的空格换成不断行空格，“60–69”这类整数范围的
  // 连接号换成不断行连字符（U+2011），不在数字中间、数字与单位之间折行（曾折成“（对照：60–”/“69 岁）”；
  // 实测 Word 不认 U+2060 词连接符，只认 U+2011）
  const keepUnits = !!(PROFILE.table && PROFILE.table.auto_widths);
  const cellOf = (text, w, borders, bold = false, align = AlignmentType.CENTER, extra = {}) => {
    if (keepUnits) {
      text = String(text).replace(/(\d)[ \t]+(?=[一-鿿])/g, '$1 ')
        .replace(/(?<![\d.])(\d+)[–-](?=\d+(?![\d.]))/g, '$1‑');   // 只换整数范围，小数区间不动
    }
    // ⛔ 用 parseInlineWithMath 让 cell 内的 $...$ 行内公式正确渲染为 OMML 数学
    const cellTextStyle = {
      bold,
      font: { eastAsia: PROFILE.fonts.chinese_body, ascii: PROFILE.fonts.latin, hAnsi: PROFILE.fonts.latin },
      size: pt2half(tableFontPt),
      color: extra.color || '000000',
    };
    return new TableCell({
      width: { size: w, type: WidthType.DXA },
      borders,
      shading: { fill: extra.fill || 'FFFFFF', type: ShadingType.CLEAR },
      margins: { top: 80, bottom: 80, left: cellSide, right: cellSide },
      ...(extra.merge ? { verticalMerge: extra.merge, verticalAlign: VerticalAlign.CENTER } : {}),
      children: [new Paragraph({
        alignment: align,
        indent: { firstLine: 0 },
        // profile.table.line_spacing：表内行距（市调要求单倍）；没配时沿用文档默认行距；不在 0~5 倍之间的当没配（11-16 内测前排查 B2）
        ...(typeof (PROFILE.table && PROFILE.table.line_spacing) === 'number' && saneLineMul(PROFILE.table.line_spacing, 0)
          ? { spacing: { line: lineMul(PROFILE.table.line_spacing, tableFontPt), lineRule: LineRuleType.AUTO } } : {}),
        children: extra.merge === VerticalMergeType.CONTINUE ? [] : parseInlineWithMath(String(text), cellTextStyle,
          extra.citeLabel === undefined ? undefined : { citeLabel: extra.citeLabel }),
      })],
    });
  };

  const headerRow = new TableRow({
    tableHeader: true,
    children: headers.map((h, i) =>
      cellOf(h, colWidths[i], { top: THICK_T, bottom: THIN_T, left: NONE, right: NONE }, headerBold,
        AlignmentType.CENTER, { fill: headFill, color: headColor })),
  });

  // 分组：第一列只在每组第一行写组名，下面几行留空（人口统计表“性别 | 男”“ | 女”）
  const blankFirst = (r) => !String(r[0] == null ? '' : r[0]).trim();
  const grouped = !!T.group_rows && colCount > 1 && rows.length > 2 && !blankFirst(rows[0])
    && rows.some((r, ri) => ri > 0 && blankFirst(r));
  let groupNo = -1;
  const groupOf = rows.map((r, ri) => (grouped ? (blankFirst(r) && ri > 0 ? groupNo : ++groupNo) : ri));
  const groupSize = {};
  groupOf.forEach((g) => { groupSize[g] = (groupSize[g] || 0) + 1; });
  const bodyRows = rows.map((row, ri) => {
    const isLast = ri === rows.length - 1;
    const startsGroup = grouped && ri > 0 && groupOf[ri] !== groupOf[ri - 1];
    const fill = zebraFill && groupOf[ri] % 2 === 1 ? zebraFill : null;
    return new TableRow({
      // auto_widths 的表格（市调报告）：一行不拆到两页（曾出现“考核指标”一格的最后一行孤零零排到下一页页首）
      ...(PROFILE.table && PROFILE.table.auto_widths ? { cantSplit: true } : {}),
      children: row.map((cell, i) => {
        let merge;
        if (grouped && i === 0 && groupSize[groupOf[ri]] > 1) {
          merge = blankFirst(row) && ri > 0 ? VerticalMergeType.CONTINUE : VerticalMergeType.RESTART;
        }
        return cellOf(String(cell), colWidths[i], {
          top: startsGroup ? SEP_T : NONE,
          bottom: isLast ? BOTTOM_T : NONE,
          left: NONE,
          right: NONE,
        }, false, wrapCols.has(i) ? AlignmentType.LEFT : AlignmentType.CENTER, {
          fill, merge, color: fill ? zebraColor : undefined,
          // 11-16 B11：这一列的表头和这一行的第一格，单元格里整格是 [1,3] 时认它是不是引用
          citeLabel: String(headers[i] == null ? '' : headers[i]) + ' ' + String(row[0] == null ? '' : row[0]),
        });
      }),
    });
  });

  return new Table({
    width: { size: tableW, type: WidthType.DXA },
    columnWidths: colWidths,
    layout: TableLayoutType.FIXED,  // 固定布局，否则 Word 忽略列宽按内容撑开、双栏下溢出
    rows: [headerRow, ...bodyRows],
  });
}

function blockFormula(latex, label) {
  // label：可选的公式编号字符串（已含括号），如 "(1)" 或 "(2.3)"
  const noBorders = {
    top: NONE, bottom: NONE, left: NONE, right: NONE,
    insideHorizontal: NONE, insideVertical: NONE,
  };
  const mathObj = renderNativeMath(latex, true);
  // 三栏布局：占位 / 居中公式 / 右侧编号
  // 编号列宽度按是否有 label 调整：有则给 1100 twips（约 1.94cm），没有则窄一些
  const labelText = (label || '').trim();
  // 双栏时公式布局表也锁到栏宽；编号列在窄栏里压到 567，防三列挤爆
  const formulaW = colBodyWidthTwips();
  const narrow = formulaW < 6000;
  const rightW = labelText ? (narrow ? 567 : 1100) : (narrow ? 340 : 567);
  const leftW = narrow ? 200 : 567;
  const midW = formulaW - leftW - rightW;
  const bodyFontPt = PROFILE.body.font_size_pt;
  return new Table({
    width: { size: formulaW, type: WidthType.DXA },
    columnWidths: [leftW, midW, rightW],
    layout: TableLayoutType.FIXED,
    borders: noBorders,
    rows: [new TableRow({
      children: [
        new TableCell({
          width: { size: leftW, type: WidthType.DXA }, borders: noBorders,
          verticalAlign: VerticalAlign.CENTER,
          children: [new Paragraph({ indent: { firstLine: 0 }, children: [] })],
        }),
        new TableCell({
          width: { size: midW, type: WidthType.DXA }, borders: noBorders,
          verticalAlign: VerticalAlign.CENTER,
          children: [new Paragraph({
            alignment: AlignmentType.CENTER,
            indent: { firstLine: 0 },
            children: [mathObj],
          })],
        }),
        new TableCell({
          width: { size: rightW, type: WidthType.DXA }, borders: noBorders,
          verticalAlign: VerticalAlign.CENTER,
          children: [new Paragraph({
            alignment: AlignmentType.RIGHT,
            indent: { firstLine: 0 },
            children: labelText
              ? [new TextRun({
                  text: labelText,
                  font: { ascii: PROFILE.fonts.latin, hAnsi: PROFILE.fonts.latin,
                          eastAsia: PROFILE.fonts.chinese_body },
                  size: pt2half(bodyFontPt),
                  color: '000000',
                })]
              : [],
          })],
        }),
      ],
    })],
  });
}

// 插图宽度上限 = 正文宽 × 按高宽比分档的系数。默认四档 0.85/0.70/0.50/0.42；
// 样式可写 image.width_tiers = [[高宽比上限, 系数], ..., [null, 系数]] 覆盖，如市调样式用数模
// plot_utils / fig_include_size 的 0.90/0.80/0.60/0.46——作图脚本按同一张表定画布宽，图里的字才不会被二次缩小。
const DEFAULT_IMAGE_WIDTH_TIERS = [[0.80, 0.85], [1.20, 0.70], [1.60, 0.50], [null, 0.42]];
function imageWidthCoef(ratio) {
  const custom = PROFILE.image && Array.isArray(PROFILE.image.width_tiers) ? PROFILE.image.width_tiers : null;
  const tiers = custom && custom.length ? custom : DEFAULT_IMAGE_WIDTH_TIERS;
  for (const tier of tiers) {
    if (!Array.isArray(tier) || tier.length < 2) continue;
    const coef = Number(tier[1]);
    if (!(coef > 0 && coef <= 1)) continue;
    if (tier[0] === null || ratio <= Number(tier[0])) return coef;
  }
  return DEFAULT_IMAGE_WIDTH_TIERS[DEFAULT_IMAGE_WIDTH_TIERS.length - 1][1];
}

// 按图画的时候的设计宽度排（11-05 L15 包 FE4）：样式 image.honor_canvas_width 为真才开（先只开市调）。作图工具箱按分档定画布，
// 保存时为了放下类别标签只加高、不加宽，高宽比跨档以后按形状分档会把图缩到 46%、9 磅字印出来只剩 5 磅；这时按图里记的 dpi
// 算出画的时候的宽度来排。超页时交付脚本另写一份关掉它的样式重新导出（survey_docx_deliver）
function honorCanvasWidth() {
  return !!(PROFILE.image && PROFILE.image.honor_canvas_width === true);
}

// 正文里给图写的宽度（11-05 L15 包 FE4）：![…](…){width=NN%} 占版心 NN%，夹在 30–100；别的花括号写法不认（按默认宽度排）
function imageWidthPct(attrs) {
  if (!attrs) return 0;
  const m = /^\{\s*(?:[^}]*\s)?width\s*=\s*(\d+(?:\.\d+)?)\s*%/.exec(attrs);
  if (!m) return 0;
  return Math.min(100, Math.max(30, Number(m[1])));
}

// 图片写法里的路径：去掉标题（![a](p "t")）和尖括号
function imageRefOf(raw) {
  const ref = String(raw || '').trim();
  const titled = /^(<[^>]+>|.+?)\s+["'][^"']*["']$/.exec(ref);
  return (titled ? titled[1] : ref).replace(/^<|>$/g, '');
}

// keepWithNext：图下有图题时图片段落与图题同页（曾出现图在页底、图题被挤到下一页页首）
// widthPct：正文里给这张图写的宽度（占版心百分比，没写是 0，见 imageWidthPct）
function imageOf(filepath, workspace, keepWithNext, widthPct) {
  let resolved = path.isAbsolute(filepath) ? filepath : path.join(workspace, filepath);
  if (!fs.existsSync(resolved)) {
    const alt = path.join(workspace, 'figures', path.basename(filepath));
    if (fs.existsSync(alt)) resolved = alt;
    else {
      // Markdown 引用 .png 但只有 .pdf：尝试找同名 PDF 并提示
      const ext0 = path.extname(filepath).toLowerCase();
      if (ext0 === '.png' || ext0 === '.jpg' || ext0 === '.jpeg') {
        const altPdf1 = filepath.replace(/\.(png|jpg|jpeg)$/i, '.pdf');
        const altPdf2 = path.join(workspace, altPdf1);
        const altPdf3 = path.join(workspace, 'figures', path.basename(altPdf1));
        for (const cand of [altPdf2, altPdf3, path.isAbsolute(altPdf1) ? altPdf1 : null]) {
          if (cand && fs.existsSync(cand)) {
            return new Paragraph({
              alignment: AlignmentType.CENTER,
              indent: { firstLine: 0 },
              children: [new TextRun({
                text: '[图片缺失 PNG，仅有 PDF: ' + filepath + ']',
                size: 20, color: '999999',
              })],
            });
          }
        }
      }
      return new Paragraph({
        alignment: AlignmentType.CENTER,
        indent: { firstLine: 0 },
        children: [new TextRun({
          text: '[image missing: ' + filepath + ']',
          size: 20, color: '999999',
        })],
      });
    }
  }
  const ext = path.extname(resolved).toLowerCase().replace('.', '');
  if (!['png', 'jpg', 'jpeg', 'gif', 'bmp'].includes(ext)) {
    // PDF 等不支持的格式：尝试找同名 PNG
    if (ext === 'pdf') {
      const altPng = resolved.replace(/\.pdf$/i, '.png');
      if (fs.existsSync(altPng)) {
        resolved = altPng;
      } else {
        return new Paragraph({
          alignment: AlignmentType.CENTER,
          indent: { firstLine: 0 },
          children: [new TextRun({
            text: '[PDF 图片无法嵌入 Word（需要 PNG）: ' + filepath + ']',
            size: 20, color: '999999',
          })],
        });
      }
    } else {
      return new Paragraph({
        alignment: AlignmentType.CENTER,
        indent: { firstLine: 0 },
        children: [new TextRun({
          text: '[unsupported image: ' + filepath + ']',
          size: 20, color: '999999',
        })],
      });
    }
  }
  try {
    const data = fs.readFileSync(resolved);
    const finalExt = path.extname(resolved).toLowerCase().replace('.', '');
    const imgType = finalExt === 'jpg' ? 'jpg' : finalExt;

    // 自适应尺寸：保持原始宽高比
    // - 小于 maxWidth 的图保持原尺寸（避免放大造成模糊）
    // - 大于 maxWidth 的图按比例缩到 maxWidth
    // - 高图（高 > 高度上限）按比例缩
    // maxWidth=576 px 对应约 15.2 cm（A4 页边距 2.5cm 后正文宽度 16cm）
    // ⛔ 双栏时图宽必须缩到栏宽内（twips→px: ×96/1440=÷15），减 4px 留余量；单栏时栏宽=正文宽，MAX_WIDTH 仍主导，无回归。
    const colMaxPx = global.Math.max(global.Math.floor(colBodyWidthTwips() / 15) - 4, 60);
    const MAX_WIDTH = global.Math.min(576, colMaxPx);
    const MAX_HEIGHT = 720;  // 约 19 cm，竖图防止超出页面
    let imgWidth, imgHeight;
    const dims = readImageDimensions(data, finalExt);
    if (dims && dims.width > 0 && dims.height > 0) {
      const ratio = dims.height / dims.width;
      // ⛔ 按长宽比给"宽度上限"分档，【四档完全对齐 PDF 侧 fig_include_size.py】，
      //    使同一张图在 Word 与 PDF 里占正文宽度一致(此前 Word 横/方图满宽、比 PDF 大 18~43%，已纠正)：
      //      r≤0.80 横图  → 0.85 ；0.80<r≤1.20 近方 → 0.70 ；
      //      1.20<r≤1.60 偏竖 → 0.50 ；r>1.60 瘦高 → 0.42（与 LaTeX \includegraphics 的 width 系数逐档相同）。
      // 样式可用 image.width_tiers 改分档（见 imageWidthCoef）；没配时仍是上面四档。
      const coef = imageWidthCoef(ratio);
      const wLimit = Math.round(MAX_WIDTH * coef);
      // 画的时候的宽度（CSS 像素，96 / 英寸）：图里记了 150 dpi 以上才算（照片多是 72 dpi、老图没有 dpi，照旧分档）
      const designed = dims.dpi >= 150 ? Math.round(dims.width / dims.dpi * 96) : 0;
      const pct = Number(widthPct) || 0;
      if (pct > 0) {
        // 正文里写了宽度：占版心 pct%，再照下面限高（11-05 L15 包 FE4）
        imgWidth = Math.round(MAX_WIDTH * pct / 100);
        imgHeight = Math.round(imgWidth * ratio);
      } else if (honorCanvasWidth() && designed > wLimit * 1.1 && designed <= MAX_WIDTH) {
        // 画的时候比分档宽 10% 以上、又不超过版心：按画的宽度排（字号是设计值）；差不到 10% 的照旧
        imgWidth = designed;
        imgHeight = Math.round(designed * ratio);
      } else if (dims.width > wLimit) {
        // 超过该档宽度上限：按比例缩到 wLimit
        imgWidth = wLimit;
        imgHeight = Math.round(wLimit * ratio);
      } else {
        // 小图：保持原始像素，不放大（避免模糊）
        imgWidth = dims.width;
        imgHeight = dims.height;
      }
      // 高度过大时再按比例缩（兜底，防极端瘦高图仍超页）
      if (imgHeight > MAX_HEIGHT) {
        const k = MAX_HEIGHT / imgHeight;
        imgHeight = MAX_HEIGHT;
        imgWidth = Math.round(imgWidth * k);
      }
    } else {
      // 无法读取尺寸：用一个保守的默认值（不强行 320 高）
      imgWidth = 480;
      imgHeight = 360;
    }

    return new Paragraph({
      alignment: AlignmentType.CENTER,
      indent: { firstLine: 0 },
      // An imported template may use an exact Normal line height. Inline
      // pictures must reserve their own height, not inherit a text-sized line.
      spacing: { before: 120, after: 60, line: 240, lineRule: LineRuleType.AUTO },
      keepNext: !!keepWithNext,
      children: [new ImageRun({
        type: imgType,
        data,
        transformation: { width: imgWidth, height: imgHeight },
        altText: {
          title: path.basename(filepath),
          description: filepath,
          name: path.basename(filepath),
        },
      })],
    });
  } catch (e) {
    return new Paragraph({
      alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: '[image load failed: ' + filepath + ']', color: '999999' })],
    });
  }
}

// 从图片二进制数据读取实际尺寸（PNG/JPEG/GIF/BMP）
function readImageDimensions(buf, ext) {
  if (!buf || buf.length < 24) return null;
  ext = (ext || '').toLowerCase();

  if (ext === 'png' || (buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4E && buf[3] === 0x47)) {
    // PNG: width = bytes 16-19, height = bytes 20-23 (big-endian)
    const width = buf.readUInt32BE(16);
    const height = buf.readUInt32BE(20);
    return { width, height, dpi: pngDpi(buf) };
  }

  if (ext === 'jpg' || ext === 'jpeg' || (buf[0] === 0xFF && buf[1] === 0xD8)) {
    // JPEG: 扫描 SOF0/SOF2 段 (0xFFC0 / 0xFFC2)；路上碰到 JFIF 头就记下分辨率（dpi，11-05 L15 包 FE4）
    let i = 2;
    let jpegDpi = 0;
    while (i < buf.length - 8) {
      if (buf[i] !== 0xFF) { i++; continue; }
      const marker = buf[i + 1];
      if (marker >= 0xC0 && marker <= 0xCF && marker !== 0xC4 && marker !== 0xC8 && marker !== 0xCC) {
        // SOF marker: skip 5 bytes (length + precision), then read height(2) width(2)
        const height = buf.readUInt16BE(i + 5);
        const width = buf.readUInt16BE(i + 7);
        return { width, height, dpi: jpegDpi };
      }
      if (marker === 0xE0 && i + 16 <= buf.length && buf.toString('latin1', i + 4, i + 9) === 'JFIF\u0000') {
        const units = buf[i + 11];
        const density = buf.readUInt16BE(i + 12);
        jpegDpi = units === 1 ? density : units === 2 ? Math.round(density * 2.54) : 0;
      }
      // 跳过这个 segment：长度在 i+2..i+3
      const segLen = buf.readUInt16BE(i + 2);
      i += 2 + segLen;
    }
    return null;
  }

  if (ext === 'gif' || (buf[0] === 0x47 && buf[1] === 0x49 && buf[2] === 0x46)) {
    // GIF: width = bytes 6-7, height = bytes 8-9 (little-endian)
    const width = buf.readUInt16LE(6);
    const height = buf.readUInt16LE(8);
    return { width, height };
  }

  if (ext === 'bmp' || (buf[0] === 0x42 && buf[1] === 0x4D)) {
    // BMP: width = bytes 18-21, height = bytes 22-25 (little-endian)
    const width = buf.readUInt32LE(18);
    const height = buf.readUInt32LE(22);
    return { width, height };
  }

  return null;
}

// PNG 的 pHYs 块（每米多少像素，单位 1 = 米）→ dpi；没有、单位不是米返回 0（11-05 L15 包 FE4）
function pngDpi(buf) {
  let i = 8;
  while (i + 12 <= buf.length) {
    const len = buf.readUInt32BE(i);
    const type = buf.toString('latin1', i + 4, i + 8);
    if (type === 'pHYs' && len >= 9 && i + 17 <= buf.length) {
      return buf[i + 16] === 1 ? Math.round(buf.readUInt32BE(i + 8) * 0.0254) : 0;
    }
    if (type === 'IDAT' || type === 'IEND') return 0;
    i += 12 + len;
  }
  return 0;
}

function refEntry(text) {
  const refFontPt = PROFILE.references.font_size_pt;
  const hangCm = PROFILE.references.hanging_indent_cm;
  const hangTwips = cm2twips(hangCm);
  return new Paragraph({
    indent: { left: hangTwips, hanging: hangTwips, firstLine: 0 },
    // 行距按 profile.references.line_spacing（没写照旧 1.25）：写死 1.25 时老师要求的 1.5 倍行距导不出来（小白实测 10-13）
    spacing: { line: lineMul(saneLineMul(PROFILE.references.line_spacing, 1.25), refFontPt), lineRule: LineRuleType.AUTO },
    children: [new TextRun({
      text: cleanInline(text),
      font: { eastAsia: PROFILE.fonts.chinese_body, ascii: PROFILE.fonts.latin, hAnsi: PROFILE.fonts.latin },
      size: pt2half(refFontPt),
      color: '000000',
    })],
  });
}

// ⛔ 摘要标题（居中、加粗，对标 cumcmthesis.cls：\zihao{4}\bfseries 摘要）
// 段前分页的零高段：分页标记和目录域结束段共用
function pageBreakParagraph(children) {
  return new Paragraph({
    pageBreakBefore: true,
    indent: { firstLine: 0 },
    spacing: { before: 0, after: 0, line: 20, lineRule: LineRuleType.EXACT },
    run: { size: 2 },
    children,
  });
}

// 把目录域的结束段（只放域结束符的空段）换成段前分页的零高段。docx 库内部结构对不上时不动、返回 false，照旧另起分页段。
function breakOnTocEnd(toc) {
  try {
    const content = toc.root.find((c) => c && c.rootKey === 'w:sdtContent');
    const last = content && content.root[content.root.length - 1];
    const runs = last && last.rootKey === 'w:p' ? last.root.filter((c) => c && c.rootKey === 'w:r') : [];
    if (runs.length !== 1) return false;
    content.root[content.root.length - 1] = pageBreakParagraph(runs);
    return true;
  } catch (e) {
    return false;
  }
}

function abstractHeading(text) {
  const labelSizePt = (PROFILE.abstract && PROFILE.abstract.label_size_pt) || 14;
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    indent: { firstLine: 0 },
    spacing: { before: 240, after: 120, line: lineMul(bodyLineMul(), labelSizePt),
               lineRule: LineRuleType.AUTO },
    children: [new TextRun({
      text: cleanInline(text),
      bold: PROFILE.abstract ? !!PROFILE.abstract.label_bold : true,
      font: { ascii: PROFILE.fonts.latin, eastAsia: PROFILE.fonts.chinese_heading,
              hAnsi: PROFILE.fonts.latin },
      size: pt2half(labelSizePt),
      color: '000000',
    })],
  });
}

// 关键词段落（黑体加粗标签 + 正文内容）
function keywordsPara(label, value) {
  const sizePt = (PROFILE.keywords && PROFILE.keywords.label_size_pt) || PROFILE.body.font_size_pt;
  const labelFont = (PROFILE.keywords && PROFILE.keywords.font) || PROFILE.fonts.chinese_heading;
  return new Paragraph({
    indent: { firstLine: firstLineTwips(PROFILE.body.first_line_indent_chars, sizePt) },
    // 关键词段和正文同一套行距：固定值 / 最小值照写，否则按倍数（11-16 内测前排查 B2）
    spacing: { before: 120, after: 120, ...bodyLine(sizePt, PROFILE.body.line_spacing) },
    children: [
      new TextRun({
        text: label,
        bold: PROFILE.keywords ? !!PROFILE.keywords.label_bold : true,
        font: { ascii: PROFILE.fonts.latin, eastAsia: labelFont, hAnsi: PROFILE.fonts.latin },
        size: pt2half(sizePt),
        color: '000000',
      }),
      ...parseInlineWithMath(value).map(node => {
        // 对纯 TextRun 重置字体，避免从 label 继承黑体
        if (node && node.constructor && node.constructor.name === 'TextRun') {
          // 已经是 TextRun，直接返回
          return node;
        }
        return node;
      }),
    ],
  });
}

// ===== 封面（profile.cover，市调报告用；别的档案不写就和原来一样，第一个 H1 排成标题页）=====
// 导出脚本（tools/survey_cover_render.py）把封面整页排成一张 A4 图：题目、届次、组别、关键词、题目下面的说明都排在图里
// （字体随软件带，Word、WPS、PDF 里看到的一样；获奖作品的封面也多是做好整张放进去的），这里只把它铺在首页页眉里、
// 衬在最底层，首页不放页眉文字和页码。第一个 H1 到第一个分页之间的题目和说明已经在图里，正文里不再重复。
// 封面上不写学校、队员、指导教师（大赛要求任何一页都不出现）。
function coverCfg() {
  const c = PROFILE.cover;
  // 图没排出来（文件不在）就按没有封面处理：第一个 H1 照常排成标题页，不留一张空白封面
  return c && typeof c === 'object' && !Array.isArray(c) && c.art && fs.existsSync(String(c.art)) ? c : null;
}

function coverBackground() {
  const c = coverCfg();
  if (!c || !fs.existsSync(c.art)) return null;
  return fullPageArt(c.art);
}

// 内页的页框（profile.page_frame.art，导出脚本 tools/survey_page_deco.py 按主题色画的一张 A4 整页图：边框、角花只画在
// 页边距里，正文区留白）。和封面图同一个办法：放在页眉里、衬在最底层，每一页都有；封面那一页用的是首页页眉，不放。
function pageFrameArt() {
  const f = PROFILE.page_frame;
  return f && typeof f === 'object' && !Array.isArray(f) && f.art && fs.existsSync(String(f.art)) ? String(f.art) : null;
}

// 有页框时页眉文字下面的主题色细线在这里画（profile.header_rule）：导出脚本事后给页眉加线那一步见到页眉里有图就不加
function headerRuleBorder() {
  const r = PROFILE.header_rule;
  if (!r || typeof r !== 'object' || !/^[0-9A-Fa-f]{6}$/.test(String(r.color || ''))) return null;
  const pt = Math.min(Math.max(Number(r.size_pt) || 0.75, 0.25), 3);
  return { style: BorderStyle.SINGLE, size: Math.max(2, Math.round(pt * 8)), space: 4, color: String(r.color).toUpperCase() };
}

// 页码两边的小装饰（profile.footer_deco：dash “— 3 —”、dot “· 3 ·”、diamond “◇ 3 ◇”，主题色）；没有这一项就是原来的黑色页码
function pageNumberRuns() {
  const d = PROFILE.footer_deco;
  const color = d && typeof d === 'object' && /^[0-9A-Fa-f]{6}$/.test(String(d.color || '')) ? String(d.color).toUpperCase() : null;
  if (!color) return [new TextRun({ children: [PageNumber.CURRENT], color: '000000' })];
  const [left, right] = d.style === 'dot' ? ['·  ', '  ·'] : (d.style === 'diamond' ? ['◇  ', '  ◇'] : ['—  ', '  —']);
  return [new TextRun({ children: [left, PageNumber.CURRENT, right], color })];
}

function fullPageArt(art) {
  return new ImageRun({
    type: /\.jpe?g$/i.test(art) ? 'jpg' : 'png',
    data: fs.readFileSync(art),
    // A4 整页：21 cm × 29.7 cm（docx.js 按 96 dpi 像素给尺寸）
    transformation: { width: 794, height: 1123 },
    floating: {
      horizontalPosition: { relative: HorizontalPositionRelativeFrom.PAGE, offset: 0 },
      verticalPosition: { relative: VerticalPositionRelativeFrom.PAGE, offset: 0 },
      behindDocument: true,
      allowOverlap: true,
      wrap: { type: TextWrappingType.NONE },
    },
  });
}

// 封面图里已经排了的说明段落（导出脚本列在 cover.notes，Markdown 原文）：比对时不看空白和加粗记号
function coverNoteKey(s) {
  return String(s).replace(/[\s*_`]/g, '');
}

function coverNoteKeys() {
  const c = coverCfg();
  return new Set((c && Array.isArray(c.notes) ? c.notes : []).map(coverNoteKey));
}

// 题目下面的一行小灰字（profile.title_note，比如市调示例作品的“示例报告 · 数据为电脑模拟 · 仅供参考”）：只在第一个 H1 照常排成
// 题目时排（有封面图时这行字由导出脚本排在图里）；没有这一项的样式和以前一样
function titleNote() {
  const note = typeof PROFILE.title_note === 'string' ? PROFILE.title_note.trim() : '';
  if (!note) return null;
  return new Paragraph({
    indent: { firstLine: 0 },
    alignment: AlignmentType.CENTER,
    spacing: { before: 0, after: 240 },
    children: [new TextRun({
      text: note,
      font: { ascii: PROFILE.fonts.latin, eastAsia: PROFILE.fonts.chinese_body, hAnsi: PROFILE.fonts.latin },
      size: pt2half(9),
      color: '808080',
    })],
  });
}

// 封面页正文只留一个空段落（整页内容都在首页页眉的图里），后面接分页
function coverPlaceholder() {
  return new Paragraph({ spacing: { before: 0, after: 0 }, children: [new TextRun({ text: '', size: 2 })] });
}

// 封面区里只认普通段落（导出脚本已经排进图里）；表格、表题、代码、公式、图片、列表另起一页照常排，不丢内容
function coverBlockStart(lines, i, stripped) {
  if (!stripped) return false;
  return /^```/.test(stripped) || stripped.startsWith('$$') || stripped.startsWith('|')
    || /^!\[[^\]]*\]\(.+?\)(\{[^{}]*\})?\s*$/.test(stripped) || /^([-*+]|\d+[.)])\s+\S/.test(stripped)
    || /^\*{0,2}表\s*\d+(?:[.\-]\d+)?[\s　：:]/.test(stripped) || !!tableCaptionAbove(lines, i, stripped);
}

// 解析并丢弃 YAML frontmatter（已不再渲染封面，但仍要把它从正文剥离避免被误当文本）
function parseFrontmatter(content) {
  const match = content.match(/^---\s*\r?\n([\s\S]*?)\r?\n---\s*\r?\n/);
  if (!match) return { meta: {}, body: content };
  const meta = {};
  for (const line of match[1].split(/\r?\n/)) {
    const m = line.match(/^([\w\-]+)\s*:\s*(.*)$/);
    if (m) {
      let v = m[2].trim();
      if ((v.startsWith('"') && v.endsWith('"')) ||
          (v.startsWith("'") && v.endsWith("'"))) {
        v = v.slice(1, -1);
      }
      meta[m[1]] = v;
    }
  }
  return { meta, body: content.slice(match[0].length) };
}


// Markdown 解析（行级状态机）
function parseMarkdown(content, workspace) {
  // ⛔ 解析并丢弃 frontmatter（封面已不再渲染，但要把它从正文剥离）
  const { body: _fmBody } = parseFrontmatter(content);
  content = _fmBody;
  // ⛔ 剥除 HTML 注释（如 <!-- label: tab:xxx --> 这种 markdown 没有原生 label
  // 由 stats_utils.py / paper-figure SKILL 注入的"软 label"，不应渲染到 Word）
  // 但要保护代码块内的 <!-- 不被误剥。先用占位符保护代码块，再剥注释，再还原。
  const _codeBlockProtect = [];
  content = content.replace(/```[\s\S]*?```/g, (m) => {
    _codeBlockProtect.push(m);
    return `\x00CODEBLK${_codeBlockProtect.length - 1}\x00`;
  });
  // 版式标记先换成占位符，避免被下面的剥注释吃掉（仅 layout_markers 的 profile）
  if (PROFILE.layout_markers) {
    // (?=\r?$)：CRLF 文件行尾带 \r，m 模式的 $ 只认 \n 前，必须先跨过 \r
    content = content.replace(/^[ \t]*<!--\s*pagebreak\s*-->[ \t]*(?=\r?$)/gim, PAGEBREAK_SENTINEL);
    content = content.replace(/^[ \t]*<!--\s*toc\s*-->[ \t]*(?=\r?$)/gim, TOC_SENTINEL);
    content = content.replace(/^[ \t]*<!--\s*summary-sheet\b([^\n]*?)-->[ \t]*(?=\r?$)/gim,
      (_m, attrs) => SHEET_SENTINEL + attrs.trim());
  }
  // 多行 HTML 注释（含 <!-- label: ... -->、<!-- 任意说明 -->）
  // 图表清单（BEGIN/END FIGURE_MANIFEST 注释包住的一节）是给流水线对账的，不是论文内容：连同标题和列表整块去掉
  // （小白实测 10-13：开题报告把清单写进了 PROPOSAL.md，导出的 Word 多出"图表清单（FIGURE_MANIFEST）"一节）
  content = content.replace(/<!--\s*BEGIN FIGURE_MANIFEST\s*-->[\s\S]*?<!--\s*END FIGURE_MANIFEST\s*-->/g, '');
  content = content.replace(/<!--[\s\S]*?-->/g, '');
  // 还原代码块（注释保留在代码块里，因为代码块是文档示例不是真注释）
  content = content.replace(/\x00CODEBLK(\d+)\x00/g, (_m, idx) => _codeBlockProtect[Number(idx)]);

  const lines = content.split(/\r?\n/);
  const elements = [];
  const bodyBuffer = [];
  let inCode = false;
  let codeBuffer = [];
  let inTable = false;
  let tableLines = [];
  let inReferences = false;
  // 摘要状态：在 ## 摘要 / ## Abstract 后置 true，下一个二级标题或 H1 重置
  let inAbstract = false;
  // 第一个 H1 用 title 样式（替代封面）
  let firstH1Seen = false;
  // profile.cover：第一个 H1 是封面，到第一个分页（或下一个标题、目录）为止的段落是封面上的小字，
  // 导出脚本已经把题目和这些字（cover.notes）排进封面图里，这里不再排
  let onCover = false;
  function closeCover(withBreak) {
    if (!onCover) return;
    onCover = false;
    if (withBreak) elements.push(pageBreakParagraph([]));
  }
  // 表注锚点：最近一个表格、图题或表注段落；紧跟其后的“注：”段落按表注排（profile.note）
  let noteAnchor = null;

  function flushBody() {
    if (bodyBuffer.length === 0) return;
    const text = bodyBuffer.join(' ');
    if (onCover) {
      // 封面图里排了的说明不再排；别的段落说明封面到此为止，分页后照常排，不丢内容
      if (coverNoteKeys().has(coverNoteKey(text))) {
        bodyBuffer.length = 0;
        return;
      }
      closeCover(true);
    }
    // ⛔ 关键词识别：**关键词**：内容 / **Keywords**: content / 关键词：内容
    const kwMatch = text.match(
      /^\*{0,2}(\u5173\u952E\u8BCD|\u5173\u952E\u5B57|Key\s*words|Keywords)\*{0,2}\s*[：:]\s*(.+)$/i
    );
    if (kwMatch) {
      const labelRaw = kwMatch[1];
      const value = kwMatch[2];
      // 标签统一为「关键词」/「Keywords」+ 中文冒号 / 半角冒号
      const isCn = /[\u4E00-\u9FA5]/.test(labelRaw);
      const labelOut = isCn ? '\u5173\u952E\u8BCD\uFF1A' : 'Keywords: ';
      elements.push(keywordsPara(labelOut, value));
      bodyBuffer.length = 0;
      return;
    }
    if (inReferences && /^\[\d+\]/.test(text)) {
      elements.push(refEntry(text));
      bodyBuffer.length = 0;
      return;
    }
    // ⛔ 摘要内自动分段：AI 写 markdown 时可能把"针对问题一... 针对问题二..."写在同一段
    // 不分行（违反每个子问题独立成段规范）。在摘要区内（inAbstract=true）扫描
    // "。针对问题X，" / ". For problem X," 模式，自动切成独立段输出。
    // ⛔ 严格限定 inAbstract 内才生效，正文里"针对问题 X 的方法..."这种句子不受影响。
    if (inAbstract) {
      // lookbehind 在句号后 + lookahead 找"针对问题/For problem"开头
      const segments = text.split(
        /(?<=[。.！!？?])\s*(?=(?:针对问题|For\s+problem|For\s+sub-problem)[\u4E00-\u9FA5A-Za-z0-9])/i
      );
      if (segments.length > 1) {
        for (const seg of segments) {
          const t = seg.trim();
          if (t) elements.push(abstractBodyPara(t));  // 摘要正文支持 **加粗**
        }
        bodyBuffer.length = 0;
        return;
      }
    }
    // 表注、图注：紧跟表格或图题、以“注：”“资料来源：”等开头的段落（profile.note 存在时）
    // 用小一号字、不缩进、贴着表格排，不当成正文段落（曾与正文同字号、首行缩进，像正文里冒出一句话）
    if (PROFILE.note && noteAnchor && elements[elements.length - 1] === noteAnchor
        && /^(?:注|资料来源|数据来源|说明)\s*\d*\s*[：:]/.test(text)) {
      elements.push(notePara(text));
      noteAnchor = elements[elements.length - 1];
      bodyBuffer.length = 0;
      return;
    }
    // 摘要正文（未按问题分段的单段）→ 加粗解析；普通正文 → bodyPara（不加粗）
    const afterTablePt = elements[elements.length - 1] instanceof Table && PROFILE.table
      ? Number(PROFILE.table.space_after_pt) || 0 : 0;
    elements.push(inAbstract ? abstractBodyPara(text) : bodyPara(text, Math.round(afterTablePt * 20)));
    bodyBuffer.length = 0;
  }

  function flushTable() {
    if (tableLines.length === 0) { inTable = false; return; }
    const rows = [];
    for (const tl of tableLines) {
      // \| 是单元格里的竖线，不是分列（cleanInline 再还原成 |）
      const protectedTokens = [];
      const cells = tl.trim().replace(/^\||(?<!\\)\|$/g, '')
        .replace(/\$[^$\n]+\$|\\\(.*?\\\)|\x60[^\x60]*\x60/g, token =>
          '\x00' + (protectedTokens.push(token) - 1) + '\x00')
        .split(/(?<!\\)\|/)
        .map(c => c.trim().replace(/\x00(\d+)\x00/g, (_,i) => protectedTokens[i]));
      if (cells.every(c => /^[-:]+$/.test(c))) continue;
      rows.push(cells);
    }
    if (rows.length >= 2) {
      const headers = rows[0];
      const dataRows = rows.slice(1);
      let maxCols = headers.length;
      for (const r of dataRows) {
        if (r.length > maxCols) maxCols = r.length;
      }
      const paddedHeaders = headers.concat(Array(maxCols - headers.length).fill(''));
      const paddedData = dataRows.map(r => r.concat(Array(maxCols - r.length).fill('')));
      elements.push(...tableSections(paddedHeaders, paddedData));
      noteAnchor = elements[elements.length - 1];
    }
    tableLines = [];
    inTable = false;
  }

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const stripped = line.trim();

    if (!inCode && line.startsWith(SHEET_SENTINEL)) {
      flushBody();
      if (inTable) flushTable();
      if (PROFILE.summary_sheet) {
        _summarySheet = parseMarkerAttrs(line.slice(SHEET_SENTINEL.length));
        elements.push(summarySheetHeader(_summarySheet));
      }
      continue;
    }

    if (!inCode && (line === PAGEBREAK_SENTINEL || line === TOC_SENTINEL)) {
      flushBody();
      if (inTable) flushTable();
      if (onCover) {
        closeCover(line === TOC_SENTINEL);
      }
      if (line === PAGEBREAK_SENTINEL) {
        // 分页用“段前分页”的零高空段，不用单独一段的分页符：上一页正好写满时，分页符所在的那一段
        // 会被挤到下一页、再分一次页，凭空多出一张白页（市调演示报告的第 3 页曾整页空白）。
        elements.push(pageBreakParagraph([]));
      } else {
        const tocCfg = PROFILE.toc || {};
        elements.push(abstractHeading(tocCfg.title || '目录'));  // 目录（与"摘要"同款标题样式）
        const toc = new TableOfContents(tocCfg.title || '目录', {
          hyperlink: true,
          headingStyleRange: tocCfg.heading_range || '2-3',
        });
        // 目录后紧跟分页时，段前分页直接放在目录域的结束段上，不再另起一段：目录正好写满一页时，
        // 结束段（空段）被挤到下一页、分页段再分一次页，同样多出一张白页（市调演示报告第 6 页，Word 实测）。
        let k = i + 1;
        while (k < lines.length && !lines[k].trim()) k++;
        if (k < lines.length && lines[k] === PAGEBREAK_SENTINEL && breakOnTocEnd(toc)) i = k;
        elements.push(toc);
      }
      continue;
    }

    if (onCover && !inCode && coverBlockStart(lines, i, stripped)) {
      flushBody();
      closeCover(true);
    }

    // 表题：**表N  标题** 单独一行（仅 profile.caption.detect_table_caption），居中置于表上
    if (!inCode && PROFILE.caption && PROFILE.caption.detect_table_caption
        && /^\*{0,2}表\s*\d+(?:[.\-]\d+)?[\s　：:]/.test(stripped)) {
      flushBody();
      if (inTable) flushTable();
      elements.push(captionParagraph(stripped.replace(/^\*\*|\*\*$/g, ''), true));
      continue;
    }
    // 别的档案：表格上方单独一行、不像句子的表题，同样居中置于表上（见 tableCaptionAbove）
    const tableCap = !inCode ? tableCaptionAbove(lines, i, stripped) : null;
    if (tableCap) {
      flushBody();
      if (inTable) flushTable();
      elements.push(captionParagraph(tableCap, true));
      continue;
    }

    if (/^```/.test(stripped)) {
      if (inCode) {
        flushBody();
        // ⛔ 每行一个 paragraph：用单 TextRun 时 docx 不会把 \n 渲染成换行
        // 给段落加浅灰底色 (F5F5F5) 以视觉上分块
        const codeFontPt = PROFILE.code_block ? PROFILE.code_block.font_size_pt : 9;
        const codeBg = (PROFILE.code_block && PROFILE.code_block.background_color) || 'F5F5F5';
        for (const codeLine of codeBuffer) {
          // 保留原始缩进：把 tab 转 4 空格
          const expanded = codeLine.replace(/\t/g, '    ');
          elements.push(new Paragraph({
            indent: { firstLine: 0, left: 240 },
            spacing: { line: lineMul(1.0, codeFontPt), lineRule: LineRuleType.AUTO,
                       before: 0, after: 0 },
            shading: { type: ShadingType.CLEAR, color: 'auto', fill: codeBg },
            children: [new TextRun({
              text: expanded || ' ',  // 空行也要占一行
              font: { ascii: 'Consolas', hAnsi: 'Consolas', eastAsia: 'Consolas' },
              size: pt2half(codeFontPt),
              color: '000000',
            })],
          }));
        }
        codeBuffer = [];
        inCode = false;
      } else {
        flushBody();
        if (inTable) flushTable();
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      codeBuffer.push(line);
      continue;
    }

    if (stripped.startsWith('$$')) {
      flushBody();
      // 单行：$$...$$ [可选编号，形态不限]
      // ⛔⛔ 尾巴用 (.*)$ 兜住而【不限定编号形态】：旧版写死 /\(\d+(?:\.\d+)?\)/，
      //    遇到 `$$x=y$$ (4′)` 整个 single 判空 → 落进下面的多行模式 →
      //    i++ 跳过本行、从下一行开始收集 → 【吞后文】（不只是编号丢失）。
      //    这是与多行闭合行同源的第三条吞后文路径，一并按"多认不少认"修。
      const single = stripped.match(/^\$\$(.+?)\$\$\s*(.*)$/);
      if (single) {
        let _slatex = single[1].trim();
        let _slabel = extractTailLabel(single[2]);
        // ⛔ 单行公式同样支持内嵌 \tag{...} 提取 (跟下面多行块一致)
        if (!_slabel) {
          const _stagMatch = _slatex.match(/\\tag\{([^}]+)\}/);
          if (_stagMatch) _slabel = '(' + _stagMatch[1] + ')';
        }
        // 编号已提出来交给 blockFormula 右对齐显示，LaTeX 里的 \tag 必须删掉，
        // 否则 temml 会把它再渲染一次（右侧出现两个编号）
        if (_slabel) _slatex = _slatex.replace(/\\tag\{[^}]*\}/, '').trim();
        elements.push(blockFormula(_slatex, _slabel));
        continue;
      }
      // 多行模式：当前行只能是 "$$"（开块标记），从下一行收集 LaTeX
      // 直到遇到结束行：trim 后形如 "$$"、"$$ (1)"、或末尾带 "$$"（如 "x = 0$$"）
      const buf = [];
      let blockLabel = '';
      // ⛔ 闭合判据与编号提取都走模块级 isBlockEndLine / extractTailLabel
      //   （见文件顶部注释：为什么必须"以 $$ 开头即认闭合"而不能枚举编号形态）
      const blockStartLine = i;   // 记开块行号，供"缺闭合 $$"报错定位
      i++;  // 跳过开块标记 "$$"
      while (i < lines.length && !isBlockEndLine(lines[i])) {
        buf.push(lines[i]);
        i++;
      }
      if (i < lines.length) {
        const endLine = lines[i].trim();
        // ⛔ 编号提取与闭合判定【解耦】：闭合已由 isBlockEndLine 认定，这里只负责
        //    尽力把编号捞出来。捞不到就丢弃尾巴，⛔ 绝不因此把该行判成非闭合。
        if (endLine === '$$') {
          // 纯结束标记，不做处理
        } else if (endLine.startsWith('$$')) {
          blockLabel = extractTailLabel(endLine.slice(2));
        } else if (endLine.endsWith('$$')) {
          // 内容行带末尾 $$：剥掉 $$ 加进 buf
          buf.push(endLine.replace(/\$\$$/, ''));
        }
      } else {
        // ⛔ 走到文件尾还没遇到闭合行 = 块级公式【漏写了结尾 $$】。
        //   此时 buf 里装的是从开块到文件尾的全部内容（正文、图片引用都在里面），
        //   直接当公式渲染就是另一种形态的"吞后文"。⛔ 必须显式报出来，
        //   ⛔ 不要静默渲染 —— 静默是旧版行为，用户只会看到"后半篇论文不见了"。
        console.error('⛔ 块级公式缺少结尾 $$（从第 ' + (blockStartLine + 1) +
                      ' 行的 $$ 开始一直到文件尾都被当成公式内容）。' +
                      '后续正文与图片引用会全部丢失 —— 请补上独占一行的闭合 $$。');
      }
      let latex = buf.join('\n').trim();
      // 如果 LaTeX 内嵌 \tag{...}，提取出来作为编号
      if (!blockLabel) {
        const tagMatch = latex.match(/\\tag\{([^}]+)\}/);
        if (tagMatch) {
          blockLabel = '(' + tagMatch[1] + ')';
          latex = latex.replace(/\\tag\{[^}]+\}/, '').trim();
        }
      }
      if (latex) elements.push(blockFormula(latex, blockLabel));
      continue;
    }

    if (stripped.startsWith('|')) {
      flushBody();
      if (!inTable) { inTable = true; tableLines = []; }
      tableLines.push(stripped);
      continue;
    } else if (inTable) {
      flushTable();
    }

    if (!stripped) {
      flushBody();
      continue;
    }

    if (/^[-*_]{3,}$/.test(stripped)) {
      flushBody();
      continue;
    }

    const hMatch = stripped.match(/^(#{1,6})\s*(.+)$/);
    if (hMatch) {
      flushBody();
      closeCover(true);
      const level = hMatch[1].length;
      const text = hMatch[2].trim();
      const norm = text.replace(/\s/g, '').toLowerCase();
      const isReferences = norm.indexOf('references') >= 0 || norm.indexOf('\u53C2\u8003\u6587\u732E') >= 0;
      // ⛔ 摘要识别：## 摘要 / ## Abstract / ## Summary（仅 level 2）
      const isAbstract = level === 2 && (
        norm === '\u6458\u8981' ||           // 摘要
        norm === 'abstract' ||
        norm === 'summary' ||                // MCM/ICM 惯例
        norm === 'summarysheet' ||           // MCM 'Summary Sheet' (space-stripped lowercase)
        norm.startsWith('\u6458\u8981(') ||  // 摘要(中文)
        norm.startsWith('\u6458\u8981\uff08')
      );
      if (level <= 2 && isReferences) {
        inReferences = true;
        inAbstract = false;
      } else if (level <= 2) {
        inReferences = false;
      }
      if (isAbstract) {
        // 用居中加粗的摘要标题样式；美赛表头已写 "Summary Sheet" 时按 profile.summary_sheet.abstract_heading 改名（与 PDF 版一致）
        const sheetCfg = PROFILE.summary_sheet || {};
        elements.push(abstractHeading(_summarySheet && sheetCfg.abstract_heading ? sheetCfg.abstract_heading : text));
        inAbstract = true;
        continue;
      }
      // 离开摘要区：遇到任何非摘要的 H1/H2 标题
      if (level <= 2) {
        inAbstract = false;
      }
      if (level === 1) {
        const isFirst = !firstH1Seen;
        firstH1Seen = true;
        if (isFirst && coverCfg()) {
          elements.push(coverPlaceholder());
          onCover = true;
        } else {
          elements.push(h1(text, isFirst));
          const note = isFirst ? titleNote() : null;
          if (note) elements.push(note);
        }
      }
      else if (level === 2) {
        // "参考文献"等名称字号（profile.references.label_size_pt，如市调要求黑体四号）；仍是二级标题以便进目录
        const refLabelPt = isReferences && PROFILE.references && PROFILE.references.label_size_pt;
        elements.push(refLabelPt ? h2(text, refLabelPt) : h2(text));
      }
      else if (level === 3) elements.push(h3(text));
      else elements.push(h4(text));
      continue;
    }

    // 后面可以跟一段花括号（{width=90%}，11-05 L15 包 FE4）：以前整行要以“)”结尾，带花括号的图认不出、变成一行字；
    // 路径里有括号、带标题（![a](p "t")）的照常认
    const imgMatch = stripped.match(/^!\[([^\]]*)\]\((.+?)\)(\{[^{}]*\})?\s*$/);
    if (imgMatch) {
      flushBody();
      let alt = imgMatch[1];
      const ipath = imageRefOf(imgMatch[2]);
      const widthPct = imageWidthPct(imgMatch[3]);
      const capLine = captionLineAfter(lines, i, alt);
      if (capLine) {          // 图片下面单独一行的图题：用它作图题，这一行不再当正文
        alt = capLine.text;
        i = capLine.index;
      }
      elements.push(imageOf(ipath, workspace, !!(alt && alt.trim()), widthPct));
      if (alt && alt.trim() && PROFILE.caption) {
        elements.push(captionParagraph(alt));
        noteAnchor = elements[elements.length - 1];
      } else if (alt && alt.trim()) {
        elements.push(new Paragraph({
          alignment: AlignmentType.CENTER,
          indent: { firstLine: 0 },
          spacing: { before: 60, after: 120 },
          children: [new TextRun({
            text: cleanInline(alt),
            font: { eastAsia: 'SimSun' }, size: 21, bold: true,
            color: '000000',
          })],
        }));
      }
      continue;
    }

    const listMatch = stripped.match(/^([-*+]|\d+[.)])\s+(.+)$/);
    if (listMatch) {
      flushBody();
      const itemText = listMatch[2];
      const prefix = /\d/.test(listMatch[1]) ? listMatch[1] + ' ' : '\u2022 ';
      elements.push(new Paragraph({
        indent: { left: 480, firstLine: 0 },
        spacing: { line: 360, lineRule: LineRuleType.AUTO },
        children: [
          new TextRun({ text: prefix, color: '000000' }),
          ...parseInlineWithMath(itemText),
        ],
      }));
      continue;
    }

    bodyBuffer.push(stripped);
  }

  flushBody();
  if (inCode && codeBuffer.length) {
    // 同步主流程：每行一段，浅灰底色
    const codeFontPt = PROFILE.code_block ? PROFILE.code_block.font_size_pt : 9;
    const codeBg = (PROFILE.code_block && PROFILE.code_block.background_color) || 'F5F5F5';
    for (const codeLine of codeBuffer) {
      const expanded = codeLine.replace(/\t/g, '    ');
      elements.push(new Paragraph({
        indent: { firstLine: 0, left: 240 },
        spacing: { line: lineMul(1.0, codeFontPt), lineRule: LineRuleType.AUTO,
                   before: 0, after: 0 },
        shading: { type: ShadingType.CLEAR, color: 'auto', fill: codeBg },
        children: [new TextRun({
          text: expanded || ' ',
          font: { ascii: 'Consolas', hAnsi: 'Consolas', eastAsia: 'Consolas' },
          size: pt2half(codeFontPt),
          color: '000000',
        })],
      }));
    }
  }
  if (inTable) flushTable();
  closeCover(false);

  return elements;
}

// 美赛队号：项目设置里填了的（后台 identity_info.mcm_profile 写进 summary_sheet.control_number）优先，没填（样式档案里还是
// 占位 0000000）才用摘要页标记里的 control=，都没有写占位（L7 X13：以前标记里写了 control= 就先认它，改了项目设置也不起作用）
function controlNumber(values) {
  const set = String((PROFILE.summary_sheet && PROFILE.summary_sheet.control_number) || '').trim();
  if (set && !/^0+$/.test(set)) return set;
  return (values && values.control) || set || '0000000';
}

// 页眉文字：{PAGE} → 当前页码域、{PAGES} → 总页数域（Word 排版时自动算）；{CONTROL} → 队号（controlNumber）
function headerFieldChildren(text) {
  const control = controlNumber(_summarySheet);
  const problem = (_summarySheet && _summarySheet.problem) || '?';
  return String(text).replace(/\{PROBLEM\}/g, problem).replace(/\{CONTROL\}/g, control).split(/(\{PAGE\}|\{PAGES\})/).filter((part) => part !== '').map((part) => (
    part === '{PAGE}' ? PageNumber.CURRENT : (part === '{PAGES}' ? PageNumber.TOTAL_PAGES : part)));
}

// <!-- summary-sheet problem=B control=1234567 year=2027 --> 的属性（值可加引号）
function parseMarkerAttrs(text) {
  const values = {};
  const re = /(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)'|(\S+))/g;
  let m;
  while ((m = re.exec(String(text))) !== null) {
    values[m[1].toLowerCase()] = (m[2] !== undefined ? m[2] : (m[3] !== undefined ? m[3] : m[4])).trim();
  }
  if (values.problem) values.problem = values.problem.toUpperCase();
  return values;
}

// 美赛摘要页顶部的官方表头（对标 COMAP 的 MCM-ICM_Summary 模板和 mcmthesis.cls 的 \makesheet）：
// Problem Chosen | <年份> MCM/ICM Summary Sheet | Team Control Number，下面一条横线。年份缺省取当年（同 LaTeX 版）。
function summarySheetHeader(values) {
  const cfg = PROFILE.summary_sheet || {};
  const year = values.year || String(new Date().getFullYear());
  const tableW = colBodyWidthTwips();
  const colW = global.Math.floor(tableW / 3);
  const widths = [colW, tableW - 2 * colW, colW];
  const labelPt = cfg.label_size_pt || 12;
  const valuePt = cfg.value_size_pt || 20;
  const para = (text, sizePt, after) => new Paragraph({
    alignment: AlignmentType.CENTER,
    indent: { firstLine: 0 },
    spacing: { before: 0, after: after || 0 },
    children: [new TextRun({
      text: String(text),
      bold: true,
      size: pt2half(sizePt),
      color: '000000',
      font: { eastAsia: PROFILE.fonts.chinese_body, ascii: PROFILE.fonts.latin, hAnsi: PROFILE.fonts.latin },
    })],
  });
  const RULE = { style: BorderStyle.SINGLE, size: 8, color: '000000' };
  const cell = (paragraphs, w) => new TableCell({
    width: { size: w, type: WidthType.DXA },
    borders: { top: NONE, left: NONE, right: NONE, bottom: RULE },
    margins: { top: 40, bottom: 120, left: 80, right: 80 },
    children: paragraphs,
  });
  const middle = (cfg.middle_lines || ['{YEAR}', 'MCM/ICM', 'Summary Sheet'])
    .map((text) => para(String(text).replace(/\{YEAR\}/g, year), labelPt));
  return new Table({
    width: { size: tableW, type: WidthType.DXA },
    columnWidths: widths,
    layout: TableLayoutType.FIXED,
    rows: [new TableRow({ children: [
      cell([para(cfg.left_label || 'Problem Chosen', labelPt, 60), para(values.problem || '?', valuePt)], widths[0]),
      cell(middle, widths[1]),
      cell([para(cfg.right_label || 'Team Control Number', labelPt, 60),
        para(controlNumber(values), valuePt)], widths[2]),
    ] })],
  });
}

function pageHeader(withCoverArt) {
  // 封面图放在首页页眉里、衬在最底层（和 Word 水印同一个办法）；首页的演示标注等字都排在图里，页眉不再写字
  const hasText = !withCoverArt && typeof PROFILE.header_text === 'string' && PROFILE.header_text;
  const frame = withCoverArt ? null : pageFrameArt();
  const bg = withCoverArt ? coverBackground() : (frame ? fullPageArt(frame) : null);
  const rule = frame && hasText ? headerRuleBorder() : null;
  return new Header({
    children: [new Paragraph({
      alignment: headerAlignment(),
      indent: { firstLine: 0 },
      ...(rule ? { border: { bottom: rule } } : {}),
      children: [
        ...(bg ? [bg] : []),
        ...(hasText ? [new TextRun({
          children: headerFieldChildren(PROFILE.header_text),
          size: PROFILE.header_size_pt ? pt2half(PROFILE.header_size_pt) : 18,
          color: PROFILE.header_color || '7F7F7F',
        })] : []),
      ],
    })],
  });
}

function headerAlignment() {
  const align = String(PROFILE.header_align || 'center').toLowerCase();
  if (align === 'left') return AlignmentType.LEFT;
  if (align === 'right') return AlignmentType.RIGHT;
  return AlignmentType.CENTER;
}

// 主入口
async function main() {
  const args = parseArgs();
  const sourcePath = path.resolve(args.source);
  const outputPath = path.resolve(args.output);
  const workspace = path.resolve(args.workspace);

  if (!fs.existsSync(sourcePath)) {
    console.error('Source file not found: ' + sourcePath);
    process.exit(1);
  }

  // 加载样式 profile（如果指定）
  if (args.profile) {
    loadProfile(path.resolve(args.profile));
  }

  const buf = fs.readFileSync(sourcePath);
  let content;
  // Buffer.toString('utf8') never rejects invalid bytes; it silently inserts
  // replacement glyphs. Use fatal decoding, BOM first, no Latin-1 catch-all.
  const bom16 = buf[0] === 0xff && buf[1] === 0xfe ? 'utf-16le'
    : buf[0] === 0xfe && buf[1] === 0xff ? 'utf-16be' : null;
  const encodings = bom16 ? [bom16] : buf.subarray(0, 3).equals(Buffer.from([0xef, 0xbb, 0xbf]))
    ? ['utf-8'] : ['utf-8', 'gb18030'];
  for (const enc of encodings) {
    try {
      content = new TextDecoder(enc, { fatal: true }).decode(buf);
      break;
    } catch (e) {
      continue;
    }
  }
  if (!content || /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffd]/.test(content)) {
    console.error('无法安全解码源文件，请另存为 UTF-8；未生成乱码 Word');
    process.exit(2);
  }

  _chapter = 0;
  const elements = parseMarkdown(content, workspace);

  const meta = PROFILE.metadata || {};
  const doc = new Document({
    // 市调等盲评场景在 profile.metadata 里把作者置空，避免 Word 属性泄露信息；没写时也留空
    //（原默认 'MH Agent'，用户的 Word 文件属性里就写着软件名；2026-10-16 用户：“确保用户生成的也不能出现”）
    creator: typeof meta.creator === 'string' ? meta.creator : '',
    title: typeof meta.title === 'string' ? meta.title : path.basename(sourcePath, path.extname(sourcePath)),
    ...(PROFILE.layout_markers ? { features: { updateFields: true } } : {}),
    styles: {
      default: {
        document: {
          run: {
            font: {
              ascii: PROFILE.fonts.latin,
              hAnsi: PROFILE.fonts.latin,
              eastAsia: PROFILE.fonts.chinese_body,
            },
            size: pt2half(PROFILE.body.font_size_pt),
            color: '000000',
          },
          paragraph: {
            spacing: {
              // 文档默认段落按正文的倍数行距：正文的固定值 / 最小值只写在正文段落上——公式、表格、图题这些没写行距的段落
              // 跟着文档默认走，固定值会把公式上下截掉（11-16 内测前排查 B2）
              line: lineMul(bodyLineMul(), PROFILE.body.font_size_pt),
              lineRule: LineRuleType.AUTO,
            },
            indent: {
              firstLine: firstLineTwips(PROFILE.body.first_line_indent_chars, PROFILE.body.font_size_pt),
            },
          },
        },
        heading1: { run: { color: '000000' } },
        heading2: { run: { color: '000000' } },
        heading3: { run: { color: '000000' } },
        heading4: { run: { color: '000000' } },
        heading5: { run: { color: '000000' } },
        heading6: { run: { color: '000000' } },
      },
    },
    sections: [{
      properties: {
        ...(coverCfg() ? { titlePage: true } : {}),
        page: {
          size: { width: PAGE_W, height: PAGE_H },
          margin: {
            top: cm2twips(PROFILE.page.margin_top_cm),
            right: cm2twips(PROFILE.page.margin_right_cm),
            bottom: cm2twips(PROFILE.page.margin_bottom_cm),
            left: cm2twips(PROFILE.page.margin_left_cm),
          },
        },
        // 双栏（期刊）：profile.page.columns>=2 时整篇正文分栏
        ...(columnCount() >= 2 ? {
          column: {
            count: columnCount(),
            space: cm2twips(PROFILE.page.column_spacing_cm != null ? PROFILE.page.column_spacing_cm : 0.6),
            equalWidth: true,
          },
        } : {}),
      },
      // 需要逐页标注时（美赛队号、市调有主题时的报告短标题……），profile.header_text 写进每页页眉
      // 美赛要求每页顶部写队号和页码：header_text 里的 {PAGE}/{PAGES} 换成当前页码、总页数域；
      // header_size_pt / header_color / header_align 可调，缺省仍是居中、灰色、9 pt
      ...((typeof PROFILE.header_text === 'string' && PROFILE.header_text) || coverCfg() || pageFrameArt() ? {
        headers: {
          ...((typeof PROFILE.header_text === 'string' && PROFILE.header_text) || pageFrameArt() ? { default: pageHeader(false) } : {}),
          ...(coverCfg() ? { first: pageHeader(true) } : {}),
        },
      } : {}),
      // 页码已写在页眉里时（profile.footer_page_number=false，如美赛），页脚不再重复
      ...(PROFILE.footer_page_number === false ? {} : {
        footers: {
          default: new Footer({
            children: [new Paragraph({
              alignment: AlignmentType.CENTER,
              indent: { firstLine: 0 },
              children: pageNumberRuns(),
            })],
          }),
          ...(coverCfg() ? { first: new Footer({ children: [new Paragraph({ indent: { firstLine: 0 }, children: [] })] }) } : {}),
        },
      }),
      children: elements,
    }],
  });

  const buffer = await Packer.toBuffer(doc);
  fs.mkdirSync(path.dirname(outputPath), { recursive: true });
  const staged = path.join(path.dirname(outputPath), '.docx-' + require('node:crypto').randomUUID() + '.tmp');
  try {
    fs.writeFileSync(staged, buffer, { flag: 'wx' });
    fs.renameSync(staged, outputPath);
  } finally {
    if (fs.existsSync(staged)) fs.unlinkSync(staged);
  }
  console.log('OK: DOCX exported: ' + outputPath + ' (' + buffer.length + ' bytes)');
}

// ===== 判据自测：node md_to_docx.js --self-test =====
// ⛔ 改动 isBlockEndLine / extractTailLabel 后必跑，防判据退化。
//    这两个函数一退化就是【吞后文】级事故（后半篇论文与图片全丢），
//    而 $$ 总数照样是偶数，偶数校验查不出来 —— 只有这里能守住。
function selfTest() {
  let fail = 0;
  // ⛔ 手工 padEnd 对齐，⛔ 不要用 '%-40s' —— Node 的 console.log 只认
  //   %s/%d/%i/%f/%j/%o/%O/%c/%%，printf 那套左对齐宽度它不支持，
  //   写了会原样打出 "%-40s" 并让后面的参数全部错位。
  const eq = (name, got, want) => {
    const ok = got === want;
    if (!ok) fail++;
    console.log('  ' + (ok ? '✅' : '⛔') + ' ' + String(name).padEnd(34) +
                ' got=' + JSON.stringify(got) + ' want=' + JSON.stringify(want));
  };

  console.log('=== isBlockEndLine：该认作闭合的（漏一个就吞后文）===');
  [
    ['$$', '纯闭合'],
    ['$$ (1)', '半角数字'],
    ['$$ (8′)', '撇号编号（真实事故形态）'],
    ['$$ （5）', '全角括号'],
    ['$$ 8', '裸编号'],
    ['$$ (6) 补充说明', '编号后带文字'],
    ['$$ \\tag{8}', '尾巴写成 tag'],
    ['$$(2.3)', '无空格'],
    ['   $$ (1)   ', '前后空白'],
    ['x = 0$$', '内容行末尾闭合'],
  ].forEach(([s, why]) => eq('闭合: ' + why, isBlockEndLine(s), true));

  console.log('=== isBlockEndLine：不该认作闭合的（误认会截断公式）===');
  [
    ['a = b + c', '普通 LaTeX 行'],
    ['\\frac{1}{2}', '含反斜杠的 LaTeX'],
    ['', '空行'],
    ['正文段落', '中文正文'],
    ['$x$ 行内公式', '行内单 $'],
  ].forEach(([s, why]) => eq('非闭合: ' + why, isBlockEndLine(s), false));

  console.log('=== extractTailLabel：编号提取（提不出返回 空串，绝不影响闭合判定）===');
  [
    [' (1)', '(1)'],
    [' (8′)', "(8′)"],
    [' （5）', '(5)'],           // 全角归一成半角
    [' 8', '(8)'],
    [' (6) 补充说明', '(6)'],
    [' \\tag{8}', '(8)'],
    ['(2.3)', '(2.3)'],
    [' (A-1)', '(A-1)'],
    ['', ''],                    // 无尾巴
    ['   ', ''],                 // 纯空白
    [' 补充说明', ''],           // 提不出编号 → 空串（尾巴丢弃，不报错）
  ].forEach(([s, want]) => eq('提取 ' + JSON.stringify(s), extractTailLabel(s), want));

  console.log('=== citeKind：方括号是不是文献引用（口径同 scholar_fetch._bracket_kind，11-16）===');
  [
    ['参数取值在[1,3]之间较优', 'skip'], ['归一化到[0,1]', 'skip'], ['令 x∈[2,5]', 'skip'], ['年份[2010-2020]', 'skip'],
    ['函数在[2,3]上单调', 'skip'], ['误差控制在[1,2]以内', 'skip'], ['取[1,3]∪[5,7]', 'skip'],
    ['研究[1,3]表明', 'cite'], ['张三等[1,3]指出', 'cite'], ['在[1,3]的基础上', 'cite'], ['合起来看[2-4]', 'cite'],
    ['适用范围[3]', 'cite'], ['见[1,3,5]', 'cite'],
    ['研究[1,3]之间存在分歧', 'unsure'], ['取[2,3]较好', 'unsure'], ['再引用一段范围[2-3]', 'unsure'],
  ].forEach(([s, want]) => {
    const m = /\[\d+(?:[,\-]\d+)*\]/.exec(s);
    eq('引用? ' + s, citeKind(s, m.index, m[0]), want);
  });
  [['取值范围', '[1,3]', 'skip'], ['文献', '[1,3]', 'cite'], ['说明', '[1,3]', 'unsure'], ['说明', '[2]', 'cite']]
    .forEach(([head, cell, want]) => eq('表格 ' + head + ' ' + cell, citeKind(cell, 0, cell, head + ' k'), want));

  console.log(fail ? ('⛔ ' + fail + ' 条判据失败 — 改回去或补用例')
                   : '✅ 判据全部达标');
  return fail;
}

if (process.argv.slice(2).includes('--self-test')) {
  process.exit(selfTest() ? 1 : 0);
}

main().catch(err => {
  console.error('Conversion failed:', err.message);
  console.error(err.stack);
  process.exit(3);
});
