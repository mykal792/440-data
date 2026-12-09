# Player library: cuts every player drawing out of the owner's art and saves one file per player per year
# in docs/players/, each sized by its gray box (see docs/players/README.md).
# Sources: docs/medals/rows/<year>.svg (four medal cards, QB RB WR TE) and docs/Draft/first-overall/<year>.svg.
# Needs node + playwright (cut_players.cjs). Run: python3 make_player_library.py  (re-run after adding art).
import json, re, os, sys, shutil, subprocess, tempfile, glob
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, 'docs'); DEST = os.path.join(D, 'players')
OUT = tempfile.mkdtemp()
for f in sorted(glob.glob(f'{D}/medals/rows/*.svg')):
    subprocess.run(['node', os.path.join(HERE, 'cut_players.cjs'), f, f'{OUT}/m' + os.path.basename(f)[:-4]], check=True, stdout=subprocess.DEVNULL)
for f in sorted(glob.glob(f'{D}/Draft/first-overall/*.svg')):
    subprocess.run(['node', os.path.join(HERE, 'cut_players.cjs'), f, f'{OUT}/n' + os.path.basename(f)[:-4]], check=True, stdout=subprocess.DEVNULL)
med = json.load(open(f'{D}/history/medals.json'))['seasons']
drafts = {s['season']: s['picks'] for s in json.load(open(f'{D}/history/drafts.json'))['seasons']}
def slug(n): return re.sub(r'[^a-z0-9]+', '-', n.lower().replace("'", '').replace('.', '')).strip('-')
def tidy(svg, pre):
    m = re.search(r'<defs>(.*?)</defs>', svg, re.S)
    body = svg.replace(m.group(0), '') if m else svg
    defs = {}
    if m:
        for d in re.finditer(r'<(clipPath|linearGradient|radialGradient|mask|pattern|filter|symbol|path|g)\b[^>]*\bid="([^"]+)".*?</\1>', m.group(1), re.S):
            defs[d.group(2)] = d.group(0)
    refs = lambda s: set(re.findall(r'(?:url\(#|href="#)([^)"]+)', s))
    need, todo = set(), refs(body)
    while todo:
        i = todo.pop()
        if i in need or i not in defs: continue
        need.add(i); todo |= refs(defs[i])
    keep = ''.join(v for k, v in defs.items() if k in need)
    s = body.replace('>', '><defs>' + keep + '</defs>', 1) if keep else body
    s = re.sub(r'\bid="([^"]+)"', lambda x: f'id="{pre}-{x.group(1)}"', s)
    s = re.sub(r'url\(#([^)]+)\)', lambda x: f'url(#{pre}-{x.group(1)})', s)
    s = re.sub(r'href="#([^"]+)"', lambda x: f'href="#{pre}-{x.group(1)}"', s)
    return s
os.makedirs(DEST, exist_ok=True)
for f in glob.glob(f'{DEST}/*.svg'): os.remove(f)
lib = {}
def add(name, year, src, file, pos, team, extra):
    k = slug(name); fn = f'{k}-{year}' + ('' if src == 'medals' else '-no1') + '.svg'
    svg = tidy(open(f'{OUT}/{file}').read(), f'p-{k}-{year}' + ('' if src == 'medals' else 'n'))
    open(f'{DEST}/{fn}', 'w').write(svg)
    p = lib.setdefault(k, {'name': name, 'drawings': []})
    p['drawings'].append({'year': int(year), 'file': fn, 'pos': pos, 'team': team, 'source': src, **extra})
for y in sorted(med):
    for i, pos in enumerate(['QB', 'RB', 'WR', 'TE']):
        m = med[y].get(pos)
        if not m or not os.path.exists(f'{OUT}/m{y}-{i}.svg'): print('skip', y, pos); continue
        add(m['player'], y, 'medals', f'm{y}-{i}.svg', pos, m.get('team'), {})
for y, picks in sorted(drafts.items()):
    if not os.path.exists(f'{OUT}/n{y}-0.svg'): continue
    p = next(p for p in picks if p['pick'] == 1)
    add(p['player'], y, 'no1', f'n{y}-0.svg', p['pos'], p['nfl'], {})
for p in lib.values():
    p['drawings'].sort(key=lambda d: (d['year'], d['source']))
    p['file'] = p['drawings'][-1]['file']  # newest drawing = the default look
json.dump({'_note': 'Player drawing library. Every file: viewBox -15 -60 130 156; the gray box is x 0-100, y 0 to about 94 (100 units wide), so every player is drawn at the same scale whatever his hair. Hair/helmet may rise above y 0. Ids are prefixed per file, so files can be inlined together. See README.md.',
           'box': {'x': 0, 'y': 0, 'w': 100, 'h': 94.2}, 'view': [-15, -60, 130, 156],
           'players': dict(sorted(lib.items()))}, open(f'{DEST}/players.json', 'w'), indent=1)
print(len(lib), 'players', sum(len(p['drawings']) for p in lib.values()), 'drawings')
shutil.rmtree(OUT)
