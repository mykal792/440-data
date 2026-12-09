// Super Dots: turn the owner's flat drawings into animated SVGs: they hop (squash, stretch, a big hop and a small one,
// then a rest), hair and brows lag behind the body, they drift, look around, blink, and the smile moves. CSS + SMIL inside.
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
// timings per dot (seconds), so a row of them never hops together. hop = one cycle (a big hop, a small hop, a rest)
// timings per dot (seconds), so a row of them never hops together. cycle = how often a plain file hops (one
// hop, then looking around); on the site src/lib/super-dots.js takes over and hops at random times + on a tap.
const T = {
  qb:  { mood: 17, cycle: 6.3, wander: 7.5, look: 6.5, blink: 4.2, smile: 4.4, delay: 0.0 },
  rb:  { mood: 19, cycle: 7.9, wander: 8.5, look: 7.2, blink: 3.8, smile: 2.6, delay: 2.6 },
  wr:  { mood: 15.5, cycle: 5.7, wander: 6.8, look: 5.8, blink: 4.9, smile: 4.9, delay: 4.1 },
  te:  { mood: 21, cycle: 8.6, wander: 9.0, look: 7.6, blink: 4.5, smile: 4.0, delay: 1.2 },
  te1: { mood: 18, cycle: 7.1, wander: 7.9, look: 5.4, blink: 4.0, smile: 3.3, delay: 5.3 },
};
// a hand-made sad mouth where the turned-over smile looks wrong (te's smile is a lopsided hook)
const FROWN = { te: 'M53.5,104.2c3,-5.5,10.5,-7,15.5,-3' };
const MIRROR = { rb: { nose: 'eyes', mouth: false }, te1: { nose: 'eyes' } };
const HOP = 1.5;   // seconds one hop takes (a big hop, a small one, the hair settling)
// the hop: squash, launch, stretch going up, hang at the top, fall faster, squash on landing, a small
// rebound, a smaller second hop, then a rest. UP eases out (slows to the top), DOWN eases in (speeds up).
const UP = 'cubic-bezier(.2,.65,.4,1)', DOWN = 'cubic-bezier(.6,0,.8,.45)', SOFT = 'ease-in-out';
const BODY = [
  [0, 0, 1, 1, SOFT], [6, 0, 1.1, .88, UP], [13, -13, .93, 1.09, UP], [23, -21, 1, 1, DOWN], [36, 0, 1.13, .86, 'ease-out'],
  [42, 0, .97, 1.04, SOFT], [47, 0, 1.05, .95, UP], [55, -10, .98, 1.03, DOWN], [63, 0, 1.08, .92, 'ease-out'],
  [69, 0, .985, 1.02, SOFT], [75, 0, 1, 1, SOFT], [100, 0, 1, 1, SOFT],
];
// the hair (and brows) run behind the body: pushed down while it rises, still going up when it stops at the
// top, flying up while it falls, slapping down when it lands, then springing back
const r2 = (n) => Math.round(n * 100) / 100;
const HAIR_MORE = 1.15;   // owner: hair lifts off a little more than first drawn
const HAIR = [
  [0, 0, 1, 0], [6, 2, .88, 0], [13, 5, .82, -1.5], [23, -3, 1.14, 1], [33, -6, 1.18, 2], [36, 4, .82, -1],
  [41, -3, 1.12, .8], [46, 1.5, .93, 0], [55, -2, 1.08, -.5], [61, -4, 1.14, .6], [64, 3, .86, 0], [70, -1.5, 1.06, 0],
  [77, .6, .97, 0], [84, 0, 1, 0], [100, 0, 1, 0],
];
HAIR.forEach((r) => { r[1] = r2(r[1] * HAIR_MORE); r[2] = r2(1 + (r[2] - 1) * HAIR_MORE); r[3] = r2(r[3] * HAIR_MORE); });
const FACE = [[0, 0], [6, 1], [13, 2], [23, -1.5], [33, -2], [36, 2.2], [42, -1], [47, .5], [55, -1], [63, 1.5], [69, -.5], [76, 0], [100, 0]];
const END = 84;
const kf = (rows, f, part = 1) => rows.filter((r) => r[0] <= END).map((r) => `${r2(r[0] / END * 100 * part)}%{${f(r)}}`).join('')
  + (part < 1 ? `100%{${f(rows[rows.length - 1])}}` : '');

