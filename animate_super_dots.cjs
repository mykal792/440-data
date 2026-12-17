// Big Dots (was Super Dots): turn the owner's flat dot drawings (docs/super-dots/drawings/<name>.svg) into animated
// SVGs (docs/super-dots/<name>.svg) + the list the site reads (docs/super-dots/dots.json).
//   node animate_super_dots.cjs docs/super-dots/drawings docs/super-dots
// ONE dot per position (owner, Dec 2026): qb (red), rb (blue), wr (green), te (orange); dots.json says which is which.
// The old twelve characters are kept in docs/super-dots/retired-drawings/ and no longer built.
// Every dot: one hop now and then (squash, stretch, a big hop and a small one; hair and brows lag behind the
// body), a slow drift and breath, and blinks. On top of that each one runs through a string of faces as he
// looks around (owner: "as much personality as possible"): a sideways look with one brow cocked, a surprised
// double take (brows way up, eyes wide, mouth small), a look the other way (the whole face snaps to its mirror
// image) with an eyebrow wiggle, a laugh (eyes squeezed, the mouth opening and closing, the body bobbing), and a
// curious look up. Mouths now change size (owner, Dec 2026: the big smile should grow and shrink as he laughs).
// The body's color is a CSS variable (--dc) and defaults to the drawing's own color.
// All dots share one frame (the body the same size and in the middle), so they line up wherever they sit.
// To add a dot: drop its drawing in drawings/, list what each shape is in DOTS (in the drawing's order), re-run.
const fs = require('fs');
const [, , SRC = 'docs/super-dots/drawings', OUT = 'docs/super-dots'] = process.argv;

// what each shape is, in the drawing's order. dot = the body circle; eye = a black dot; eyeArc = a closed / squint eye;
// nose; mouth = a line mouth; mouthFill = an open (filled) mouth; mouthO = a round mouth; brow; hair (and hats,
// anything that should bounce behind the head); stache (lags a little, moves with the face); glass = glasses (they
// lift with the brows when a dot has no brows). laugh = how big his laugh is.
const DOTS = {
  qb: { pos: 'QB', laugh: 1.35, roles: ['dot', 'hair', 'eye', 'eye', 'mouth', 'nose', 'brow', 'brow'] },
  rb: { pos: 'RB', laugh: 1.25, roles: ['dot', 'nose', 'eye', 'eye', 'brow', 'brow', 'mouthFill', 'hair', 'hair', 'hair'] },
  wr: { pos: 'WR', laugh: 1.25, roles: ['dot', 'eye', 'eye', 'nose', 'mouth', 'glass', 'glass', 'glass', 'hair', 'hair'] },
  te: { pos: 'TE', laugh: 1.3, roles: ['dot', 'eye', 'eye', 'nose', 'hair', 'mouth', 'brow', 'brow'] },
};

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
// keyframes from [%, value] rows (values already CSS)
const steps = (rows) => rows.map(([p, v]) => `${p}%{${v}}`).join('');

// ---- the faces he pulls, on one timeline (% of his mood cycle) --------------------------------------------------
// look: where the face is ([x, y] in units; x is times dir, the side the nose points)
const LOOK = [[0, 0, 0], [7, 0, 0], [11, 4.5, -1], [27, 4.5, -1], [31, 0, -.5], [42, 0, -.5], [45, -6, .5], [62, -6, .5],
  [65, 0, 0], [80, 0, 0], [83, 1.5, -3], [92, 1.5, -3], [96, 0, 0], [100, 0, 0]];
// brows (y up = negative, rotate in deg): the one on the side he looks to (L) cocks up while the other drops
// (skeptical), both shoot up (surprised), wiggle twice (hey there), lift while laughing, lift while looking up
const BROW_L = [[0, 0, 0], [8, 0, 0], [12, -6.5, -8], [26, -6.5, -8], [29, 0, 0], [31.5, -8, 0], [33, -7, 0], [40, -7, 0], [43, 0, 0],
  [49, 0, 0], [51, -6, 0], [53, 0, 0], [55, -6, 0], [57, 0, 0], [66, -2.5, 0], [79, -2.5, 0], [82, -4.5, 0], [92, -4.5, 0], [96, 0, 0], [100, 0, 0]];
