#!/usr/bin/env node
/**
 * 运行时分页测试
 *
 * 分页在 game.ux 的 layout()/paginate() 里按当前字号现算。这里把源码原文抠出来
 * 直接执行，而不是另抄一份，保证测的就是设备上跑的那份。
 *
 * 检查：
 *   1. 每个字号下没有一行超过 cpl、没有一页超过 lpp
 *   2. 所有页拼回去 == 原文（换行位置允许不同，字不能丢）
 *   3. 正文底边不会压到「继续」提示
 *   4. CSS 的底板/正文几何与 JS 常量一致，.ln 槽位数 == MAX_LINES
 *
 * 用法: node tools/test_paginate.js
 */
const fs = require('fs');
const path = require('path');

const proj = path.resolve(__dirname, '..');
const ux = path.join(proj, 'src', 'pages', 'game', 'game.ux');
const readerJs = path.join(proj, 'src', 'common', 'reader.js');

function extract(src, name) {
  const re = new RegExp('\\n  ' + name + '\\([^)]*\\) \\{([\\s\\S]*?)\\n  \\},');
  const m = src.match(re);
  if (!m) throw new Error('抠不出 ' + name + '()，检查写法是否变了');
  return m[1];
}

function extractExport(src, name) {
  const re = new RegExp('export function ' + name + '\\(([^)]*)\\) \\{([\\s\\S]*?)\\n\\}');
  const m = src.match(re);
  if (!m) throw new Error('reader.js 里抠不出 ' + name + '()');
  return { args: m[1].split(',').map((s) => s.trim()).filter(Boolean), body: m[2] };
}

const src = fs.readFileSync(ux, 'utf8');
const readerSrc = fs.readFileSync(readerJs, 'utf8');

const NAMES = ['PANEL_TOP', 'PANEL_H', 'NAME_TOP', 'TEXT_TOP',
  'TEXT_BOX_W', 'TEXT_PAD', 'TEXT_BOX_H', 'MAX_LINES'];
const geom = {};
for (const n of NAMES) {
  const m = src.match(new RegExp('const ' + n + '\\s*=\\s*(\\d+)'));
  if (!m) throw new Error('game.ux 里找不到常量 ' + n);
  geom[n] = Number(m[1]);
}
const moreM = src.match(/\.more \{[^}]*top:\s*(\d+)px/);
if (!moreM) throw new Error('读不出 .more 的 top');
geom.MORE_TOP = Number(moreM[1]);

const layoutBody = extract(src, 'layout');
const wrap = extractExport(readerSrc, 'wrapText');
const pag = extractExport(readerSrc, 'paginateText');
const BREAK = readerSrc.match(/const BREAK_AFTER = '([^']*)'/);
if (!BREAK) throw new Error('reader.js 里找不到 BREAK_AFTER');

const SIZE_MIN = Number(readerSrc.match(/export const SIZE_MIN = (\d+)/)[1]);
const SIZE_MAX = Number(readerSrc.match(/export const SIZE_MAX = (\d+)/)[1]);

const layoutFn = new Function(...NAMES, 'S', layoutBody.replace(/this\.settings/g, 'S'));
const fnSrc = (e, name) =>
  'function ' + name + '(' + e.args.join(', ') + ') {' + e.body + '\n}';
const pagFn = new Function(
  'const BREAK_AFTER = ' + JSON.stringify(BREAK[1]) + ';\n' +
  fnSrc(wrap, 'wrapText') + '\n' + fnSrc(pag, 'paginateText') + '\n' +
  'return paginateText;'
)();

const GV = NAMES.map((n) => geom[n]);
const layout = (size) => layoutFn(...GV, { size });
const paginate = (L, t) => pagFn(t, L.cpl, L.lpp);

// ---- CSS 与 JS 常量一致
const cssNum = (cls, prop) => {
  const m = src.match(new RegExp('\\.' + cls + ' \\{[^}]*?' + prop + ':\\s*(\\d+)px'));
  return m ? Number(m[1]) : null;
};
const pairs = [
  ['panel', 'top', geom.PANEL_TOP],
  ['panel', 'height', geom.PANEL_H],
  ['name', 'top', geom.NAME_TOP],
  ['ln', 'left', 22],
  ['ln', 'width', geom.TEXT_BOX_W],
];
const bad = [];
for (const [cls, prop, want] of pairs) {
  const got = cssNum(cls, prop);
  if (got !== want) bad.push('.' + cls + ' ' + prop + '=' + got + '，期望 ' + want);
}
const slots = (src.match(/<text class="ln"/g) || []).length;
if (slots !== geom.MAX_LINES) bad.push('.ln 槽位 ' + slots + ' 个，MAX_LINES=' + geom.MAX_LINES);
if (bad.length) {
  console.error('✖ CSS 与 JS 常量不一致：\n  ' + bad.join('\n  '));
  process.exit(1);
}
console.log('几何常量与 CSS 一致 ✔  ' +
  NAMES.map((n) => n + '=' + geom[n]).join(' ') + ' MORE_TOP=' + geom.MORE_TOP);