for (const name of Object.keys(ROLES)) {
  const src = fs.readFileSync(`${SRC}/${name}.svg`, 'utf8');
  const els = src.match(/<(circle|path|polyline|line)\b[^>]*\/>/g);
  const roles = ROLES[name];
  if (els.length !== roles.length) throw new Error(`${name}: ${els.length} elements, ${roles.length} roles`);
  const by = (r) => els.filter((_, i) => roles[i] === r);
  const dot = by('dot')[0];
  const cx = +dot.match(/cx="([\d.]+)"/)[1], cy = +dot.match(/cy="([\d.]+)"/)[1], R = +dot.match(/ r="([\d.]+)"/)[1];
  const nose = by('nose')[0] || '';
  const np = (nose.match(/points="([^"]+)"/) || [, ''])[1].trim().split(/\s+/).map(Number);
  const dir = np.length >= 4 && np[2] < np[0] ? -1 : 1;   // -1 = the nose points left
  const ex = by('eye').concat(by('eyeArc')).map((e) => { const m = e.match(/cx="([\d.]+)"/); if (m) return +m[1];
    const xs = (e.match(/[ML]?(-?[\d.]+),/g) || []).map((v) => parseFloat(v.replace(/^[ML]/, ''))); return xs[0]; });
  const mset = MIRROR[name] || {};
  const noseX = mset.nose === 'eyes' && ex.length === 2 ? (ex[0] + ex[1]) / 2 : cx;
  const t = T[name], id = `sd-${name}`, d = (k) => `-${r2(t.delay + (k || 0))}s`;

  const eyes = [...by('eye'), ...by('eyeArc')].map((e) => `<g class="eye">${e}</g>`).join('');
  let mouth = '';
  const MK = '0;.18;.24;.34;.40;.52;.555;.655;.70;.80;.84;.92;.96;1';
  const ease = (n) => Array(n).fill('.45 0 .55 1').join(';');
  let O = '';
  if (by('mouth').length) {
    const v = SMILES[name], el = by('mouth')[0];
    const [, x0, y0, rest] = v[0].match(/^M([-\d.]+),([-\d.]+)c(.*)$/);
    const n = rest.replace(/(\d)-/g, '$1,-').split(',').map(Number);   // dx1,dy1,dx2,dy2,dx,dy
    const sx = +x0, sy = +y0, dip = Math.max(Math.abs(n[1]), Math.abs(n[3]));
    const frown = `M${r2(sx + n[4] * .06)},${r2(sy + dip * .75 + n[5] / 2)}c${r2(n[0] * .88)},${r2(-dip * .55)},${r2(n[2] * .88)},${r2(-dip * .55)},${r2(n[4] * .88)},${r2(n[5] * .88)}`;
    const sad = FROWN[name] || frown;
    const mx = sx + n[4] / 2, my = sy + n[5] / 2 + dip * .45;
    const tiny = `M${r2(mx)},${r2(my)}c0,0,0,0,0,0`;
    const smile = v[0], grin = v[1];
    mouth = el.replace(/\/>$/, `><animate attributeName="d" dur="${t.mood}s" begin="${d()}" repeatCount="indefinite" calcMode="spline" keyTimes="${MK}" keySplines="${ease(13)}" values="${[smile, smile, grin, grin, smile, smile, tiny, tiny, smile, smile, sad, sad, smile, smile].join(';')}"/></path>`);
    O = `<ellipse cx="${r2(mx)}" cy="${r2(my)}" rx="0" ry="0" style="fill:none; stroke:#040404; stroke-width:3px;"><animate attributeName="rx" dur="${t.mood}s" begin="${d()}" repeatCount="indefinite" calcMode="spline" keyTimes="0;.545;.575;.655;.675;1" keySplines="${ease(5)}" values="0;0;3.6;3.6;0;0"/><animate attributeName="ry" dur="${t.mood}s" begin="${d()}" repeatCount="indefinite" calcMode="spline" keyTimes="0;.545;.575;.655;.675;1" keySplines="${ease(5)}" values="0;0;4.6;4.6;0;0"/></ellipse>`;
  } else if (by('mouthOpen').length) mouth = `<g class="laugh">${by('mouthOpen')[0]}</g>`;
  else if (by('mouthO').length) mouth = by('mouthO')[0].replace(/\/>$/, `><animate attributeName="r" dur="${t.smile}s" begin="${d()}" repeatCount="indefinite" calcMode="spline" keyTimes="0;.3;.5;.75;1" keySplines="${Array(4).fill('.45 0 .55 1').join(';')}" values="2.28;2.28;3.6;3.6;2.28"/></circle>`);

  const css = `
#${id}{--ox:${cx}px;--oy:${r2(cy + R)}px}
#${id} *{transform-box:view-box}
#${id} .wander{animation:${id}-wander ${t.wander}s ease-in-out ${d()} infinite}
#${id} .bounce{transform-origin:var(--ox) var(--oy);animation:${id}-hop ${t.cycle}s linear ${d()} infinite}
#${id} .breath{transform-origin:var(--ox) var(--oy);animation:${id}-breath 2.4s ease-in-out ${d()} infinite}
#${id} .hair{transform-origin:${cx}px ${cy}px;animation:${id}-sway ${t.wander * 0.6}s ease-in-out ${d()} infinite}
#${id} .lag{transform-box:fill-box;transform-origin:50% 100%;animation:${id}-lag ${t.cycle}s ease-in-out ${d()} infinite}
#${id} .brows .lag{animation-name:${id}-lag2}
#${id} .face{animation:${id}-look ${t.look}s ease-in-out ${d()} infinite}
#${id} .moodE{transform-origin:${cx}px ${r2(cy - 8)}px;animation:${id}-moodE ${t.mood}s ease-in-out ${d()} infinite}
#${id} .moodB{animation:${id}-moodB ${t.mood}s ease-in-out ${d()} infinite}
#${id} .moodF{animation:${id}-moodF ${t.mood}s ease-in-out ${d()} infinite}
#${id} .mk{transform-box:fill-box;transform-origin:center;animation:${id}-mk ${t.look}s ease-in-out ${d()} infinite}
#${id} .mir{transform-origin:${cx}px ${cy}px;animation:${id}-mir ${t.look}s step-end ${d()} infinite}
#${id} .mirn{transform-origin:${r2(noseX)}px ${cy}px}
#${id} .jig{animation:${id}-jig ${t.cycle}s ease-in-out ${d()} infinite}
#${id} .brows{animation:${id}-brows ${t.look}s ease-in-out ${d()} infinite}
#${id} .eye{transform-box:fill-box;transform-origin:center;animation:${id}-blink ${t.blink}s ease-in-out ${d()} infinite}
#${id} .laugh{transform-box:fill-box;transform-origin:50% 0;animation:${id}-laugh ${t.smile}s ease-in-out ${d()} infinite}
@keyframes ${id}-wander{0%,100%{transform:translate(0,0)}25%{transform:translate(-6px,2px)}50%{transform:translate(4px,4px)}75%{transform:translate(6px,-2px)}}
@keyframes ${id}-hop{${kf(BODY, ([, y, sx, sy, e]) => `transform:translateY(${y}px) scale(${sx},${sy});animation-timing-function:${e}`, HOP / t.cycle)}}
@keyframes ${id}-hop1{${kf(BODY, ([, y, sx, sy, e]) => `transform:translateY(${y}px) scale(${sx},${sy});animation-timing-function:${e}`)}}
@keyframes ${id}-lag{${kf(HAIR, ([, y, sy, r]) => `transform:translateY(${y}px) rotate(${r}deg) scaleY(${sy})`, HOP / t.cycle)}}
@keyframes ${id}-lag1{${kf(HAIR, ([, y, sy, r]) => `transform:translateY(${y}px) rotate(${r}deg) scaleY(${sy})`)}}
@keyframes ${id}-lag2{${kf(HAIR, ([, y, sy, r]) => `transform:translateY(${r2(y * .6)}px) rotate(${r2(r * .6)}deg) scaleY(${r2(1 + (sy - 1) * .5)})`, HOP / t.cycle)}}
@keyframes ${id}-lag21{${kf(HAIR, ([, y, sy, r]) => `transform:translateY(${r2(y * .6)}px) rotate(${r2(r * .6)}deg) scaleY(${r2(1 + (sy - 1) * .5)})`)}}
@keyframes ${id}-jig{${kf(FACE, ([, y]) => `transform:translateY(${y}px)`, HOP / t.cycle)}}
@keyframes ${id}-jig1{${kf(FACE, ([, y]) => `transform:translateY(${y}px)`)}}
@keyframes ${id}-breath{0%,100%{transform:scale(1,1)}50%{transform:scale(1.025,.975)}}
#${id}.live .bounce,#${id}.live .lag,#${id}.live .jig{animation:none}
#${id}.live.hop .bounce{animation:${id}-hop1 ${HOP}s linear}
#${id}.live.hop .hair>.lag{animation:${id}-lag1 ${HOP}s ease-in-out}
#${id}.live.hop .brows .lag{animation:${id}-lag21 ${HOP}s ease-in-out}
#${id}.live.hop .jig{animation:${id}-jig1 ${HOP}s ease-in-out}
#${id}.live{cursor:pointer}
@keyframes ${id}-sway{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}
@keyframes ${id}-look{0%,8%{transform:translate(0,0)}14%,34%{transform:translate(${4.5 * dir}px,-1px)}40%,45%{transform:translate(0,0)}52%,74%{transform:translate(${-6 * dir}px,.5px)}80%,88%{transform:translate(${dir}px,-2.5px)}94%,100%{transform:translate(0,0)}}
@keyframes ${id}-moodE{0%,54%{transform:scale(1)}57.5%,65.5%{transform:scale(1.22)}68.5%,100%{transform:scale(1)}}
@keyframes ${id}-moodB{0%,54%{transform:translateY(0)}57.5%,65.5%{transform:translateY(-4px)}68.5%,82%{transform:translateY(0)}85%,91%{transform:translateY(1.5px)}95%,100%{transform:translateY(0)}}
@keyframes ${id}-moodF{0%,82%{transform:translateY(0)}85%,91%{transform:translateY(1.5px)}95%,100%{transform:translateY(0)}}
@keyframes ${id}-mk{0%,8%{transform:translateX(0) rotate(0)}14%,34%{transform:translateX(${-2.4 * dir}px) rotate(${4 * dir}deg)}40%,45%{transform:translateX(0) rotate(0)}52%,74%{transform:translateX(${3 * dir}px) rotate(${-5 * dir}deg)}80%,88%{transform:translateX(${-.5 * dir}px) rotate(${1 * dir}deg)}94%,100%{transform:translateX(0) rotate(0)}}
@keyframes ${id}-mir{0%{transform:scaleX(1)}48.5%{transform:scaleX(-1)}77%{transform:scaleX(1)}}
@keyframes ${id}-brows{0%,62%{transform:translateY(0)}67%,80%{transform:translateY(-3px)}85%,100%{transform:translateY(0)}}
@keyframes ${id}-blink{0%,45%,51%,100%{transform:scaleY(1)}48%{transform:scaleY(.1)}}
@keyframes ${id}-laugh{0%,100%{transform:scale(1,1)}30%{transform:scale(1.06,1.15)}55%{transform:scale(.96,.7)}75%{transform:scale(1.04,1.1)}}
@media (prefers-reduced-motion:reduce){#${id} *{animation:none!important}}`;

  const out = `<svg id="${id}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 148.82 148.82" role="img" aria-label="${name.replace(/\d/, '').toUpperCase()} Super Dot">
<style>${css.trim()}</style>
${by('ring')[0]}
<g transform="translate(${r2(74.41 - cx)} ${r2(74.41 - cy)})"><g class="wander"><g class="breath"><g class="bounce">
${dot}
<g class="hair"><g class="lag">${by('hair').join('')}</g></g>
<g class="face"><g class="jig">
<g class="moodF">
<g class="moodB"><g class="brows"><g class="lag">${by('brow').join('')}</g></g></g>
<g class="moodE">${eyes}</g>
${by('glass').join('')}
<g class="mir mirn">${by('nose').join('')}</g>
<g class="mk">${mouth}${O}</g>
</g>
</g></g>
</g></g></g></g>
</svg>
`;
  fs.writeFileSync(`${OUT}/${name}.svg`, out);
}
// the list the site reads (scripts/sync-widgets.mjs): which dots there are and the position each one is for
const POS_OF = { qb: 'QB', rb: 'RB', wr: 'WR', te: 'TE', te1: 'TE' };
fs.writeFileSync(`${OUT}/dots.json`, JSON.stringify(Object.keys(ROLES).map((name) => ({ name, pos: POS_OF[name] || name.replace(/\d+$/, '').toUpperCase() })), null, 1) + '\n');
