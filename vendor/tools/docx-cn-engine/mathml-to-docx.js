/**
 * mathml-to-docx.js - Convert MathML to docx Math components
 * Based on vace/markdown-docx (MIT License)
 *
 * 2026-10-10 修正（Word 里公式出现虚线方框、"y^"、括号不随内容变高等）：
 *   - ∑ ∏ ∫ 等 n 元运算符：后面的式子放进运算符的作用域（原来作用域留空、式子落在外面），
 *     只有下限或只有上限时把另一个藏起来（原来留一个空上标，Word 画成虚线方框）；
 *   - \hat \bar \tilde \vec 等做成 Word 的重音（原来把 "^" 当成普通字符排在字母后面，成了 "y^"）；
 *     \overline \underline 做成上下划线；\lim \max \overset 等做成上下限；\underbrace 做成大括号；
 *   - \left( … \right) 做成随内容变高的括号；\binom 做成无分数线的分式；
 *   - 多字母函数名（ln、RMSE、lim）与 \mathrm 用正体，\text{…} 用正文字体（中文不缺字）；
 *   - \quad \, 等空白保留（原来全部丢掉，"a\quad b" 成了 "ab"）；
 *   - 任何参数槽空着时垫一个零宽空格，Word 不再画占位方框。
 */

'use strict';

const {
  MathRun, MathFraction, MathRadical, MathSuperScript, MathSubScript,
  MathSubSuperScript, XmlComponent, BuilderElement,
} = require('docx');
const { XMLParser } = require('fast-xml-parser');

let LO_COMPAT = false;

// ─────────────────────────────────────────────────────────────────────────────
// OMML element helpers
// ─────────────────────────────────────────────────────────────────────────────

// <name>children</name>；没有孩子时输出空元素 <name/>
function el(name, children) {
  return new BuilderElement({ name, children: children && children.length ? children : undefined });
}

// <name m:val="value"/>
function val(name, value) {
  return new BuilderElement({ name, attributes: { val: { key: 'm:val', value } } });
}

const ZWSP = '​';

// OMML 的参数槽（m:e、m:num、m:lim …）空着时 Word 会画虚线占位方框，垫一个零宽空格
function arg(children) {
  return children && children.length ? children : [new MathRun(ZWSP)];
}

const CJK_RE = /[⺀-鿿豈-﫿　-〿＀-￯]/;

// kind = 'upright'：正体数学字（m:sty p），用于函数名、\mathrm；
// kind = 'text'：普通文字（m:nor），用正文字体排，用于 \text{} 和中文
function styledRun(text, kind) {
  const rPr = kind === 'text' ? [el('m:nor')] : [val('m:sty', 'p')];
  return new BuilderElement({
    name: 'm:r',
    children: [
      el('m:rPr', rPr),
      new BuilderElement({
        name: 'm:t',
        attributes: { space: { key: 'xml:space', value: 'preserve' } },
        children: [text],
      }),
    ],
  });
}

function limLow(base, lim) {
  return el('m:limLow', [el('m:e', arg(base)), el('m:lim', arg(lim))]);
}

function limUpp(base, lim) {
  return el('m:limUpp', [el('m:e', arg(base)), el('m:lim', arg(lim))]);
}

function accent(base, chr) {
  return el('m:acc', [el('m:accPr', [val('m:chr', chr)]), el('m:e', arg(base))]);
}

function bar(base, pos) {
  return el('m:bar', [el('m:barPr', [val('m:pos', pos)]), el('m:e', arg(base))]);
}

function groupChr(base, chr, pos) {
  return el('m:groupChr', [
    el('m:groupChrPr', [val('m:chr', chr), val('m:pos', pos), val('m:vertJc', pos === 'top' ? 'bot' : 'top')]),
    el('m:e', arg(base)),
  ]);
}

function delimiter(open, close, body) {
  const pr = [];
  if (open !== '(') pr.push(val('m:begChr', open));
  if (close !== ')') pr.push(val('m:endChr', close));
  return el('m:d', [el('m:dPr', pr), el('m:e', arg(body))]);
}

function nary(parts, body) {
  const { chr, sub, sup, limLoc } = parts;
  const pr = [val('m:chr', chr), val('m:limLoc', limLoc)];
  if (!sub.length) pr.push(val('m:subHide', 1));
  if (!sup.length) pr.push(val('m:supHide', 1));
  return el('m:nary', [el('m:naryPr', pr), el('m:sub', sub), el('m:sup', sup), el('m:e', arg(body))]);
}

