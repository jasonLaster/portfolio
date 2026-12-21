// Generates 1024 SVG icons for the Portfolio app. Directions A-D. Usage: node gen.js (writes dir_X.svg)
const fs = require('fs');
const f = n => +n.toFixed(2);
function hexPath(cx, cy, R, rc) {
  const v = []; for (let k = 0; k < 6; k++) { const a = (-90 + 60 * k) * Math.PI / 180; v.push([cx + R * Math.cos(a), cy + R * Math.sin(a)]); }
  let d = '';
  for (let k = 0; k < 6; k++) {
    const p = v[k], pr = v[(k + 5) % 6], nx = v[(k + 1) % 6];
    const u = (q) => { const dx = q[0] - p[0], dy = q[1] - p[1], l = Math.hypot(dx, dy); return [dx / l * rc, dy / l * rc]; };
    const a = u(pr), b = u(nx);
    d += (k ? 'L' : 'M') + f(p[0] + a[0]) + ' ' + f(p[1] + a[1]) + 'Q' + f(p[0]) + ' ' + f(p[1]) + ' ' + f(p[0] + b[0]) + ' ' + f(p[1] + b[1]);
  }
  return d + 'Z';
}
function squircle(cx, cy, a, n = 5) {
  let d = ''; for (let i = 0; i < 240; i++) { const t = i / 240 * 2 * Math.PI, c = Math.cos(t), s = Math.sin(t);
    const x = cx + a * Math.sign(c) * Math.pow(Math.abs(c), 2 / n), y = cy + a * Math.sign(s) * Math.pow(Math.abs(s), 2 / n);
    d += (i ? 'L' : 'M') + f(x) + ' ' + f(y); } return d + 'Z';
}
const lg = (id, stops, x1 = 0, y1 = 0, x2 = 1, y2 = 1) => `<linearGradient id="${id}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}">${stops.map(([o, c, a = 1]) => `<stop offset="${o}" stop-color="${c}" stop-opacity="${a}"/>`).join('')}</linearGradient>`;

// cell order: 0 centre (P1), 1 right (P2), 2 bottom-right (P3), 3 bottom-left (P4), 4-6 outlines
const OFF = [[0, 0], [0, 0, 0], [60], [120], [180], [240], [300]];
function centres(R, gap) { const d = Math.sqrt(3) * R * gap; return [[0, 0], ...[0, 60, 120, 180, 240, 300].map(a => [d * Math.cos(a * Math.PI / 180), d * Math.sin(a * Math.PI / 180)])]; }

const STYLES = {
  A: { name: 'Enamel', bg: [['0', '#2a3262'], ['.55', '#141a3a'], ['1', '#070a1a']], R: 119, gap: 1.07, depth: 22, rc: 20,
    tints: [['#8af5e3', '#16b8a6', '#0a5d58'], ['#a5a9ff', '#5560e6', '#262a8a'], ['#8b90f0', '#4047c4', '#1c2068'], ['#7d89b5', '#4a5584', '#262c52']],
    well: ['#1a2148', '#2b3570'], wellRim: .45, gloss: .55 },
  B: { name: 'Glass', bg: [['0', '#4a3fb0'], ['.5', '#233a9a'], ['1', '#0a7f8c']], R: 119, gap: 1.07, depth: 30, rc: 24,
    tints: [['#d6fff7', '#4fe3d0', '#0f9a92'], ['#e0e2ff', '#8e96ff', '#4a55d6'], ['#d5d9ff', '#7a82f2', '#3a43ba'], ['#aeb8e6', '#6573b4', '#364283']],
    well: ['#1c2478', '#2f48b4'], wellRim: .5, gloss: .7, glass: true },
  C: { name: 'Porcelain', bg: [['0', '#fbfbff'], ['.6', '#dfe2f2'], ['1', '#b9bfdc']], R: 119, gap: 1.07, depth: 20, rc: 20, light: true,
    tints: [['#7cf0dd', '#10b3a1', '#07645e'], ['#9ba0ff', '#4b55e0', '#222786'], ['#8187ee', '#3a41ba', '#1a1e66'], ['#a8b0d0', '#6e789f', '#3e4669']],
    well: ['#b4bad6', '#d9dcee'], wellRim: .9, gloss: .5 },
  D: { name: 'Anodised', bg: [['0', '#2c2f38'], ['.5', '#16181e'], ['1', '#07080b']], R: 119, gap: 1.07, depth: 26, rc: 18, metal: true,
    tints: [['#e9fffb', '#3de3cc', '#08766d'], ['#eceeff', '#7f89ff', '#3038b8'], ['#e3e6ff', '#6a72e8', '#272e98'], ['#d4d8e6', '#8a90a6', '#454a60']],
    well: ['#12141a', '#2b2f3b'], wellRim: .4, gloss: .45 },
};

