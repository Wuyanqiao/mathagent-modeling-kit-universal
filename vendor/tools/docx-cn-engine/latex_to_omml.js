/**
 * latex_to_omml.js — 批量把 LaTeX 公式转成 OMML(<m:oMath>) XML 片段
 *
 * 复用竞赛公式链：temml(LaTeX→MathML) → mathmlToDocxChildren(→docx Math) →
 * 打包成一个临时 docx → 解 zip 取 word/document.xml → 顺序抽出每个 <m:oMath>。
 *
 * 用法：stdin 传 JSON 数组 [{ "latex": "...", "display": true|false }, ...]
 *       stdout 回 JSON 数组 [{ "ok": true, "omml": "<m:oMath …>…</m:oMath>" }, ...]
 * 单次进程只打包一次，公式一一对应输入顺序。
 */
'use strict';

const { Document, Packer, Paragraph, Math: DocxMath, MathRun } = require('docx');
const JSZip = require('jszip');
const temml = require('temml');
const { mathmlToDocxChildren, temmlSafeLatex } = require('./mathml-to-docx');

function readStdin() {
  return new Promise((resolve, reject) => {
    let buf = '';
    process.stdin.setEncoding('utf8');
    process.stdin.on('data', (d) => { buf += d; });
    process.stdin.on('end', () => resolve(buf));
    process.stdin.on('error', reject);
  });
}

// siunitx 单位宏 → 正体单位文字（\SI{5}{\milli\second} → 5\,\mathrm{ms}）
const SI_UNITS = {
  milli: 'm', micro: '\\mu{}', nano: 'n', pico: 'p', kilo: 'k', mega: 'M', giga: 'G', tera: 'T',
  centi: 'c', deci: 'd', second: 's', meter: 'm', metre: 'm', gram: 'g', hertz: 'Hz', volt: 'V',
  ampere: 'A', watt: 'W', joule: 'J', newton: 'N', pascal: 'Pa', kelvin: 'K', ohm: '\\Omega{}',
  minute: 'min', hour: 'h', liter: 'L', litre: 'L', byte: 'B', bit: 'bit', mole: 'mol',
  coulomb: 'C', farad: 'F', henry: 'H', tesla: 'T', weber: 'Wb', siemens: 'S', lumen: 'lm',
  lux: 'lx', decibel: 'dB', radian: 'rad', percent: '\\%', degree: '^{\\circ}',
  celsius: '^{\\circ}C', per: '/', squared: '^{2}', cubed: '^{3}',
};

function siUnits(text) {
  let s = String(text || '');
  s = s.replace(/\\([A-Za-z]+)/g, (m, name) => (
    Object.prototype.hasOwnProperty.call(SI_UNITS, name) ? SI_UNITS[name] : name));
  s = s.replace(/\s+/g, '');
  // 只把字母单位包进 \mathrm；上标、斜杠、希腊字母保持原样
  return s.replace(/(^|[^\\A-Za-z])([A-Za-z]+)/g, (m, lead, unit) => `${lead}\\mathrm{${unit}}`);
}

// 读一个 {…} 参数（支持嵌套）：返回 [内容, 结束位置]；后面不是参数时返回 null
function readGroup(src, pos) {
  let i = pos;
  while (i < src.length && src[i] === ' ') i += 1;
  if (src[i] !== '{') return null;
  let depth = 0;
  for (let j = i; j < src.length; j += 1) {
    const ch = src[j];
    if (ch === '\\') {
      j += 1;
    } else if (ch === '{') {
      depth += 1;
    } else if (ch === '}') {
      depth -= 1;
      if (depth === 0) return [src.slice(i + 1, j), j + 1];
    }
  }
  return null;
}

// 把带 n 个花括号参数的宏整体替换掉；参数不全的保持原样
function replaceMacro(src, name, nArgs, render) {
  const re = new RegExp('\\\\' + name + '(?![A-Za-z])', 'g');
  let out = '';
  let last = 0;
  let m;
  while ((m = re.exec(src)) !== null) {
    let pos = m.index + m[0].length;
    const args = [];
    for (let k = 0; k < nArgs; k += 1) {
      const group = readGroup(src, pos);
      if (!group) break;
      args.push(group[0]);
      pos = group[1];
    }
    if (args.length !== nArgs) continue;
    out += src.slice(last, m.index) + render(...args);
    last = pos;
    re.lastIndex = pos;
  }
  return out + src.slice(last);
}

// 常见但 temml 不认识的算子名
const OPERATOR_NAMES = ['diag', 'Var', 'Cov', 'Corr', 'softmax', 'ReLU'];

/**
 * temml 不认识、但公式里很常见的写法：送进 temml 前换成等价写法。
 * 换不了的保持原样（结果里会残留反斜杠，导出报告会把这条公式列出来）。
 */