const BROW_R = [[0, 0, 0], [8, 0, 0], [12, 1.5, 6], [26, 1.5, 6], [29, 0, 0], [31.5, -8, 0], [33, -7, 0], [40, -7, 0], [43, 0, 0],
  [49, 0, 0], [51, -6, 0], [53, 0, 0], [55, -6, 0], [57, 0, 0], [66, -2.5, 0], [79, -2.5, 0], [82, -4.5, 0], [92, -4.5, 0], [96, 0, 0], [100, 0, 0]];
// eyes: [scaleX, scaleY] (wide when surprised, squeezed when laughing)
const EYES = [[0, 1, 1], [8, 1, 1], [12, 1, .8], [26, 1, .8], [29, 1, 1], [31.5, 1.35, 1.35], [40, 1.3, 1.3], [43, 1, 1],
  [65, 1, 1], [67, 1.15, .35], [79, 1.15, .35], [81, 1, 1], [100, 1, 1]];
// mouth: [scaleX, scaleY]; the laugh opens and closes it 5 times (L = how big, per dot)
const MOUTH = (L) => {
  const rows = [[0, 1, 1], [8, 1, 1], [12, .85, .9], [26, .85, .9], [29, 1, 1], [31.5, .62, .62], [40, .66, .66], [43, 1, 1], [65, 1, 1]];
  for (let i = 0; i < 5; i++) { const p = 67 + i * 2.4; rows.push([r2(p), r2(1 + .12 * L), r2(1 + .45 * L)], [r2(p + 1.2), r2(1 + .02 * L), r2(.92)]); }
  rows.push([80, 1, 1], [83, .9, .85], [92, .9, .85], [96, 1, 1], [100, 1, 1]);
  return rows;
};
// the whole dot bobs while he laughs (each "ha" squashes him a little)
const CHUCKLE = (() => {
  const rows = [[0, 0, 1, 1], [66, 0, 1, 1]];
  for (let i = 0; i < 5; i++) { const p = 67 + i * 2.4; rows.push([r2(p), -1.6, .98, 1.03], [r2(p + 1.2), .6, 1.03, .97]); }
  rows.push([80, 0, 1, 1], [100, 0, 1, 1]);
  return rows;
})();

// a seeded random per dot, so each gets its own (but repeatable) timings
const rnd = (seed) => { let h = [...seed].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 9); return () => ((h = (h * 1103515245 + 12345) >>> 0) % 10000) / 10000; };

// one frame for all: half its size = the farthest any drawing reaches from its body's middle, plus room for the hop
// (at least 65, the old characters' frame, so the body stays the size the site was laid out for)
const parsed = Object.keys(DOTS).map((name) => {
  const src = fs.readFileSync(`${SRC}/${name}.svg`, 'utf8');
  const roles = DOTS[name].roles;
  const els = src.match(/<(circle|path|polyline|line|ellipse)\b[^>]*\/>/g);
  if (els.length !== roles.length) throw new Error(`${name}: ${els.length} shapes, ${roles.length} roles`);
  const vb = src.match(/viewBox="([^"]+)"/)[1].split(/[\s,]+/).map(Number);
  const dot = els[roles.indexOf('dot')];
  const cx = num(/cx="([\d.]+)"/, dot), cy = num(/cy="([\d.]+)"/, dot), R = num(/ r="([\d.]+)"/, dot);
  const reach = Math.max(cx - vb[0], vb[0] + vb[2] - cx, cy - vb[1], vb[1] + vb[3] - cy);
  return { name, els, cx, cy, R, reach };
});
const H = Math.max(65, Math.ceil(Math.max(...parsed.map((p) => p.reach)) + 6));