function icon(key) {
  const S = STYLES[key], C = centres(S.R, S.gap), cx0 = 512, cy0 = 506, A = 412;
  let defs = '', body = '';
  defs += lg('bg', S.bg.map(([o, c]) => [o, c]), .15, 0, .85, 1);
  S.tints.forEach((t, i) => {
    defs += lg('top' + i, [[0, t[0]], [.5, t[1]], [1, t[2]]]);
    defs += lg('side' + i, [[0, t[2]], [1, '#000']], 0, 0, .3, 1);
  });
  defs += lg('well', [[0, S.well[0]], [1, S.well[1]]]);
  defs += lg('edgeHi', [[0, '#fff', .95], [.35, '#fff', .15], [.65, '#000', .0], [1, '#000', .45]]);
  defs += lg('edgeWell', [[0, '#000', .6], [.5, '#000', 0], [1, '#fff', S.wellRim]]);
  defs += lg('gloss', [[0, '#fff', S.gloss], [.55, '#fff', .06], [1, '#fff', 0]], .1, 0, .7, .9);
  defs += lg('sheen', [[0, '#fff', S.light ? .9 : .22], [.45, '#fff', 0]], .2, 0, .6, .7);
  defs += lg('tileEdge', [[0, '#fff', S.light ? 1 : .45], [.12, '#fff', .0], [.85, '#000', 0], [1, '#000', S.light ? .25 : .6]], .3, 0, .7, 1);
  defs += `<filter id="b6" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="6"/></filter>`;
  defs += `<filter id="b14" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="14"/></filter>`;
  defs += `<filter id="b30" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="30"/></filter>`;
  defs += `<filter id="b3"><feGaussianBlur stdDeviation="3"/></filter>`;
  defs += `<filter id="ins" x="-20%" y="-20%" width="140%" height="140%"><feFlood flood-color="#000" flood-opacity="${S.light ? .45 : .9}" result="f"/><feComposite in="f" in2="SourceAlpha" operator="out" result="inv"/><feOffset in="inv" dx="7" dy="10" result="o"/><feGaussianBlur in="o" stdDeviation="9" result="bl"/><feComposite in="bl" in2="SourceAlpha" operator="in" result="sh"/><feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="sh"/></feMerge></filter>`;
  defs += `<clipPath id="tile"><path d="${squircle(512, 512, A)}"/></clipPath>`;
  const T = squircle(512, 512, A);
  // contact + ambient shadow
  body += `<path d="${squircle(512, 512 + 26, A - 4)}" fill="#000" opacity=".55" filter="url(#b30)"/>`;
  body += `<path d="${squircle(512, 512 + 10, A - 2)}" fill="#000" opacity=".6" filter="url(#b14)"/>`;
  body += `<path d="${T}" fill="url(#bg)"/>`;
  // tile content
  let g = '<g clip-path="url(#tile)">';
  g += `<ellipse cx="400" cy="150" rx="520" ry="330" fill="url(#sheen)"/>`;
  g += `<ellipse cx="512" cy="1010" rx="520" ry="200" fill="${S.light ? '#fff' : S.glass ? '#16d9c5' : '#4a56ff'}" opacity="${S.light ? .35 : .22}" filter="url(#b30)"/>`;
  const cells = C.map(([dx, dy], i) => ({ i, x: cx0 + dx, y: cy0 + dy }));
  const filled = cells.filter(c => c.i < 4).sort((a, b) => a.y - b.y), wells = cells.filter(c => c.i >= 4);
  // wells first
  for (const c of wells) {
    g += `<path d="${hexPath(c.x, c.y + 4, S.R + 6, S.rc)}" fill="${S.light ? '#fff' : '#fff'}" opacity="${S.light ? .8 : .08}" filter="url(#b3)"/>`;
    g += `<path d="${hexPath(c.x, c.y, S.R, S.rc)}" fill="url(#well)" filter="url(#ins)"/>`;
    g += `<path d="${hexPath(c.x, c.y, S.R - 1.5, S.rc)}" fill="none" stroke="url(#edgeWell)" stroke-width="3"/>`;
    g += `<path d="${hexPath(c.x, c.y, S.R - 16, S.rc * .6)}" fill="none" stroke="${S.light ? '#6f7aa8' : '#8f9cff'}" stroke-opacity="${S.light ? .35 : .4}" stroke-width="3" stroke-dasharray="3 14" stroke-linecap="round"/>`;
  }
  // shadows of raised cells (AO on the tile and onto neighbours)
  for (const c of filled) g += `<path d="${hexPath(c.x + 4, c.y + S.depth + 14, S.R + 8, S.rc)}" fill="#000" opacity="${S.light ? .4 : .75}" filter="url(#b14)"/>`;
  for (const c of filled) {
    const t = c.i, R = S.R, d = S.depth;
    g += `<path d="${hexPath(c.x + 2, c.y + d + 4, R + 3, S.rc)}" fill="#000" opacity=".5" filter="url(#b6)"/>`;
    for (let k = d; k >= 1; k -= 2) g += `<path d="${hexPath(c.x, c.y + k, R, S.rc)}" fill="url(#side${t})"/>`;
    g += `<path d="${hexPath(c.x, c.y + d, R, S.rc)}" fill="none" stroke="#000" stroke-opacity=".35" stroke-width="2"/>`;
    if (S.metal) {
      g += `<path d="${hexPath(c.x, c.y, R, S.rc)}" fill="url(#metal)"/>`;
      g += `<path d="${hexPath(c.x, c.y, R * .74, S.rc * .7)}" fill="url(#top${t})" filter="url(#ins)"/>`;
      g += `<path d="${hexPath(c.x, c.y, R * .74, S.rc * .7)}" fill="none" stroke="url(#edgeWell)" stroke-width="3"/>`;
    } else if (S.glass) {
      g += `<path d="${hexPath(c.x, c.y, R, S.rc)}" fill="url(#top${t})" opacity=".92"/>`;
      g += `<path d="${hexPath(c.x, c.y, R * .78, S.rc * .7)}" fill="#fff" opacity=".1"/>`;
      g += `<path d="${hexPath(c.x, c.y, R * .78, S.rc * .7)}" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="2.5"/>`;
    } else {
      g += `<path d="${hexPath(c.x, c.y, R, S.rc)}" fill="url(#top${t})"/>`;
      g += `<path d="${hexPath(c.x, c.y, R * .8, S.rc * .7)}" fill="url(#top${t})" filter="url(#ins)" opacity=".0"/>`;
    }
    // gloss + specular
    g += `<path d="${hexPath(c.x - 3, c.y - 4, R * .93, S.rc)}" fill="url(#gloss)"/>`;
    g += `<ellipse cx="${f(c.x - R * .33)}" cy="${f(c.y - R * .5)}" rx="${f(R * .3)}" ry="${f(R * .1)}" transform="rotate(-28 ${f(c.x - R * .33)} ${f(c.y - R * .5)})" fill="#fff" opacity="${S.glass ? .85 : .7}" filter="url(#b3)"/>`;
    g += `<path d="${hexPath(c.x, c.y, R - 1.5, S.rc)}" fill="none" stroke="url(#edgeHi)" stroke-width="4"/>`;
  }
  g += '</g>';
  defs += `<linearGradient id="metal" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e8eaf2"/><stop offset=".3" stop-color="#8b90a0"/><stop offset=".55" stop-color="#d7dae4"/><stop offset="1" stop-color="#4a4e5c"/></linearGradient>`;
  body += g;
  body += `<path d="${T}" fill="none" stroke="url(#tileEdge)" stroke-width="5" opacity=".9" clip-path="url(#tile)"/>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024"><defs>${defs}</defs>${body}</svg>`;
}
module.exports = { icon, STYLES };
if (require.main === module) for (const k of Object.keys(STYLES)) fs.writeFileSync(`dir_${k}.svg`, icon(k));