// ---- CG 鉴赏页：素材宽度必须和生成脚本一致
// cg.ux 里写着「npm test 会核对」，这里把这句话落实。
const cgUxPath = path.join(proj, 'src', 'pages', 'cg', 'cg.ux');
const cgPyPath = path.join(proj, 'tools', 'gen_assets.py');
const cgUx = fs.readFileSync(cgUxPath, 'utf8');
const cgPy = fs.readFileSync(cgPyPath, 'utf8');
const cgWUx = Number((cgUx.match(/const CG_W = (\d+)/) || [])[1]);
const cgWPy = Number((cgPy.match(/^CG_W = (\d+)/m) || [])[1]);
if (!cgWUx || !cgWPy || cgWUx !== cgWPy) {
  console.error('✖ CG_W 不一致：cg.ux=' + cgWUx + '，gen_assets.py=' + cgWPy);
  process.exit(1);
}
const bigW = Number((cgUx.match(/\.big \{[^}]*?width:\s*(\d+)px/) || [])[1]);
if (bigW !== cgWUx) {
  console.error('✖ .big 宽度 ' + bigW + ' 与 CG_W=' + cgWUx + ' 不一致');
  process.exit(1);
}
const panScreen = Number((cgUx.match(/const CG_PAN_RANGE = CG_W - (\d+)/) || [])[1]);
if (panScreen !== 212) {
  console.error('✖ CG_PAN_RANGE 的屏幕宽度是 ' + panScreen + '，应为 212');
  process.exit(1);
}
console.log('CG 素材宽度一致 ✔  CG_W=' + cgWUx + '，可拖动 ' + (cgWUx - panScreen) + 'px');

// ---- CG 分组表：每组都有缩略图，图片下标都在 IMG 范围内
const cgListSrc = fs.readFileSync(path.join(proj, 'src', 'common', 'cglist.js'), 'utf8');
const cgGroups = JSON.parse(cgListSrc.split('export const CGG =')[1].trim());
const imgSrc = fs.readFileSync(path.join(proj, 'src', 'common', 'assets.js'), 'utf8');
const imgCount = JSON.parse(imgSrc.split('export const IMG =')[1].trim()).length;
if (!cgGroups.length) {
  console.error('✖ cglist.js 里没有 CG 分组');
  process.exit(1);
}
for (const g of cgGroups) {
  if (!g.n || !g.th || !g.im || !g.im.length) {
    console.error('✖ CG 分组字段缺失：' + JSON.stringify(g).slice(0, 80));
    process.exit(1);
  }
  for (const i of g.im) {
    if (!(i >= 0 && i < imgCount)) {
      console.error('✖ CG 分组「' + g.n + '」的图片下标 ' + i + ' 越界');
      process.exit(1);
    }
  }
}
console.log('CG 分组表 ✔  ' + cgGroups.length + ' 组 / ' +
  cgGroups.reduce((n, g) => n + g.im.length, 0) + ' 张');

// ---- 载入全部台词
const storyDir = path.join(proj, 'src', 'common', 'story');
const index = JSON.parse(fs.readFileSync(path.join(storyDir, 'index.txt'), 'utf8'));
let nodes = [];
for (const c of index.chunks) {
  const p = path.join(storyDir, path.basename(c.file));
  nodes = nodes.concat(JSON.parse(fs.readFileSync(p, 'utf8')));
}
const texts = nodes.filter((n) => n.t === 's' && n.big !== 1 && n.x).map((n) => n.x);
console.log('台词节点 ' + texts.length + ' 条，字号 ' + SIZE_MIN + '~' + SIZE_MAX + ' 全跑');

let checked = 0;
let worst = { cpl: 0, lpp: 0, bottom: 0 };
for (let size = SIZE_MIN; size <= SIZE_MAX; size++) {
  const L = layout(size);
  const bottom = geom.TEXT_TOP + L.lpp * L.lineH;
  if (bottom > geom.MORE_TOP) {
    console.error('✖ 字号 ' + size + '：正文底边 ' + bottom + ' 压到提示 ' + geom.MORE_TOP);
    process.exit(1);
  }
  if (L.lpp > geom.MAX_LINES) {
    console.error('✖ 字号 ' + size + '：lpp=' + L.lpp + ' 超过槽位 ' + geom.MAX_LINES);
    process.exit(1);
  }
  worst.cpl = Math.max(worst.cpl, L.cpl);
  worst.lpp = Math.max(worst.lpp, L.lpp);
  worst.bottom = Math.max(worst.bottom, bottom);
  for (const t of texts) {
    const pages = paginate(L, t);
    const flat = [];
    for (const page of pages) {
      if (page.length > L.lpp) {
        console.error('✖ 字号 ' + size + '：一页 ' + page.length + ' 行 > ' + L.lpp + '：' + t.slice(0, 30));
        process.exit(1);
      }
      for (const line of page) {
        // 中文标点会放宽到 cpl+1 个字符，但不会超过 cpl+1
        if (line.length > L.cpl + 1) {
          console.error('✖ 字号 ' + size + '：一行 ' + line.length + ' 字 > ' + (L.cpl + 1) + '：' + line);
          process.exit(1);
        }
        flat.push(line);
      }
    }
    const joined = flat.join('');
    const orig = String(t).replace(/\n/g, '');
    if (joined !== orig) {
      console.error('✖ 字号 ' + size + '：分页丢字');
      console.error('  原文: ' + orig.slice(0, 60));
      console.error('  拼回: ' + joined.slice(0, 60));
      process.exit(1);
    }
    checked++;
  }
}
console.log('分页检查 ' + checked + ' 次 ✔  最宽 ' + worst.cpl + ' 字/行，最多 ' +
  worst.lpp + ' 行/页，正文底边 ' + worst.bottom + ' < ' + geom.MORE_TOP);
console.log('✔ 通过');
