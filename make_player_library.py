# Player library: cuts every player drawing out of the owner's art and keeps ONE per player per uniform
# (NFL team) in docs/nfl-players/, each sized by its gray box (see docs/nfl-players/README.md).
# Sources: docs/medals/rows/<year>.svg (four medal cards, QB RB WR TE), docs/Draft/first-overall/<year>.svg and the
# first-round flip cards (docs/Draft/<year>-first-round-picks.html, the art inside PLAYERS), and any new drawing
# dropped in docs/nfl-players/drawings/ named <player>_<TEAM>_<year>.svg (e.g. josh-allen_BUF_2026.svg). Where a player was drawn
# more than once in the same uniform, the newest drawing is kept.
# Needs node + playwright (cut_players.cjs). Run: python3 make_player_library.py  (re-run after adding art).
import json, re, os, sys, shutil, subprocess, tempfile, glob
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, 'docs'); DEST = os.path.join(D, 'nfl-players')
OUT = tempfile.mkdtemp()
for f in sorted(glob.glob(f'{D}/medals/rows/*.svg')):
    subprocess.run(['node', os.path.join(HERE, 'cut_players.cjs'), f, f'{OUT}/m' + os.path.basename(f)[:-4]], check=True, stdout=subprocess.DEVNULL)
for f in sorted(glob.glob(f'{D}/Draft/first-overall/*.svg')):
    subprocess.run(['node', os.path.join(HERE, 'cut_players.cjs'), f, f'{OUT}/n' + os.path.basename(f)[:-4]], check=True, stdout=subprocess.DEVNULL)
import base64
FR = []  # first-round cards: (name, year, pos, team, cut file)
for f in sorted(glob.glob(f'{D}/Draft/*-first-round-picks.html')):
    y = int(os.path.basename(f)[:4]); h = open(f).read()
    i = h.find('const PLAYERS = ['); blk = h[i:h.find('\n];', i)]
    for b in re.split(r'\n  \{', blk)[1:]:
        g = lambda k: (re.search(rf"\b{k}: '([^']*)'", b) or [None, None])[1]
        if not g('art'): continue
        name = re.sub(r'\\u2019|’', "'", g('fullName')); fn = f"{OUT}/fr{y}-{g('pick').replace('.', '')}"
        open(fn + '.svg', 'w').write(base64.b64decode(g('art').split(',', 1)[1]).decode())
        subprocess.run(['node', os.path.join(HERE, 'cut_players.cjs'), fn + '.svg', fn], check=True, stdout=subprocess.DEVNULL)
        FR.append((name, y, g('position'), g('team'), os.path.basename(fn) + '-0.svg'))
import datetime
NEW = []  # the owner's new drawings: (name, year, team, cut file)
for f in sorted(glob.glob(f'{DEST}/drawings/*.svg')):
    parts = os.path.basename(f)[:-4].split('_')
    if len(parts) < 2: print('skip (name it <player>_<TEAM>_<year>.svg):', f); continue
    y = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else datetime.date.today().year
    fn = f'{OUT}/d{len(NEW)}'
    subprocess.run(['node', os.path.join(HERE, 'cut_players.cjs'), f, fn], check=True, stdout=subprocess.DEVNULL)
    if not os.path.exists(fn + '-0.svg'): print('skip (no gray box found):', f); continue
    NEW.append((parts[0], y, parts[1].upper(), os.path.basename(fn) + '-0.svg'))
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
for f in glob.glob(f'{DEST}/*.svg'): os.remove(f)  # rebuilt from the art every run
seen = []  # every drawing found: (name, year, source, cut file, pos, team)
for y in sorted(med):
    for i, pos in enumerate(['QB', 'RB', 'WR', 'TE']):
        m = med[y].get(pos)
        if m and os.path.exists(f'{OUT}/m{y}-{i}.svg'): seen.append((m['player'], int(y), 'medal', f'm{y}-{i}.svg', pos, m.get('team')))
for y, picks in sorted(drafts.items()):
    if os.path.exists(f'{OUT}/n{y}-0.svg'):
        p = next(p for p in picks if p['pick'] == 1); seen.append((p['player'], int(y), 'no1', f'n{y}-0.svg', p['pos'], p['nfl']))
for name, y, pos, team, fn in FR: seen.append((name, y, 'first-round', fn, pos, team))
known = {slug(x[0]): x for x in seen}
# a player with no other art: his name + position from any season's draft (newest first), else the file name
drafted = {}
for y, picks in sorted(drafts.items()):
    for p in picks: drafted[slug(p['player'])] = (p['player'], p['pos'])
for k, y, team, fn in NEW:
    x = known.get(slug(k)); dp = drafted.get(slug(k))
    name = x[0] if x else dp[0] if dp else k.replace('-', ' ').title()
    seen.append((name, y, 'drawing', fn, x[4] if x else dp[1] if dp else None, team))
# docs/nfl-players/looks.json: players redrawn in the SAME uniform with a new look (hair): {"<slug>": {"<year>": "note"}}
# = drawings from that year on are a new look, kept as well. Anything else in one uniform = one drawing (newest).
LOOKS = json.load(open(f'{DEST}/looks.json')) if os.path.exists(f'{DEST}/looks.json') else {}
order = {'medal': 0, 'no1': 1, 'first-round': 2, 'drawing': 3}
lib = {}
for name, y, src, fn, pos, team in sorted(seen, key=lambda x: (x[1], order[x[2]])):
    p = lib.setdefault(slug(name), {'name': name, 'pos': pos, 'uniforms': {}})
    new = [int(a) for a in LOOKS.get(slug(name), {}) if not a.startswith('_') and int(a) <= y]
    look = max(new) if new else 0  # a new look (hair) from that year on counts as its own drawing
    u = p['uniforms'].setdefault((team, look), {'team': team, 'seen': []})
    u['seen'].append({'year': y, 'from': src}); u['_cut'] = fn  # newest drawing in this uniform wins
for k, p in lib.items():
    us = sorted(p['uniforms'].values(), key=lambda u: u['seen'][-1]['year'])
    for n, u in enumerate(reversed(us)):  # newest = <player>.svg, older uniforms <player>-<team>.svg,
        same = [v for v in us if v['team'] == u['team']]  # an older look in the same uniform <player>-<team>-<year>.svg
        u['file'] = f'{k}.svg' if n == 0 else f'{k}-{u["team"].lower()}' + (f'-{u["seen"][-1]["year"]}' if len(same) > 1 else '') + '.svg'
        open(f'{DEST}/{u["file"]}', 'w').write(tidy(open(f'{OUT}/{u.pop("_cut")}').read(), 'p-' + u['file'][:-4]))
    p['file'] = us[-1]['file']; p['uniforms'] = us
json.dump({'_note': 'Player drawing library: one drawing per player per uniform. players.<slug>.file = his newest look; uniforms[] = each team he was drawn in, with every place (year, from: medal / no1 / first-round) he appears. Every file: viewBox -15 -60 130 156; the gray box is x 0-100, y 0 to about 94 (100 units wide), so every player is drawn at the same scale whatever his hair. Hair/helmet may rise above y 0. Ids are prefixed per file, so files can be inlined together. See README.md.',
           'box': {'x': 0, 'y': 0, 'w': 100, 'h': 94.2}, 'view': [-15, -60, 130, 156],
           'players': dict(sorted(lib.items()))}, open(f'{DEST}/players.json', 'w'), indent=1)
print(len(lib), 'players', sum(len(p['uniforms']) for p in lib.values()), 'drawings from', len(seen), 'found')
shutil.rmtree(OUT)
