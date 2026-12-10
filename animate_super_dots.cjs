// Super Dots: turn the owner's flat dot drawings (docs/super-dots/drawings/<name>.svg) into animated SVGs
// (docs/super-dots/<name>.svg) + the list the site reads (docs/super-dots/dots.json).
//   node animate_super_dots.cjs docs/super-dots/drawings docs/super-dots
// Every dot: one hop now and then (squash, stretch, a big hop and a small one; hair, brows and mustaches lag behind
// the body), a slow drift and breath, the face looks around (on the far look the nose snaps to its mirror image,
// the mouth leans the other way), blinks, and now and then a surprise (eyes widen, brows jump).
// The body's color is a CSS variable (--dc), so the site paints any dot in any position's color.
// All dots share one frame (the body the same size and in the middle), so they line up wherever they sit.
// To add a dot: drop its drawing in drawings/, list what each shape is in ROLES (in the drawing's order), re-run.
const fs = require('fs');
const [, , SRC = 'docs/super-dots/drawings', OUT = 'docs/super-dots'] = process.argv;

// what each shape is, in the drawing's order. dot = the body circle; eye = a black dot; eyeArc = a closed / squint eye;
// nose; mouth = a line mouth; mouthFill = an open (filled) mouth; mouthO = a round mouth; brow; hair (and hats, crowns,
// beards: anything that should bounce behind the head); stache (a mustache: lags a little, moves with the face);
// glass = glasses; ring = an old ring around the dot (dropped)
const ROLES = {
  crown:     ['dot', 'hair', 'eye', 'eye', 'nose', 'hair', 'mouthFill'],
  cap:       ['dot', 'nose', 'eye', 'eye', 'mouth', 'brow', 'brow', 'hair'],
  walrus:    ['dot', 'mouthFill', 'eyeArc', 'eyeArc', 'nose', 'stache', 'hair', 'hair'],
  sprout:    ['dot', 'nose', 'eye', 'eye', 'brow', 'brow', 'hair', 'hair', 'hair', 'mouthFill'],
  sleepy:    ['dot', 'nose', 'glass', 'glass', 'glass', 'hair', 'hair', 'hair', 'mouth', 'hair', 'eyeArc', 'eyeArc'],
  baron:     ['dot', 'eye', 'eye', 'brow', 'brow', 'nose', 'mouthO', 'stache', 'hair'],
  swirl:     ['dot', 'nose', 'eye', 'eye', 'hair', 'hair', 'brow', 'brow', 'mouth'],
  curly:     ['dot', 'eye', 'eye', 'nose', 'hair', 'mouth', 'brow', 'brow'],
  spike:     ['dot', 'nose', 'hair', 'eye', 'eye', 'mouth', 'brow'],
  cloud:     ['dot', 'hair', 'eye', 'eye', 'mouth', 'nose', 'brow', 'brow'],
  professor: ['dot', 'eye', 'eye', 'nose', 'mouth', 'glass', 'glass', 'glass', 'hair', 'hair'],
  goggles:   ['ring', 'dot', 'nose', 'eye', 'eye', 'mouth', 'glass', 'glass', 'glass', 'brow', 'brow', 'brow', 'brow'],
};
// the nose mirrors across the middle of the eyes (where the body's middle would push it outside them)
const NOSE_AT_EYES = new Set(['curly', 'spike', 'baron', 'crown', 'swirl']);