// ─────────────────────────────────────────────────────────────────────────────
// OMML Matrix helpers
// ─────────────────────────────────────────────────────────────────────────────

class MathMatrixElement extends XmlComponent {
  constructor(children) {
    super('m:e');
    for (const child of arg(children)) this.root.push(child);
  }
}

class MathMatrixRow extends XmlComponent {
  constructor(cells) {
    super('m:mr');
    for (const cell of cells) this.root.push(new MathMatrixElement(cell));
  }
}

class MathMatrix extends XmlComponent {
  constructor(rows, columnJc) {
    super('m:m');
    // 空单元格不画占位框；cases、aligned 按 temml 给的左/右对齐排列
    const mcs = (columnJc || []).map((jc) =>
      el('m:mc', [el('m:mcPr', [val('m:count', 1), val('m:mcJc', jc)])]));
    this.root.push(el('m:mPr', [val('m:plcHide', 1), ...(mcs.length ? [el('m:mcs', mcs)] : [])]));
    for (const row of rows) this.root.push(new MathMatrixRow(row));
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Main conversion function
// ─────────────────────────────────────────────────────────────────────────────

function mathmlToDocxChildren(mathml, opts) {
  const parser = new XMLParser({
    ignoreAttributes: false,
    attributeNamePrefix: '',
    textNodeName: 'text',
    preserveOrder: true,
    trimValues: false,
    // 文字一律按原样读：默认会把 <mn>1.50</mn> 当数值读成 1.5，Word 里公式“0.050”成了“0.05”、“x_{01}”成了“x_1”
    // （2026-10-21 市调报告公式实测）
    parseTagValue: false,
  });
  const json = parser.parse(mathml);
  const mathNode = findFirst(json, 'math');
  LO_COMPAT = !!(opts && opts.libreOfficeCompat);

  if (!mathNode) return [];
  // Only unwrap an immediate semantics container. A recursive search for
  // mrow can select a fraction numerator, radicand or empty superscript base,
  // silently dropping the enclosing operation (or the whole equation).
  const semantics = childrenOf(mathNode).find(n => tagName(n) === 'semantics');
  return walkChildren(childrenOf(semantics || mathNode).filter(n =>
    !['annotation', 'annotation-xml'].includes(tagName(n))));
}

// ─────────────────────────────────────────────────────────────────────────────
// n-ary operators (∑ ∏ ∫ …)
// ─────────────────────────────────────────────────────────────────────────────

const NARY_CHARS = new Set('∑∏∐∫∬∭∮∯∰∱∲∳⨌⋃⋂⋁⋀⨀⨁⨂⨄⨆'.split(''));
const INTEGRALS = new Set('∫∬∭∮∯∰∱∲∳⨌'.split(''));
const UNDER_OVER = new Set(['munder', 'mover', 'munderover']);
// 运算符作用域到这些符号为止：关系符、分隔符
const SCOPE_STOP = new Set('=≠<>≤≥≦≧≈≡≢∼≃≅∝≪≫∈∉∋⊂⊃⊆⊇⊊⊋→←↔⇒⇐⇔⟶⟵⟹⟸⟺↦≔≜≝∣∤∥:;,'.split(''));
// 已经取到式子之后，遇到加减号也停：∑ β_j x_j + ε 的 + ε 不在求和号里
const ADDITIVE = new Set('+-−±∓'.split(''));

function opText(node) {
  return tagName(node) === 'mo' ? directText(childrenOf(node)).trim() : '';
}

// 认 n 元运算符：裸的 <mo>∑</mo>，或作为 munder/mover/munderover/msub/msup/msubsup 的底；
// temml 常把它再包一层只有一个孩子的 mrow（\sum_{..}^{..} 的式子是这层 mrow 的后继兄弟）
function naryParts(node) {
  let n = node;
  while (tagName(n) === 'mrow') {
    const inner = kidsOf(n);
    if (inner.length !== 1) break;
    n = inner[0];
  }
  const tag = tagName(n);
  if (tag === 'mo') {
    const chr = opText(n);
    if (!NARY_CHARS.has(chr)) return null;
    return { chr, sub: [], sup: [], limLoc: INTEGRALS.has(chr) ? 'subSup' : 'undOvr' };
  }
  if (!UNDER_OVER.has(tag) && !['msub', 'msup', 'msubsup'].includes(tag)) return null;
  const kids = kidsOf(n);
  const chr = opText(kids[0]);
  if (!NARY_CHARS.has(chr)) return null;
  const hasSub = ['munder', 'munderover', 'msub', 'msubsup'].includes(tag);
  const supNode = (tag === 'mover' || tag === 'msup') ? kids[1]
    : (tag === 'munderover' || tag === 'msubsup') ? kids[2] : null;
  return {
    chr,
    sub: hasSub ? walkNode(kids[1]) : [],
    sup: supNode ? walkNode(supNode) : [],
    limLoc: UNDER_OVER.has(tag) ? 'undOvr' : 'subSup',
  };
}

// 运算符后面的式子取到哪里（不含）：遇到关系符/分隔符/右括号/大空白停；
// 已经取到式子后遇到加减号也停。前导负号算在式子里。
function naryScopeEnd(list, start) {
  let seen = false;
  let j = start;
  for (; j < list.length; j++) {
    const n = list[j];
    const tag = tagName(n);
    if (tag === 'mo') {
      const t = opText(n);
      if (SCOPE_STOP.has(t) || attr(n, 'separator') === 'true') break;
      if (attr(n, 'fence') === 'true' && attr(n, 'form') === 'postfix') break;
      if (seen && ADDITIVE.has(t)) break;
      continue;
    }
    if (tag === 'mspace') {
      if (emWidth(attr(n, 'width')) >= 0.5) break;
      continue;
    }
    if (textOf(n).trim()) seen = true;
  }
  return j;
}

function naryFallback(parts, body) {
  // LibreOffice 兼容：运算符排成带上下标的普通字符，式子跟在后面
  const op = [new MathRun(parts.chr)];
  const { sub, sup } = parts;
  let head = op;
  if (sub.length && sup.length) head = [new MathSubSuperScript({ children: op, subScript: sub, superScript: sup })];
  else if (sub.length) head = [new MathSubScript({ children: op, subScript: sub })];
  else if (sup.length) head = [new MathSuperScript({ children: op, superScript: sup })];
  return [...head, ...body];
}

function buildNary(parts, body) {
  return LO_COMPAT ? naryFallback(parts, body) : [nary(parts, body)];
}

// ─────────────────────────────────────────────────────────────────────────────
// Walk children
// ─────────────────────────────────────────────────────────────────────────────

function walkChildren(nodes) {
  const list = meaningful(nodes);
  let out = [];
  for (let i = 0; i < list.length; i++) {
    const parts = naryParts(list[i]);
    if (parts) {
      const end = naryScopeEnd(list, i + 1);
      out = out.concat(buildNary(parts, walkChildren(list.slice(i + 1, end))));
      i = end - 1;
      continue;
    }
    out = out.concat(walkNode(list[i]));
  }
  return out;
}

// ─────────────────────────────────────────────────────────────────────────────
// Accents, braces, fences
// ─────────────────────────────────────────────────────────────────────────────

// MathML 里的重音字符 → Word 重音用的组合字符
const ACCENTS = {
  '^': '̂', 'ˆ': '̂', '̂': '̂',
  '~': '̃', '˜': '̃', '̃': '̃',
  '‾': '̅', '¯': '̅', '̅': '̅', '̄': '̄',
  '→': '⃗', '⃗': '⃗', '←': '⃖', '⃖': '⃖', '↔': '⃡',
  '˙': '̇', '̇': '̇', '¨': '̈', '̈': '̈', '⃛': '⃛',
  'ˇ': '̌', '̌': '̌', '˘': '̆', '̆': '̆',
  '´': '́', '́': '́', '`': '̀', '̀': '̀', '˚': '̊', '̊': '̊',
};
const GROUP_CHARS = new Set('⏞⏟⏜⏝⎴⎵'.split(''));
const UNDERLINES = new Set(['_', '‾', '¯', '̲']);

function tokenText(node) {
  return ['mo', 'mi', 'mtext'].includes(tagName(node)) ? directText(childrenOf(node)).trim() : '';
}

function isSpaceOnly(node) {
  const tag = tagName(node);
  if (tag === 'mspace') return true;
  if (tag === 'mtext') return !directText(childrenOf(node)).trim();
  if (tag === 'mrow' || tag === 'mpadded') return kidsOf(node).every(isSpaceOnly);
  return false;
}

// \left( … \right) 这类成对括号：mrow 首尾是一对 fence；temml 给普通圆括号标 stretchy="false"，
// 那种保持普通字符（和 LaTeX 一样不随内容变高），其余做成 Word 的可伸缩括号
function fenceParts(kids) {
  const list = meaningful(kids);
  if (list.length < 2) return null;
  const first = list[0];
  const last = list[list.length - 1];
  const isFence = (n, form) => tagName(n) === 'mo' && attr(n, 'fence') === 'true'
    && (!attr(n, 'form') || attr(n, 'form') === form);
  if (!isFence(first, 'prefix') || !isFence(last, 'postfix')) return null;
  if (attr(first, 'stretchy') === 'false' || attr(last, 'stretchy') === 'false') return null;
  const open = directText(childrenOf(first)).trim();
  const close = directText(childrenOf(last)).trim();
  if ([...open].length > 1 || [...close].length > 1) return null;
  let depth = 0;
  for (const n of list.slice(1, -1)) {
    if (tagName(n) !== 'mo' || attr(n, 'fence') !== 'true') continue;
    if (attr(n, 'form') === 'prefix') depth++;
    else if (attr(n, 'form') === 'postfix' && --depth < 0) return null;
  }
  return { open, close, inner: list.slice(1, -1) };
}

// ─────────────────────────────────────────────────────────────────────────────
// Walk single node
// ─────────────────────────────────────────────────────────────────────────────

function walkNode(node) {
  const tag = tagName(node);
  if (!tag) {
    const t = node.text?.toString() || '';
    return t ? [runFor(t, 'math')] : [];
  }
  const kids = childrenOf(node);

  switch (tag) {
    case 'mrow': {
      const fence = fenceParts(kids);
      if (fence) return [delimiter(fence.open, fence.close, walkChildren(fence.inner))];
      return walkChildren(kids);
    }

    case 'mi': {
      const t = directText(kids);
      if (!t) return [];
      // 多字母（ln、lim、RMSE）和 \mathrm 用正体；已经是数学字母区的字符（𝐗 𝜷）原样
      const upright = attr(node, 'mathvariant') === 'normal'
        || ([...t].length > 1 && !/[\u{1D400}-\u{1D7FF}]/u.test(t));
      return [runFor(t, upright ? 'upright' : 'math')];
    }

    case 'mn':
      return textFrom(kids);

    case 'mo': {
      // 函数作用、隐式乘号等不可见运算符不输出
      const t = directText(kids).replace(/[⁡-⁤]/g, '');
      if (!t) return [];
      return [runFor(t, /[A-Za-z]/.test(t) ? 'upright' : 'math')];
    }

    case 'mtext': {
      const t = directText(kids);
      return t ? [styledRun(t, 'text')] : [];
    }

    case 'mspace': {
      const space = spaceFor(emWidth(attr(node, 'width')));
      return space ? [new MathRun(space)] : [];
    }

    case 'msup': {
      const parts = naryParts(node);
      if (parts) return buildNary(parts, []);
      const [base, sup] = kidsOf(node);
      return [new MathSuperScript({ children: arg(walkNode(base)), superScript: arg(walkNode(sup)) })];
    }

    case 'msub': {
      const parts = naryParts(node);
      if (parts) return buildNary(parts, []);
      const [base, sub] = kidsOf(node);
      return [new MathSubScript({ children: arg(walkNode(base)), subScript: arg(walkNode(sub)) })];
    }

    case 'msubsup': {
      const parts = naryParts(node);
      if (parts) return buildNary(parts, []);
      const [base, sub, sup] = kidsOf(node);
      return [new MathSubSuperScript({
        children: arg(walkNode(base)), subScript: arg(walkNode(sub)), superScript: arg(walkNode(sup)),
      })];
    }

    case 'mfrac': {
      const [num, den] = kidsOf(node);
      const numerator = arg(walkNode(num));
      const denominator = arg(walkNode(den));
      if (/^0(?:\.0*)?(?:px|pt|em|ex)?$/.test(String(attr(node, 'linethickness') || '').trim())) {
        // \binom 等无分数线的上下排列
        return [el('m:f', [el('m:fPr', [val('m:type', 'noBar')]), el('m:num', numerator), el('m:den', denominator)])];
      }
      return [new MathFraction({ numerator, denominator })];
    }

    case 'msqrt':
      return [new MathRadical({ children: arg(walkChildren(kids)) })];

    case 'mroot': {
      const [body, degree] = kidsOf(node);
      const deg = walkNode(degree);
      return [new MathRadical({ children: arg(walkNode(body)), degree: deg.length ? deg : undefined })];
    }

    case 'munder': {
      const parts = naryParts(node);
      if (parts) return buildNary(parts, []);
      const [base, under] = kidsOf(node);
      const mark = tokenText(under);
      if (GROUP_CHARS.has(mark)) return [groupChr(walkNode(base), mark, 'bot')];
      if (UNDERLINES.has(mark)) return [bar(walkNode(base), 'bot')];
      const low = walkNode(under);
      if (!low.length || isSpaceOnly(under)) return walkNode(base);
      return [limLow(walkNode(base), low)];
    }

    case 'mover': {
      const parts = naryParts(node);
      if (parts) return buildNary(parts, []);
      const [base, over] = kidsOf(node);
      const mark = tokenText(over);
      if (ACCENTS[mark] && attr(node, 'accent') !== 'false') return [accent(walkNode(base), ACCENTS[mark])];
      if (GROUP_CHARS.has(mark)) return [groupChr(walkNode(base), mark, 'top')];
      const top = walkNode(over);
      if (!top.length || isSpaceOnly(over)) return walkNode(base);
      return [limUpp(walkNode(base), top)];
    }

    case 'munderover': {
      const parts = naryParts(node);
      if (parts) return buildNary(parts, []);
      const [base, under, over] = kidsOf(node);
      let core = walkNode(base);
      const low = walkNode(under);
      if (low.length && !isSpaceOnly(under)) core = [limLow(core, low)];
      const top = walkNode(over);
      if (top.length && !isSpaceOnly(over)) core = [limUpp(core, top)];
      return core;
    }

    case 'menclose': {
      const body = walkChildren(kids);
      const notation = String(attr(node, 'notation') || '').split(/\s+/);
      if (notation.includes('top')) return [bar(body, 'top')];
      if (notation.includes('bottom')) return [bar(body, 'bot')];
      const strikes = [
        ['updiagonalstrike', 'm:strikeBLTR'], ['downdiagonalstrike', 'm:strikeTLBR'],
        ['horizontalstrike', 'm:strikeH'], ['verticalstrike', 'm:strikeV'],
      ].filter(([name]) => notation.includes(name));
      if (strikes.length) {
        const pr = ['m:hideTop', 'm:hideBot', 'm:hideLeft', 'm:hideRight'].map((h) => val(h, 1))
          .concat(strikes.map(([, s]) => val(s, 1)));
        return [el('m:borderBox', [el('m:borderBoxPr', pr), el('m:e', arg(body))])];
      }
      if (notation.some((n) => ['box', 'roundedbox', 'circle'].includes(n))) {
        return [el('m:borderBox', [el('m:e', arg(body))])];
      }
      return body;
    }

    case 'mphantom':
      return [el('m:phant', [el('m:phantPr', [val('m:show', 0)]), el('m:e', arg(walkChildren(kids)))])];

    case 'annotation':
    case 'annotation-xml':
      return [];

    case 'mtable': {
      const rows = kidsOf(node).filter((k) => tagName(k) === 'mtr');
      if (LO_COMPAT) {
        // LibreOffice compatibility: use bracket notation
        const parts = [];
        parts.push(new MathRun('['));
        rows.forEach((row, ri) => {
          if (ri > 0) parts.push(new MathRun('; '));
          const cells = childrenOf(row).filter((c) => tagName(c) === 'mtd');
          cells.forEach((cell, ci) => {
            if (ci > 0) parts.push(new MathRun(', '));
            parts.push(...walkChildren(childrenOf(cell)));
          });
        });
        parts.push(new MathRun(']'));
        return parts;
      }
      const cellsOf = (row) => childrenOf(row).filter((c) => tagName(c) === 'mtd');
      const rowsCells = rows.map((row) => cellsOf(row).map((cell) => walkChildren(childrenOf(cell))));
      const ncols = rowsCells.reduce((m, r) => Math.max(m, r.length), 0);
      rowsCells.forEach((r) => { while (r.length < ncols) r.push([]); });
      const firstCells = rows.length ? cellsOf(rows[0]) : [];
      const jcs = [];
      for (let c = 0; c < ncols; c++) {
        const cell = firstCells[c];
        const align = cell ? `${attr(cell, 'class') || ''} ${attr(cell, 'columnalign') || ''}` : '';
        jcs.push(/\b(?:tml-)?left\b/.test(align) ? 'left' : /\b(?:tml-)?right\b/.test(align) ? 'right' : 'center');
      }
      return [new MathMatrix(rowsCells, jcs.some((j) => j !== 'center') ? jcs : [])];
    }

    default:
      return walkChildren(kids);
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Helper functions
// ─────────────────────────────────────────────────────────────────────────────

function tagName(node) {
  const keys = Object.keys(node).filter((k) => k !== 'text' && k !== ':@');
  return keys[0] || null;
}

function childrenOf(node) {
  const tag = tagName(node);
  if (!tag) return [];
  const val = node[tag];
  return Array.isArray(val) ? val : (val ? [val] : []);
}

function attr(node, name) {
  const attrs = node && node[':@'];
  return attrs ? attrs[name] : undefined;
}

// 去掉纯空白文本节点（结构元素按位置取孩子时不能被它们打乱）
function meaningful(nodes) {
  return nodes.filter((n) => tagName(n) || (n.text ?? '').toString().trim());
}

function kidsOf(node) {
  return meaningful(childrenOf(node));
}

function textOf(node) {
  const tag = tagName(node);
  if (!tag) return (node.text ?? '').toString();
  return childrenOf(node).map(textOf).join('');
}

function runFor(text, kind) {
  if (CJK_RE.test(text)) return styledRun(text, 'text');
  return kind === 'upright' ? styledRun(text, 'upright') : new MathRun(text);
}

function textFrom(nodes) {
  const texts = nodes.map((n) => (n.text ?? '').toString()).join('');
  return texts ? [runFor(texts, 'math')] : [];
}

function directText(nodes) {
  return nodes.map((n) => (n.text ?? '').toString()).join('');
}

// "0.1667em" / "1em" / "5.9776pt" → em；负值、缺省按 0
function emWidth(width) {
  const m = /^\s*(-?\d*\.?\d+)\s*(em|ex|pt|px|mu)?\s*$/.exec(String(width || ''));
  if (!m) return 0;
  const v = parseFloat(m[1]);
  const unit = m[2] || 'em';
  const em = unit === 'em' ? v : unit === 'ex' ? v / 2 : unit === 'mu' ? v / 18 : unit === 'pt' ? v / 10 : v / 13.3;
  return em > 0 ? em : 0;
}

// 宽度 → Word 公式里的空白字符：\qquad \quad 全角空，\; 四分之一，\: 中等，\, 窄空
function spaceFor(em) {
  if (em <= 0) return '';
  if (em >= 1.9) return '  ';
  if (em >= 0.9) return ' ';
  if (em >= 0.45) return ' ';
  if (em >= 0.25) return ' ';
  if (em >= 0.2) return ' ';
  return ' ';
}

function findFirst(nodes, name) {
  for (const n of nodes) {
    if (tagName(n) === name) return n;
    const inner = findFirst(childrenOf(n), name);
    if (inner) return inner;
  }
  return null;
}

// temml 0.13 把 \mathrm{…} 里“字母开头、只有字母和数字”的名字合并成一个 <mi> 时，连着的几位数字只取第一位：
// \mathrm{Q12} 渲染成 Q1、\mathrm{LISTED01} 成 LISTED0、\mathrm{A12B3} 成 A1B3（个位数字不受影响）。
// 送进 temml 前把这类名字改写成 \text{…}，同样是正体，字一个不少。括号里带空格的（\mathrm{ Q12}）、希腊字母开头的
// （\mathrm{α12}）、老写法的字体开关（{\rm Q12}、\rm Q12：开关留着，后面的字照样正体）也一样（10-21 复查）
const SAFE_NAME = '(\\p{L}[\\p{L}0-9]*\\d{2}[\\p{L}0-9]*)';
const SAFE_MATHRM = new RegExp('\\\\mathrm\\s*\\{\\s*' + SAFE_NAME + '\\s*\\}', 'gu');
const SAFE_RM = new RegExp('\\\\rm\\s+' + SAFE_NAME + '(?![\\p{L}0-9])', 'gu');
function temmlSafeLatex(latex) {
  return String(latex || '').replace(SAFE_MATHRM, '\\text{$1}').replace(SAFE_RM, '\\rm \\text{$1}');
}

module.exports = { mathmlToDocxChildren, temmlSafeLatex };
