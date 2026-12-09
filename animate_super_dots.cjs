// Super Dots: turn the owner's flat drawings into animated SVGs (soft bounce, slow drift, face looks around,
// blinks, the smile moves, hair wobbles). Everything eases; no step is quick. One file per dot, CSS + SMIL inside.
// node animate_super_dots.cjs docs/super-dots/drawings docs/super-dots
const fs = require('fs');
const [, , SRC = '.', OUT = 'out'] = process.argv;
fs.mkdirSync(OUT, { recursive: true });

// what each element of the drawing is, in the drawing's order
const ROLES = {
  qb:  ['ring', 'dot', 'hair', 'eye', 'eye', 'mouth', 'nose', 'brow', 'brow'],
  rb:  ['dot', 'mouthOpen', 'nose', 'hair', 'eyeArc', 'eyeArc', 'ring'],
  wr:  ['dot', 'eye', 'eye', 'nose', 'mouth', 'glass', 'glass', 'glass', 'hair', 'hair', 'ring'],
  te:  ['ring', 'dot', 'nose', 'eye', 'eye', 'mouth', 'glass', 'glass', 'glass', 'brow', 'brow', 'brow', 'brow'],
  te1: ['dot', 'hair', 'eye', 'mouthO', 'eye', 'nose', 'ring'],
};
// the smile's other shapes (same commands as the drawing's, so it can ease between them)
const SMILES = {
  qb: ['M51.3,79.21c11.28,16.35,35.94,15.98,47,0', 'M50.3,78.6c11.8,19.6,37.4,19.2,49,0', 'M53.8,80.6c9.6,11.4,32.2,11.2,42,0'],
  wr: ['M65.51,90.48c4.31,6.24,13.72,6.1,17.94,0', 'M64.3,89.6c4.9,9.2,15.4,9,20.3,0', 'M65.51,91.2c4.31,4.4,13.72,3.4,17.94,-2.6'],
  te: ['M52.76,96.03c.76,7.54,9.07,11.96,15.71,8.65', 'M51.9,95.4c.3,9.4,10.4,13.6,17.6,8.4', 'M53.4,97c1.4,6,8.6,9.4,14.6,7.2'],
};
// timings per dot (seconds), so a row of them never moves together
const T = {
  qb:  { bounce: 2.9, wander: 17, look: 11, blink: 5.2, smile: 7.5, delay: 0.0 },
  rb:  { bounce: 2.6, wander: 19, look: 12.5, blink: 4.6, smile: 3.4, delay: 1.1 },
  wr:  { bounce: 3.2, wander: 15, look: 10, blink: 6.1, smile: 8.2, delay: 2.3 },
  te:  { bounce: 2.75, wander: 21, look: 13, blink: 5.7, smile: 6.6, delay: 0.7 },
  te1: { bounce: 3.05, wander: 18, look: 9.5, blink: 4.9, smile: 5.2, delay: 1.7 },
};

