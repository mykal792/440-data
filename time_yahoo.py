#!/usr/bin/env python3
"""time_yahoo.py - how long does a league's history take to come from Yahoo?
Read-only, saves nothing. Results go out as workflow notices. Stops on the first error."""
import json, statistics as st, time
from concurrent.futures import ThreadPoolExecutor
import requests
import yahoo_common as yc

S = [(s["season"], s["league_key"], s["end_week"] if s["finished"] else 16)
     for s in json.load(open("docs/history/seasons.json"))["seasons"]]
TOK = yc.get_token()
SES = requests.Session()
SES.headers["Authorization"] = "Bearer " + TOK

def note(t, m): print("::notice title=%s::%s" % (t, m), flush=True)

def get(path):
    t = time.perf_counter()
    r = SES.get(yc.API + path + "?format=json", timeout=60)
    s = time.perf_counter() - t
    if r.status_code != 200:
        print("::warning::stopped, Yahoo answered %s on %s" % (r.status_code, path)); raise SystemExit(1)
    return s, len(r.content), r.text.count('"week_start"')

def timed(name, paths, workers=1):
    t = time.perf_counter()
    if workers == 1: out = [get(p) for p in paths]
    else:
        with ThreadPoolExecutor(workers) as ex: out = list(ex.map(get, paths))
    wall = time.perf_counter() - t
    o = [x[0] for x in out]
    note(name, "%.1fs total, %d calls, median %.2fs, slowest %.2fs, %.1f MB, %d matchups" %
         (wall, len(out), st.median(o), max(o), sum(x[1] for x in out) / 1e6, sum(x[2] for x in out)))

keys = ",".join(k for _, k, _ in S)
by = {y: k for y, k, _ in S}
weeks = lambda e: ",".join(map(str, range(1, e + 1)))
get("league/%s" % S[-1][1])   # open the connection
timed("A one season standings (2015 2018 2021 2024)", ["league/%s/standings" % by[y] for y in (2015, 2018, 2021, 2024)])
timed("B standings, all seasons, 1 call", ["leagues;league_keys=%s/standings" % keys])
timed("C scores, a call per season", ["league/%s/scoreboard;week=%s" % (k, weeks(e)) for _, k, e in S])
timed("D scores, a call per season, 4 at once", ["league/%s/scoreboard;week=%s" % (k, weeks(e)) for _, k, e in S], 4)
timed("E drafts, a call per season", ["league/%s/draftresults" % k for _, k, _ in S])
timed("F one week of lineups + player points", ["league/%s/teams/roster;week=%d/players/stats;type=week;week=%d" % (by[2024], w, w) for w in (3, 9, 15)])
timed("G everything one at a time", [p for _, k, e in S for p in
      ["league/%s/standings" % k, "league/%s/settings" % k] + ["league/%s/scoreboard;week=%d" % (k, w) for w in range(1, e + 1)]])