// a shape's rough middle x (for left / right brows)
const midX = (e) => {
  const c = num(/cx="([\d.]+)"/, e); if (c != null) return c;
  const x1 = num(/x1="([\d.]+)"/, e), x2 = num(/x2="([\d.]+)"/, e); if (x1 != null) return (x1 + x2) / 2;
  return parseFloat((e.match(/d="M\s*(-?[\d.]+)/) || [, 0])[1]);
};

fs.mkdirSync(OUT, { recursive: true });
for (const { name, els, cx, cy, R } of parsed) {
  const { roles, laugh } = DOTS[name];
  const by = (...r) => els.filter((_, i) => r.includes(roles[i]));
  const fill = (e) => e.replace(/fill:(#[0-9a-f]{3,6})/i, 'fill:var(--dc,$1)');
  const dot = fill(by('dot')[0]);
  const ex = by('eye', 'eyeArc').map(midX);
  const noseX = ex.length === 2 ? (ex[0] + ex[1]) / 2 : cx; // the face mirrors across the middle of its eyes
  const r = rnd(name);
  // which way he looks first: the way his face sits off center, else his own pick
  const dir = Math.abs(noseX - cx) > 2 ? Math.sign(noseX - cx) : (r() < .5 ? -1 : 1);
  const t = { cycle: r2(5.5 + r() * 3.5), wander: r2(6.5 + r() * 3), mood: r2(17 + r() * 4), blink: r2(3.6 + r() * 1.6), delay: r2(r() * 6) };
  const id = `sd-${name}`, d = () => `-${t.delay}s`;
  const eyes = by('eye').map((e) => `<g class="em"><g class="eye">${e}</g></g>`).join('')
    + by('eyeArc').map((e) => `<g class="em"><g class="eye sq">${e}</g></g>`).join('');
  // brows: the one on the side he looks to first is "L"
  const brows = by('brow').sort((a, b) => (midX(a) - midX(b)) * dir);
  const browG = brows.length ? brows.map((b, i) => `<g class="bm ${i === brows.length - 1 ? 'bl' : 'br'}">${b}</g>`).join('') : '';
  const hasBrows = brows.length > 0;
  const mouth = by('mouth', 'mouthFill', 'mouthO').join('');
  const bt = (rows, k = 1) => steps(rows.map(([p, y, rot]) => [p, `transform:translateY(${r2(y * k)}px) rotate(${r2(rot * k)}deg)`]));

  const css = `
#${id}{--ox:${cx}px;--oy:${r2(cy + R)}px}
#${id} *{transform-box:view-box}
#${id} .wander{animation:${id}-wander ${t.wander}s ease-in-out ${d()} infinite}
#${id} .bounce{transform-origin:var(--ox) var(--oy);animation:${id}-hop ${t.cycle}s linear ${d()} infinite}
#${id} .breath{transform-origin:var(--ox) var(--oy);animation:${id}-breath 2.4s ease-in-out ${d()} infinite}
#${id} .chuckle{transform-origin:var(--ox) var(--oy);animation:${id}-chuckle ${t.mood}s ease-in-out ${d()} infinite}
#${id} .hair{transform-origin:${cx}px ${cy}px;animation:${id}-sway ${r2(t.wander * .6)}s ease-in-out ${d()} infinite}
#${id} .lag{transform-box:fill-box;transform-origin:50% 100%;animation:${id}-lag ${t.cycle}s ease-in-out ${d()} infinite}
#${id} .brows .lag,#${id} .stache .lag{animation-name:${id}-lag2}
#${id} .stache .lag{transform-origin:50% 0}
#${id} .gaze{transition:transform .35s cubic-bezier(.3,.7,.4,1)}
#${id} .face{animation:${id}-look ${t.mood}s ease-in-out ${d()} infinite}
#${id} .mir{transform-origin:${r2(noseX)}px ${cy}px;animation:${id}-mir ${t.mood}s step-end ${d()} infinite}
#${id} .jig{animation:${id}-jig ${t.cycle}s ease-in-out ${d()} infinite}
#${id} .bm{transform-box:fill-box;transform-origin:50% 50%}
#${id} .bl{animation:${id}-bl ${t.mood}s ease-in-out ${d()} infinite}
#${id} .br{animation:${id}-br ${t.mood}s ease-in-out ${d()} infinite}
#${id} .gl{animation:${id}-gl ${t.mood}s ease-in-out ${d()} infinite}
#${id} .em{transform-box:fill-box;transform-origin:center;animation:${id}-em ${t.mood}s ease-in-out ${d()} infinite}
#${id} .eye{transform-box:fill-box;transform-origin:center;animation:${id}-blink ${t.blink}s ease-in-out ${d()} infinite}
#${id} .eye.sq{animation-name:${id}-squint}
#${id} .mouth{transform-box:fill-box;transform-origin:50% 15%;animation:${id}-mouth ${t.mood}s ease-in-out ${d()} infinite}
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
@keyframes ${id}-chuckle{${steps(CHUCKLE.map(([p, y, sx, sy]) => [p, `transform:translateY(${y}px) scale(${sx},${sy})`]))}}
#${id}.live .bounce,#${id}.live .lag,#${id}.live .jig{animation:none}
#${id}.live.hop .bounce{animation:${id}-hop1 ${HOP}s linear}
#${id}.live.hop .hair>.lag{animation:${id}-lag1 ${HOP}s ease-in-out}
#${id}.live.hop .brows .lag,#${id}.live.hop .stache .lag{animation:${id}-lag21 ${HOP}s ease-in-out}
#${id}.live.hop .jig{animation:${id}-jig1 ${HOP}s ease-in-out}
#${id}.live{cursor:pointer}
@keyframes ${id}-sway{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}
@keyframes ${id}-look{${steps(LOOK.map(([p, x, y]) => [p, `transform:translate(${r2(x * dir)}px,${y}px)`]))}}
@keyframes ${id}-mir{0%{transform:scaleX(1)}44%{transform:scaleX(-1)}63.5%{transform:scaleX(1)}}
@keyframes ${id}-bl{${bt(BROW_L)}}
@keyframes ${id}-br{${bt(BROW_R)}}
@keyframes ${id}-gl{${steps(BROW_L.map(([p, y]) => [p, `transform:translateY(${r2(Math.min(0, y) * .45)}px)`]))}}
@keyframes ${id}-em{${steps(EYES.map(([p, sx, sy]) => [p, `transform:scale(${sx},${sy})`]))}}
@keyframes ${id}-mouth{${steps(MOUTH(laugh).map(([p, sx, sy]) => [p, `transform:scale(${sx},${sy})`]))}}
@keyframes ${id}-blink{0%,45%,51%,100%{transform:scaleY(1)}48%{transform:scaleY(.1)}}
@keyframes ${id}-squint{0%,45%,51%,100%{transform:scaleY(1)}48%{transform:scaleY(.6)}}
@media (prefers-reduced-motion:reduce){#${id} *{animation:none!important;transition:none!important}}`;

  const out = `<svg id="${id}" xmlns="http://www.w3.org/2000/svg" viewBox="${r2(cx - H)} ${r2(cy - H)} ${2 * H} ${2 * H}" role="img" aria-label="Big Dot">
<style>${css.trim()}</style>
<g class="wander"><g class="breath"><g class="bounce"><g class="chuckle">
${dot}
<g class="hair"><g class="lag">${by('hair').join('')}</g></g>
<g class="gaze"><g class="face"><g class="mir"><g class="jig">
<g class="brows"><g class="lag">${browG}</g></g>
${eyes}
${by('glass').length ? `<g class="${hasBrows ? '' : 'gl'}">${by('glass').join('')}</g>` : ''}
<g class="stache"><g class="lag">${by('stache').join('')}</g></g>
${by('nose').join('')}
<g class="mouth">${mouth}</g>
</g></g></g></g>
</g></g></g></g>
</svg>
`;
  fs.writeFileSync(`${OUT}/${name}.svg`, out);
}
// the list the site reads (scripts/sync-widgets.mjs): one dot per position
fs.writeFileSync(`${OUT}/dots.json`, JSON.stringify(Object.entries(DOTS).map(([name, x]) => ({ name, pos: x.pos })), null, 1) + '\n');
console.log(`${Object.keys(DOTS).length} dots, frame ${2 * H}.`);