const r2 = (n) => Math.round(n * 100) / 100;
for (const name of Object.keys(ROLES)) {
  const src = fs.readFileSync(`${SRC}/${name}.svg`, 'utf8');
  const els = src.match(/<(circle|path|polyline|line)\b[^>]*\/>/g);
  const roles = ROLES[name];
  if (els.length !== roles.length) throw new Error(`${name}: ${els.length} elements, ${roles.length} roles`);
  const by = (r) => els.filter((_, i) => roles[i] === r);
  const dot = by('dot')[0];
  const cx = +dot.match(/cx="([\d.]+)"/)[1], cy = +dot.match(/cy="([\d.]+)"/)[1], R = +dot.match(/ r="([\d.]+)"/)[1];
  const t = T[name], id = `sd-${name}`, d = (k) => `-${r2(t.delay + (k || 0))}s`;

  const eyes = [...by('eye'), ...by('eyeArc')].map((e) => `<g class="eye">${e}</g>`).join('');
  let mouth = '';
  if (by('mouth').length) {
    const v = SMILES[name];
    mouth = by('mouth')[0].replace(/\/>$/, `><animate attributeName="d" dur="${t.smile}s" begin="${d()}" repeatCount="indefinite" calcMode="spline" keyTimes="0;.22;.4;.6;.8;1" keySplines="${Array(5).fill('.45 0 .55 1').join(';')}" values="${[v[0], v[0], v[1], v[1], v[2], v[0]].join(';')}"/></path>`);
  } else if (by('mouthOpen').length) mouth = `<g class="laugh">${by('mouthOpen')[0]}</g>`;
  else if (by('mouthO').length) mouth = by('mouthO')[0].replace(/\/>$/, `><animate attributeName="r" dur="${t.smile}s" begin="${d()}" repeatCount="indefinite" calcMode="spline" keyTimes="0;.3;.5;.75;1" keySplines="${Array(4).fill('.45 0 .55 1').join(';')}" values="2.28;2.28;3.6;3.6;2.28"/></circle>`);

  const css = `
#${id}{--ox:${cx}px;--oy:${r2(cy + R)}px}
#${id} *{transform-box:view-box}
#${id} .wander{animation:${id}-wander ${t.wander}s ease-in-out ${d()} infinite}
#${id} .bounce{transform-origin:var(--ox) var(--oy);animation:${id}-bounce ${t.bounce}s ease-in-out ${d()} infinite}
#${id} .hair{transform-origin:${cx}px ${cy}px;animation:${id}-hair ${t.bounce}s ease-in-out ${d(t.bounce * 0.28)} infinite}
#${id} .face{animation:${id}-look ${t.look}s ease-in-out ${d()} infinite}
#${id} .brows{animation:${id}-brows ${t.look}s ease-in-out ${d()} infinite}
#${id} .eye{transform-box:fill-box;transform-origin:center;animation:${id}-blink ${t.blink}s ease-in-out ${d()} infinite}
#${id} .laugh{transform-box:fill-box;transform-origin:50% 0;animation:${id}-laugh ${t.smile}s ease-in-out ${d()} infinite}
@keyframes ${id}-wander{0%,100%{transform:translate(0,0)}25%{transform:translate(-5px,3px)}50%{transform:translate(4px,5px)}75%{transform:translate(5px,-3px)}}
@keyframes ${id}-bounce{0%,100%{transform:translateY(0) scale(1.03,.97)}18%{transform:translateY(0) scale(1,1)}50%{transform:translateY(-7px) scale(.985,1.015)}82%{transform:translateY(0) scale(1,1)}}
@keyframes ${id}-hair{0%,100%{transform:rotate(-2.2deg)}50%{transform:rotate(2.2deg)}}
@keyframes ${id}-look{0%,10%{transform:translate(0,0)}18%,36%{transform:translate(-4.5px,-1px)}44%,60%{transform:translate(4px,1px)}68%,84%{transform:translate(1px,-2.5px)}92%,100%{transform:translate(0,0)}}
@keyframes ${id}-brows{0%,64%{transform:translateY(0)}70%,82%{transform:translateY(-2.5px)}88%,100%{transform:translateY(0)}}
@keyframes ${id}-blink{0%,44%,52%,100%{transform:scaleY(1)}48%{transform:scaleY(.1)}}
@keyframes ${id}-laugh{0%,100%{transform:scale(1,1)}30%{transform:scale(1.06,1.15)}55%{transform:scale(.96,.7)}75%{transform:scale(1.04,1.1)}}
@media (prefers-reduced-motion:reduce){#${id} *{animation:none!important}}`;

  const out = `<svg id="${id}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 148.82 148.82" role="img" aria-label="${name.replace(/\d/, '').toUpperCase()} Super Dot">
<style>${css.trim()}</style>
${by('ring')[0]}
<g class="wander"><g class="bounce">
${dot}
<g class="hair">${by('hair').join('')}</g>
<g class="face">
<g class="brows">${by('brow').join('')}</g>
${eyes}
${by('glass').join('')}
${by('nose').join('')}
${mouth}
</g>
</g></g>
</svg>
`;
  fs.writeFileSync(`${OUT}/${name}.svg`, out);
}