const r2 = (n) => Math.round(n * 100) / 100;
const HOP = 1.5;   // seconds one hop takes (a big hop, a small one, the hair settling)
const UP = 'cubic-bezier(.2,.65,.4,1)', DOWN = 'cubic-bezier(.6,0,.8,.45)', SOFT = 'ease-in-out';
// the hop: squash, launch, stretch going up, hang at the top, fall faster, squash on landing, a small rebound,
// a smaller second hop. UP eases out (slows to the top), DOWN eases in (speeds up). [%, y, scaleX, scaleY, easing]
const BODY = [
  [0, 0, 1, 1, SOFT], [6, 0, 1.1, .88, UP], [13, -13, .93, 1.09, UP], [23, -21, 1, 1, DOWN], [36, 0, 1.13, .86, 'ease-out'],
  [42, 0, .97, 1.04, SOFT], [47, 0, 1.05, .95, UP], [55, -10, .98, 1.03, DOWN], [63, 0, 1.08, .92, 'ease-out'],
  [69, 0, .985, 1.02, SOFT], [75, 0, 1, 1, SOFT], [100, 0, 1, 1, SOFT],
];
// hair runs behind the body: pushed down while it rises, still going up when it stops at the top, flying up while
// it falls, slapping down when it lands, then springing back. [%, y, scaleY, rotate]
const HAIR_MORE = 1.15;   // owner: hair lifts off a little more than first drawn
const HAIR = [
  [0, 0, 1, 0], [6, 2, .88, 0], [13, 5, .82, -1.5], [23, -3, 1.14, 1], [33, -6, 1.18, 2], [36, 4, .82, -1],
  [41, -3, 1.12, .8], [46, 1.5, .93, 0], [55, -2, 1.08, -.5], [61, -4, 1.14, .6], [64, 3, .86, 0], [70, -1.5, 1.06, 0],
  [77, .6, .97, 0], [84, 0, 1, 0], [100, 0, 1, 0],
].map(([p, y, s, r]) => [p, r2(y * HAIR_MORE), r2(1 + (s - 1) * HAIR_MORE), r2(r * HAIR_MORE)]);
const FACE = [[0, 0], [6, 1], [13, 2], [23, -1.5], [33, -2], [36, 2.2], [42, -1], [47, .5], [55, -1], [63, 1.5], [69, -.5], [76, 0], [100, 0]];
const END = 84;
const kf = (rows, f, part = 1) => rows.filter((r) => r[0] <= END).map((r) => `${r2(r[0] / END * 100 * part)}%{${f(r)}}`).join('')
  + (part < 1 ? `100%{${f(rows[rows.length - 1])}}` : '');
const num = (re, s) => { const m = s.match(re); return m ? +m[1] : null; };

// a seeded random per dot, so each gets its own (but repeatable) timings
const rnd = (seed) => { let h = [...seed].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 9); return () => ((h = (h * 1103515245 + 12345) >>> 0) % 10000) / 10000; };

// one frame for all: half its size = the farthest any drawing reaches from its body's middle, plus room for the hop
const parsed = Object.keys(ROLES).map((name) => {
  const src = fs.readFileSync(`${SRC}/${name}.svg`, 'utf8');
  const els = src.match(/<(circle|path|polyline|line|ellipse)\b[^>]*\/>/g);
  if (els.length !== ROLES[name].length) throw new Error(`${name}: ${els.length} shapes, ${ROLES[name].length} roles`);
  const vb = src.match(/viewBox="([^"]+)"/)[1].split(/[\s,]+/).map(Number);
  const dot = els[ROLES[name].indexOf('dot')];
  const cx = num(/cx="([\d.]+)"/, dot), cy = num(/cy="([\d.]+)"/, dot), R = num(/ r="([\d.]+)"/, dot);
  const reach = ROLES[name].includes('ring') ? R + 8 : Math.max(cx - vb[0], vb[0] + vb[2] - cx, cy - vb[1], vb[1] + vb[3] - cy);
  return { name, els, cx, cy, R, reach };
});
const H = Math.ceil(Math.max(...parsed.map((p) => p.reach)) + 6);