function preprocessLatex(latex) {
  let s = String(latex || '');
  // 编号与引用：Word 公式里没有交叉引用，按文字显示
  s = s.replace(/\\label\s*\{[^{}]*\}/g, '');
  s = s.replace(/\\(nonumber|notag)(?![A-Za-z])/g, '');
  s = replaceMacro(s, 'eqref', 1, (a) => `(\\text{${a}})`);
  s = replaceMacro(s, 'ref', 1, (a) => `\\text{${a}}`);
  s = s.replace(/\\tag\*\s*\{([^{}]*)\}/g, '\\tag{$1}');
  // 字体、文字与间距
  s = replaceMacro(s, 'mathds', 1, (a) => `\\mathbb{${a}}`);
  s = replaceMacro(s, 'mbox', 1, (a) => `\\text{${a}}`);
  s = s.replace(/\\vspace\*?\s*\{[^{}]*\}/g, '');
  // siunitx 数值与单位
  s = replaceMacro(s, 'SI', 2, (num, unit) => `${num}\\,${siUnits(unit)}`);
  s = replaceMacro(s, 'qty', 2, (num, unit) => `${num}\\,${siUnits(unit)}`);
  s = replaceMacro(s, 'si', 1, (unit) => siUnits(unit));
  s = replaceMacro(s, 'unit', 1, (unit) => siUnits(unit));
  s = replaceMacro(s, 'num', 1, (num) => num);
  s = s.replace(/\\celsius(?![A-Za-z])/g, '{}^{\\circ}\\mathrm{C}');
  // 算子名与期望
  for (const name of OPERATOR_NAMES) {
    s = s.replace(new RegExp('\\\\' + name + '(?![A-Za-z])', 'g'), `\\operatorname{${name}}`);
  }
  s = s.replace(/\\E(?![A-Za-z])/g, '\\mathbb{E}');
  // 公式环境：temml 不支持的换成它支持的
  s = s.replace(/\\(begin|end)\{subequations\}/g, '');
  s = s.replace(/\\begin\{alignat\*?\}\s*\{\d+\}/g, '\\begin{aligned}');
  s = s.replace(/\\end\{alignat\*?\}/g, '\\end{aligned}');
  s = s.replace(/\\begin\{flalign\*?\}/g, '\\begin{aligned}');
  s = s.replace(/\\end\{flalign\*?\}/g, '\\end{aligned}');
  s = s.replace(/\\begin\{multline\*?\}/g, '\\begin{gathered}');
  s = s.replace(/\\end\{multline\*?\}/g, '\\end{gathered}');
  s = s.replace(/\\begin\{eqnarray\*?\}([\s\S]*?)\\end\{eqnarray\*?\}/g, (m, body) => {
    // eqnarray 每行写成 a &=& b：去掉第二个 &，变成 aligned 的 a &= b
    const rows = body.split(/\\\\/).map((row) => {
      let count = 0;
      return row.replace(/&/g, () => {
        count += 1;
        return count === 2 ? '' : '&';
      });
    });
    return '\\begin{aligned}' + rows.join('\\\\') + '\\end{aligned}';
  });
  return temmlSafeLatex(s);
}

// 从 mathmlToDocxChildren 的产物构造 DocxMath；失败回退为原文 MathRun
function buildMath(latex, display) {
  try {
    const mathml = temml.renderToString(preprocessLatex(latex), { displayMode: !!display, throwOnError: false });
    const kids = mathmlToDocxChildren(mathml);
    if (kids && kids.length) return new DocxMath({ children: kids });
  } catch (e) {
    // 落到下面回退
  }
  return new DocxMath({ children: [new MathRun(latex)] });
}

// 从 document.xml 顺序提取全部 <m:oMath>…</m:oMath>（含自闭合，极少见）
function extractOMath(xml) {
  const out = [];
  const re = /<m:oMath\b[\s\S]*?<\/m:oMath>/g;
  let m;
  while ((m = re.exec(xml)) !== null) out.push(m[0]);
  return out;
}

async function main() {
  const raw = await readStdin();
  let items;
  try {
    items = JSON.parse(raw);
    if (!Array.isArray(items)) throw new Error('输入不是数组');
  } catch (e) {
    process.stdout.write(JSON.stringify({ error: '输入 JSON 解析失败: ' + e.message }));
    process.exit(2);
    return;
  }

  // 每条公式独占一个段落，保证 document.xml 里 <m:oMath> 顺序 == 输入顺序
  const paragraphs = items.map((it) =>
    new Paragraph({ children: [buildMath(String(it.latex || ''), !!it.display)] })
  );
  const doc = new Document({ sections: [{ children: paragraphs.length ? paragraphs : [new Paragraph({})] }] });

  const buffer = await Packer.toBuffer(doc);
  const zip = await JSZip.loadAsync(buffer);
  const docXmlFile = zip.file('word/document.xml');
  if (!docXmlFile) {
    process.stdout.write(JSON.stringify({ error: '打包结果缺少 word/document.xml' }));
    process.exit(3);
    return;
  }
  const xml = await docXmlFile.async('string');
  const omaths = extractOMath(xml);

  const results = items.map((it, idx) => {
    const omml = omaths[idx];
    if (omml) return { ok: true, omml };
    return { ok: false, omml: '', latex: String(it.latex || '') };
  });
  process.stdout.write(JSON.stringify(results));
}

main().catch((e) => {
  process.stdout.write(JSON.stringify({ error: String(e && e.stack || e) }));
  process.exit(1);
});
