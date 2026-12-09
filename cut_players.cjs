// Cut every player drawing out of an SVG (a season panel or a single drawing), sized by its gray box.
// usage: node cut_players.cjs <svgfile> <outprefix>   (make_player_library.py runs it for every panel)
// Writes <outprefix>-<n>.svg (n = 0.. left to right). Each output: viewBox -15 -60 130 156,
// the gray box at x 0..100, y 0..~94 (scaled so the box is 100 wide).
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const [file, prefix] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1200, height: 800 } });
  const src = fs.readFileSync(file, 'utf8');
  await p.setContent(`<html><body style="margin:0">${src.replace(/<\?xml[^>]*\?>/, '')}</body></html>`);
  const res = await p.evaluate(() => {
    const svg = document.querySelector('svg');
    const vb = svg.viewBox.baseVal;
    // render 1:1 in user units
    svg.setAttribute('width', vb.width); svg.setAttribute('height', vb.height); svg.style.display = 'block';
    const o = svg.getBoundingClientRect();
    const R = (e) => { const r = e.getBoundingClientRect(); return { x: r.x - o.x + vb.x, y: r.y - o.y + vb.y, w: r.width, h: r.height }; };
    const rgb = (e) => (getComputedStyle(e).fill.match(/\d+/g) || []).map(Number);
    // leaves of the drawing = direct children of the deepest group that holds the most elements
    let host = svg; for (;;) { const kids = [...host.children].filter((k) => k.tagName !== 'defs'); if (kids.length === 1 && kids[0].tagName === 'g' && !kids[0].getAttribute('clip-path') && !kids[0].getAttribute('transform')) host = kids[0]; else break; }
    const els = [...host.children].filter((k) => k.tagName !== 'defs');
    const isGray = (e) => { const c = rgb(e); const r = R(e); return c.length === 3 && Math.abs(c[0] - 229) <= 3 && Math.abs(c[1] - 230) <= 3 && Math.abs(c[2] - 231) <= 3 && r.w > 60 && r.h > 60 && r.w < 400; };
    const boxes = els.map((e, i) => [e, i]).filter(([e]) => isGray(e)).map(([e, i]) => ({ i, ...R(e) })).sort((a, b) => a.x - b.x);
    const isCard = (e) => { const r = R(e); const c = rgb(e); return (e.tagName === 'rect' || e.tagName === 'path') && c.join() === '255,255,255' && r.w > 180 && r.h > 300; };
    const out = boxes.map((B) => {
      // the elements of this card: everything whose box sits in the drawing's area
      const X0 = B.x - 0.15 * B.w, X1 = B.x + 1.15 * B.w, Y0 = B.y - 0.6 * B.w, Y1 = B.y + B.h + 2;
      const ribbons = els.filter((e) => { const r = R(e); const c = rgb(e); return r.w > B.w * 1.1 && r.w < 260 && r.h < 70 && r.y + r.h < B.y + 5 && r.x < X1 && r.x + r.w > X0 && c.length === 3 && c.join() !== '255,255,255'; }).map(R);
      const inRib = (r) => ribbons.some((q) => r.x + r.w / 2 > q.x && r.x + r.w / 2 < q.x + q.w && r.y + r.h / 2 > q.y && r.y + r.h / 2 < q.y + q.h);
      const keep = els.filter((e) => {
        if (isCard(e)) return false;
        const r = R(e);
        if (r.w === 0 && r.h === 0) return false;
        if (r.w > B.w * 1.6) return false;
        // in the drawing's area: starts above the box's bottom (the name under the box is left out), inside
        // the head room over the box; jersey pieces run past the box but are clipped to it
        if (r.y >= B.y + B.h - 2 || r.y < Y0 || r.x + r.w < B.x || r.x > B.x + B.w) return false;
        const clipped = (x) => x.getAttribute('clip-path') || /clip-path/.test(x.getAttribute('style') || '');
        if (!(clipped(e) || [...e.querySelectorAll('*')].some(clipped)) && (r.x < X0 || r.x + r.w > X1 || r.y + r.h > Y1)) return false;
        if (inRib(r)) return false;
        return true;
      });
      // pieces wholly above the box (labels like "1.01", position pills) are kept only when they touch the
      // drawing: grow from what overlaps the box, adding head-room pieces that overlap something kept
      const hit = (a, c) => a.x < c.x + c.w && c.x < a.x + a.w && a.y < c.y + c.h && c.y < a.y + a.h;
      const inBox = keep.filter((e) => R(e).y + R(e).h > B.y + 1);
      let rest = keep.filter((e) => !inBox.includes(e)), grew = true;
      while (grew) { grew = false; rest = rest.filter((e) => { if (inBox.some((k) => hit(R(k), R(e)))) { inBox.push(e); grew = true; return false; } return true; }); }
      keep.splice(0, keep.length, ...keep.filter((e) => inBox.includes(e)));
      const top = Math.min(...keep.map((e) => R(e).y));
      return { box: B, html: keep.map((e) => e.outerHTML).join(''), n: keep.length, headroom: (B.y - top) / B.w };
    });
    const defs = svg.querySelector('defs');
    return { out, defs: defs ? defs.outerHTML : '' };
  });
  res.out.forEach((c, n) => {
    const k = 100 / c.box.w;
    const H = 156;
    const s = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="-15 -60 130 ${H}">${res.defs}<g transform="scale(${k.toFixed(5)}) translate(${(-c.box.x).toFixed(3)} ${(-c.box.y).toFixed(3)})">${c.html}</g></svg>\n`;
    fs.writeFileSync(`${prefix}-${n}.svg`, s);
    console.log(`${prefix}-${n}`, c.n, 'box', c.box.w.toFixed(1), 'x', c.box.h.toFixed(1), 'head', c.headroom.toFixed(2), 'kb', (s.length / 1024).toFixed(0));
  });
  await b.close();
})();