fs.mkdirSync(OUT, { recursive: true });
for (const { name, els, cx, cy, R } of parsed) {
  const roles = ROLES[name];
  const by = (...r) => els.filter((_, i) => r.includes(roles[i]));
  const fill = (e) => e.replace(/fill:(#[0-9a-f]{3,6})/i, 'fill:var(--dc,$1)');
  const dot = fill(by('dot')[0]);
  const ex = by('eye', 'eyeArc').map((e) => num(/cx="([\d.]+)"/, e) ?? parseFloat((e.match(/d="M\s*(-?[\d.]+)/) || [, cx])[1]));
  const noseX = NOSE_AT_EYES.has(name) && ex.length === 2 ? (ex[0] + ex[1]) / 2 : cx;
  // which way the nose points: its first stroke runs down toward the tip (polylines); otherwise toward the eyes' side
  const nose = by('nose')[0] || '';
  const np = (nose.match(/points="([^"]+)"/) || [, ''])[1].trim().split(/\s+/).map(Number);
  const dir = np.length >= 4 ? (np[2] < np[0] ? -1 : 1) : (noseX < cx ? -1 : 1);
  const r = rnd(name);
  const t = { cycle: r2(5.5 + r() * 3.5), wander: r2(6.5 + r() * 3), look: r2(5.2 + r() * 2.6), blink: r2(3.6 + r() * 1.6),
    smile: r2(2.6 + r() * 2.4), mood: r2(15 + r() * 6), delay: r2(r() * 6) };
  const id = `sd-${name}`, d = () => `-${t.delay}s`;
  const eyes = by('eye').map((e) => `<g class="eye">${e}</g>`).join('') + by('eyeArc').map((e) => `<g class="eye sq">${e}</g>`).join('');
  const mouth = by('mouth').join('') + by('mouthFill').map((e) => `<g class="laugh">${e}</g>`).join('') + by('mouthO').map((e) => `<g class="oo">${e}</g>`).join('');

  const css = `
#${id}{--ox:${cx}px;--oy:${r2(cy + R)}px}
#${id} *{transform-box:view-box}
#${id} .wander{animation:${id}-wander ${t.wander}s ease-in-out ${d()} infinite}
#${id} .bounce{transform-origin:var(--ox) var(--oy);animation:${id}-hop ${t.cycle}s linear ${d()} infinite}
#${id} .breath{transform-origin:var(--ox) var(--oy);animation:${id}-breath 2.4s ease-in-out ${d()} infinite}
#${id} .hair{transform-origin:${cx}px ${cy}px;animation:${id}-sway ${r2(t.wander * .6)}s ease-in-out ${d()} infinite}
#${id} .lag{transform-box:fill-box;transform-origin:50% 100%;animation:${id}-lag ${t.cycle}s ease-in-out ${d()} infinite}
#${id} .brows .lag,#${id} .stache .lag{animation-name:${id}-lag2}
#${id} .stache .lag{transform-origin:50% 0}
#${id} .face{animation:${id}-look ${t.look}s ease-in-out ${d()} infinite}
#${id} .moodE{transform-origin:${cx}px ${r2(cy - 8)}px;animation:${id}-moodE ${t.mood}s ease-in-out ${d()} infinite}
#${id} .moodB{animation:${id}-moodB ${t.mood}s ease-in-out ${d()} infinite}
#${id} .mk{transform-box:fill-box;transform-origin:center;animation:${id}-mk ${t.look}s ease-in-out ${d()} infinite}
#${id} .mir{transform-origin:${r2(noseX)}px ${cy}px;animation:${id}-mir ${t.look}s step-end ${d()} infinite}
#${id} .jig{animation:${id}-jig ${t.cycle}s ease-in-out ${d()} infinite}
#${id} .brows{animation:${id}-brows ${t.look}s ease-in-out ${d()} infinite}
#${id} .eye{transform-box:fill-box;transform-origin:center;animation:${id}-blink ${t.blink}s ease-in-out ${d()} infinite}
#${id} .eye.sq{animation-name:${id}-squint}
#${id} .laugh{transform-box:fill-box;transform-origin:50% 0;animation:${id}-laugh ${t.smile}s ease-in-out ${d()} infinite}
#${id} .oo{transform-box:fill-box;transform-origin:center;animation:${id}-oo ${t.smile}s ease-in-out ${d()} infinite}
@keyframes ${id}-wander{0%,100%{transform:translate(0,0)}25%{transform:translate(-5px,2px)}50%{transform:translate(3px,4px)}75%{transform:translate(5px,-2px)}}
@keyframes ${id}-hop{${kf(BODY, ([, y, sx, sy, e]) => `transform:translateY(${y}px) scale(${sx},${sy});animation-timing-function:${e}`, HOP / t.cycle)}}
@keyframes ${id}-hop1{${kf(BODY, ([, y, sx, sy, e]) => `transform:translateY(${y}px) scale(${sx},${sy});animation-timing-function:${e}`)}}
@keyframes ${id}-lag{${kf(HAIR, ([, y, sy, rr]) => `transform:translateY(${y}px) rotate(${rr}deg) scaleY(${sy})`, HOP / t.cycle)}}
@keyframes ${id}-lag1{${kf(HAIR, ([, y, sy, rr]) => `transform:translateY(${y}px) rotate(${rr}deg) scaleY(${sy})`)}}
@keyframes ${id}-lag2{${kf(HAIR, ([, y, sy, rr]) => `transform:translateY(${r2(y * .6)}px) rotate(${r2(rr * .6)}deg) scaleY(${r2(1 + (sy - 1) * .5)})`, HOP / t.cycle)}}
@keyframes ${id}-lag21{${kf(HAIR, ([, y, sy, rr]) => `transform:translateY(${r2(y * .6)}px) rotate(${r2(rr * .6)}deg) scaleY(${r2(1 + (sy - 1) * .5)})`)}}
@keyframes ${id}-jig{${kf(FACE, ([, y]) => `transform:translateY(${y}px)`, HOP / t.cycle)}}
@keyframes ${id}-jig1{${kf(FACE, ([, y]) => `transform:translateY(${y}px)`)}}
@keyframes ${id}-breath{0%,100%{transform:scale(1,1)}50%{transform:scale(1.025,.975)}}
#${id}.live .bounce,#${id}.live .lag,#${id}.live .jig{animation:none}
#${id}.live.hop .bounce{animation:${id}-hop1 ${HOP}s linear}
#${id}.live.hop .hair>.lag{animation:${id}-lag1 ${HOP}s ease-in-out}
#${id}.live.hop .brows .lag,#${id}.live.hop .stache .lag{animation:${id}-lag21 ${HOP}s ease-in-out}
#${id}.live.hop .jig{animation:${id}-jig1 ${HOP}s ease-in-out}
#${id}.live{cursor:pointer}
@keyframes ${id}-sway{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}
@keyframes ${id}-look{0%,8%{transform:translate(0,0)}14%,34%{transform:translate(${4.5 * dir}px,-1px)}40%,45%{transform:translate(0,0)}52%,74%{transform:translate(${-6 * dir}px,.5px)}80%,88%{transform:translate(${dir}px,-2.5px)}94%,100%{transform:translate(0,0)}}
@keyframes ${id}-moodE{0%,54%{transform:scale(1)}57.5%,65.5%{transform:scale(1.22)}68.5%,100%{transform:scale(1)}}
@keyframes ${id}-moodB{0%,54%{transform:translateY(0)}57.5%,65.5%{transform:translateY(-4px)}68.5%,100%{transform:translateY(0)}}
@keyframes ${id}-mk{0%,8%{transform:translateX(0) rotate(0)}14%,34%{transform:translateX(${-2.4 * dir}px) rotate(${4 * dir}deg)}40%,45%{transform:translateX(0) rotate(0)}52%,74%{transform:translateX(${3 * dir}px) rotate(${-5 * dir}deg)}80%,88%{transform:translateX(${-.5 * dir}px) rotate(${dir}deg)}94%,100%{transform:translateX(0) rotate(0)}}
@keyframes ${id}-mir{0%{transform:scaleX(1)}48.5%{transform:scaleX(-1)}77%{transform:scaleX(1)}}
@keyframes ${id}-brows{0%,62%{transform:translateY(0)}67%,80%{transform:translateY(-3px)}85%,100%{transform:translateY(0)}}
@keyframes ${id}-blink{0%,45%,51%,100%{transform:scaleY(1)}48%{transform:scaleY(.1)}}
@keyframes ${id}-squint{0%,45%,51%,100%{transform:scaleY(1)}48%{transform:scaleY(.6)}}
@keyframes ${id}-laugh{0%,100%{transform:scale(1,1)}30%{transform:scale(1.06,1.15)}55%{transform:scale(.96,.7)}75%{transform:scale(1.04,1.1)}}
@keyframes ${id}-oo{0%,100%{transform:scale(1)}40%,60%{transform:scale(1.5,1.6)}}
@media (prefers-reduced-motion:reduce){#${id} *{animation:none!important}}`;

  const out = `<svg id="${id}" xmlns="http://www.w3.org/2000/svg" viewBox="${r2(cx - H)} ${r2(cy - H)} ${2 * H} ${2 * H}" role="img" aria-label="Super Dot">
<style>${css.trim()}</style>
<g class="wander"><g class="breath"><g class="bounce">
${dot}
<g class="hair"><g class="lag">${by('hair').join('')}</g></g>
<g class="face"><g class="jig">
<g class="moodB"><g class="brows"><g class="lag">${by('brow').join('')}</g></g></g>
<g class="moodE">${eyes}</g>
${by('glass').join('')}
<g class="stache"><g class="lag">${by('stache').join('')}</g></g>
<g class="mir">${by('nose').join('')}</g>
<g class="mk">${mouth}</g>
</g></g>
</g></g></g>
</svg>
`;
  fs.writeFileSync(`${OUT}/${name}.svg`, out);
}
// the list the site reads (scripts/sync-widgets.mjs): every dot; the site paints each in its position's color
fs.writeFileSync(`${OUT}/dots.json`, JSON.stringify(Object.keys(ROLES).map((name) => ({ name })), null, 1) + '\n');
console.log(`${Object.keys(ROLES).length} dots, frame ${2 * H}.`);
