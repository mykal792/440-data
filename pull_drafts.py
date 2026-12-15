#!/usr/bin/env python3
"""
pull_drafts.py - every draft pick of every season, for the profiles' DRAFT drawer.

For each season in docs/history/seasons.json (its league key and team -> manager map):

    league/<key>/draftresults                          -> pick, round, team, player key
    league/<key>/players;player_keys=a,b,.../stats     -> name, position, NFL team, season points

Writes docs/history/drafts.json:

    {"updated": "...", "seasons": [{"season": 2013, "picks": [
        {"pick": 1, "round": 1, "manager": "schilling", "player": "Adrian Peterson",
         "pos": "RB", "nfl": "MIN", "pts": 211.4, "cost": null, "star": false}, ...]}]}

star = the season's top scorer at his position (QB/RB/WR/TE) over the league's fantasy weeks (the MEDALS
tab). medalists = those four per season. --medalists redoes just the stars.

pts = the player's fantasy points that whole season in this league's scoring (who it
was a good pick for). A finished season's draft never changes, so seasons already in
the file are kept and only new ones are pulled (use --all to pull everything again).

    python3 pull_drafts.py --dry-run
    python3 pull_drafts.py               # new seasons only
    python3 pull_drafts.py --all
    python3 pull_drafts.py --points --every 30   # the season going on: fresh season points

--points re-pulls each pick's season points for the season still going (its draft is in the
file but the points froze on the day it was pulled). It runs in live-update.yml, at most once
every --every minutes (the time is kept as "points_at" in the file), about 8 Yahoo calls. The
Dot Pot page's Big Dots race and the draft grades read these points. It stops after the last
fantasy week, so week 18 never counts.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yahoo_common as yc

REPO = Path(__file__).resolve().parent
SEASONS = REPO / "docs" / "history" / "seasons.json"
OUT = REPO / "docs" / "history" / "drafts.json"
OVERRIDES = REPO / "docs" / "history" / "medalists-overrides.json"   # the commish's MEDALS tab wins


def load(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def get(path, token, tries=3):
    """Yahoo GET with retries; None when Yahoo keeps failing (it 500s now and then)"""
    import time
    import requests
    for i in range(tries):
        try:
            r = requests.get(yc.API + path + "?format=json", headers={"Authorization": "Bearer " + token}, timeout=30)
            if r.status_code == 200:
                return r.json()
            print("  Yahoo %s for %s (try %d)" % (r.status_code, path[:90], i + 1))
        except Exception as e:
            print("  %s for %s (try %d)" % (e, path[:90], i + 1))
        time.sleep(2 + 3 * i)
    return None


def league(payload):
    lg = (payload or {}).get("fantasy_content", {}).get("league")
    return lg if isinstance(lg, list) else []


def draft_picks(key, token):
    lg = league(get("league/%s/draftresults" % key, token))
    dr = yc.find_key(lg[1:], "draft_results") or {}
    out = []
    for item in yc.numbered(dr):
        d = yc.merge_meta(item.get("draft_result") or {})
        if not d.get("player_key"):
            continue                                   # an un-made pick (draft not run yet)
        out.append({"pick": int(d.get("pick", 0)), "round": int(d.get("round", 0)),
                    "team_key": d.get("team_key", ""), "player_key": d["player_key"],
                    "cost": int(d["cost"]) if str(d.get("cost", "")).isdigit() else None})
    return sorted(out, key=lambda p: p["pick"])


def player_info(key, pkeys, token):
    info = {}
    for i in range(0, len(pkeys), 25):
        chunk = pkeys[i:i + 25]
        lg = league(get("league/%s/players;player_keys=%s/stats" % (key, ",".join(chunk)), token))
        if not lg:                                 # one bad player can 500 a batch: go in fives,
            for j in range(0, len(chunk), 5):      # then one by one, then names without points
                info.update(player_info_small(key, chunk[j:j + 5], token))
            continue
        info.update(parse_players(lg))
    return info


def player_info_small(key, keys, token):
    lg = league(get("league/%s/players;player_keys=%s/stats" % (key, ",".join(keys)), token, tries=2))
    if lg:
        return parse_players(lg)
    if len(keys) > 1:
        out = {}
        for k in keys:
            out.update(player_info_small(key, [k], token))
        return out
    lg = league(get("league/%s/players;player_keys=%s" % (key, keys[0]), token, tries=2))
    return parse_players(lg) if lg else {}


def parse_players(lg):
    info = {}
    if True:
        for pw in yc.numbered(yc.find_key(lg[1:], "players") or {}):
            p = pw.get("player")
            if not p:
                continue
            meta = yc.merge_meta(p[0] if isinstance(p[0], list) else p)
            name = meta.get("name") or {}
            pts = yc.find_key(p[1:], "player_points") or {}
            info[meta.get("player_key")] = {
                "player": yc.clean(name.get("full") or ""),
                "pos": meta.get("display_position") or meta.get("primary_position") or "",
                "nfl": (meta.get("editorial_team_abbr") or "").upper(),
                "pts": round(yc.fnum(pts.get("total")), 2) if pts else None,
            }
    return info


def medalists(key, last_week, token):
    """each position's top scorer over the league's fantasy weeks (1 to the season's last
    fantasy week: 16 through 2020, 17 from 2021; never the NFL weeks after) - the MEDALS
    tab. The top eight by season total at each position have those weeks added up."""
    cand = {}
    for pos in ("QB", "RB", "WR", "TE"):
        lg = league(get("league/%s/players;position=%s;sort=PTS;sort_type=season;count=8/stats" % (key, pos), token, tries=2))
        for k, v in (parse_players(lg) if lg else {}).items():
            cand[k] = dict(v, pos=pos, wk=0.0)
    if not cand:
        return {}
    if True:
        keys = list(cand)
        for w in range(1, last_week + 1):
            for i in range(0, len(keys), 25):
                lg = league(get("league/%s/players;player_keys=%s/stats;type=week;week=%d" % (key, ",".join(keys[i:i + 25]), w), token, tries=2))
                for k, v in (parse_players(lg) if lg else {}).items():
                    if k in cand:
                        cand[k]["wk"] += v.get("pts") or 0
    out = {}
    for k, v in cand.items():
        if v["pos"] not in out or v["wk"] > out[v["pos"]]["pts"]:
            out[v["pos"]] = {"key": k, "player": v["player"], "pts": round(v["wk"], 2)}
    return out


WEEKLY = REPO / "docs" / "history" / "weekly"     # <season>.json: league points by week, for draft_value.py
POOL = {"QB": 30, "RB": 60, "WR": 60, "TE": 30, "K": 20, "DEF": 20}   # top N by season points at each position


def weekly_points(s, token):
    """every drafted player + the top players at each position (enough to find the replacement level):
    this league's points for each fantasy week 1..end_week -> docs/history/weekly/<season>.json
        {"season": 2021, "end_week": 17, "players": {"30121": {"name": .., "pos": "RB", "pts": [w1, w2, ..]}}}
    keyed by the Yahoo player id (the number after .p.), which nflverse's rosters carry as yahoo_id"""
    key, last = s["league_key"], s.get("end_week") or 16
    cand = {}
    for p in draft_picks(key, token):
        cand[p["player_key"]] = None
    for pos, n in POOL.items():
        for start in range(0, n, 25):
            lg = league(get("league/%s/players;position=%s;sort=PTS;sort_type=season;start=%d;count=%d/stats"
                            % (key, pos, start, min(25, n - start)), token, tries=3))
            for k in (parse_players(lg) if lg else {}):
                cand[k] = None
    keys = list(cand)
    players = {}
    for i in range(0, len(keys), 25):
        lg = league(get("league/%s/players;player_keys=%s" % (key, ",".join(keys[i:i + 25])), token, tries=3))
        for k, v in (parse_players(lg) if lg else {}).items():
            players[k] = {"name": v["player"], "pos": (v["pos"] or "").split(",")[0], "pts": [None] * last}
    for w in range(1, last + 1):
        for i in range(0, len(keys), 25):
            chunk = keys[i:i + 25]
            lg = league(get("league/%s/players;player_keys=%s/stats;type=week;week=%d" % (key, ",".join(chunk), w), token, tries=3))
            got = parse_players(lg) if lg else player_info_small_week(key, chunk, w, token)
            for k, v in got.items():
                if k in players:
                    players[k]["pts"][w - 1] = v.get("pts") or 0
        print("  %d week %d" % (s["season"], w))
    out = {"season": s["season"], "end_week": last,
           "players": {k.split(".p.")[-1]: v for k, v in players.items()}}
    WEEKLY.mkdir(parents=True, exist_ok=True)
    (WEEKLY / ("%d.json" % s["season"])).write_text(json.dumps(out, separators=(",", ":")) + "\n")
    miss = sum(1 for v in players.values() if None in v["pts"])
    print("%d: %d players, weeks 1-%d%s" % (s["season"], len(players), last, (", %d with a gap" % miss) if miss else ""))


def fill_weekly(s, token):
    """refetch only the weeks Yahoo didn't answer (it rate-limits long pulls with 999s)"""
    f = WEEKLY / ("%d.json" % s["season"])
    d = json.loads(f.read_text())
    game = s["league_key"].split(".l.")[0]
    todo = {}
    for yid, p in d["players"].items():
        for i, x in enumerate(p["pts"]):
            if x is None:
                todo.setdefault(i + 1, []).append(yid)
    import time
    for w, ids in sorted(todo.items()):
        keys = ["%s.p.%s" % (game, y) for y in ids]
        for i in range(0, len(keys), 25):
            got = player_info_small_week(s["league_key"], keys[i:i + 25], w, token)
            for k, v in got.items():
                y = k.split(".p.")[-1]
                if y in d["players"]:
                    d["players"][y]["pts"][w - 1] = v.get("pts") or 0
            time.sleep(1)
    f.write_text(json.dumps(d, separators=(",", ":")) + "\n")
    left = sum(x is None for p in d["players"].values() for x in p["pts"])
    print("%d: filled; %d gaps left" % (s["season"], left))


def player_info_small_week(key, keys, w, token):
    out = {}
    for j in range(0, len(keys), 5):
        lg = league(get("league/%s/players;player_keys=%s/stats;type=week;week=%d" % (key, ",".join(keys[j:j + 5]), w), token, tries=2))
        if lg:
            out.update(parse_players(lg))
    return out


def refresh_points(have, seasons, every, dry_run):
    """fresh season points for every pick of the season still going (matched by pick number)"""
    import datetime as dt
    data = load(OUT, {})
    last = data.get("points_at")
    if last and every:
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        if age < dt.timedelta(minutes=every):
            print("Draft points pulled %d min ago; next after %d." % (age.total_seconds() // 60, every))
            return
    live = [s for s in seasons if not s.get("finished") and (have.get(s["season"]) or {}).get("picks")]
    if not live:
        print("No season going with a draft in the file.")
        return
    token = yc.get_token()
    changed = 0
    for s in live:
        end = s.get("end_week") or 17
        try:
            wk = yc.current_week(token)
        except Exception as e:
            print("%d: current week unknown (%s), skipped" % (s["season"], e))
            continue
        if wk > end:                              # past the fantasy weeks: Yahoo's total would add week 18
            print("%d: week %d is past the fantasy weeks (%d), points kept" % (s["season"], wk, end))
            continue
        picks = draft_picks(s["league_key"], token)
        info = player_info(s["league_key"], [p["player_key"] for p in picks], token) if picks else {}
        by_pick = {p["pick"]: info.get(p["player_key"], {}).get("pts") for p in picks}
        n = 0
        for r in have[s["season"]]["picks"]:
            v = by_pick.get(r["pick"])
            if v is not None and v != r.get("pts"):
                r["pts"] = v
                n += 1
        changed += n
        print("%d: %d of %d picks' points changed (week %d)" % (s["season"], n, len(picks), wk))
    if dry_run:
        return
    now = yc.now_iso()
    out = {"updated": now, "points_at": now,
           "seasons": [have[k] for k in sorted(have)]}
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print("Wrote %s" % OUT)


def apply_overrides(season, med):
    """swap in the commish's medalist where the MEDALS tab differs from the computed one"""
    for pos, name in (load(OVERRIDES, {}).get(str(season)) or {}).items():
        med[pos] = {"key": None, "player": name, "pts": None, "override": True}
    return med


def season_teams(rows, season):
    """the NFL team each pick played for that season (Yahoo only knows a player's team today):
    nflverse weekly stats, the first week he played; a defence by its name that year"""
    import nflverse_lines as nv
    first = {}
    for r in nv.fetch_csv("stats_player/stats_player_week_%d.csv" % season):
        if r.get("season_type", "REG") != "REG":
            continue
        nm, wk = nv.norm(r.get("player_display_name") or r.get("player_name")), int(r["week"])
        if nm and (nm not in first or wk < first[nm][0]):
            first[nm] = (wk, r.get("team") or r.get("recent_team") or "")
    codes = {r["team"] for r in nv.fetch_csv("stats_team/stats_team_week_%d.csv" % season)}
    def show(c):                            # nflverse uses today's codes; the league knew the old ones
        if c in ("LA", "LAR", "STL"):
            return "STL" if season <= 2015 else "LAR"
        if c in ("LAC", "SD"):
            return "SD" if season <= 2016 else "LAC"
        if c in ("LV", "OAK"):
            return "OAK" if season <= 2019 else "LV"
        return c
    fixed = 0
    for r in rows:
        if r["pos"] in ("DEF", "DST"):
            opts = nv.TEAMS.get(str(r["player"]).upper(), [])
            hit = [c for c in opts if c in codes]
            team = hit[0] if hit else None
        else:
            team = (first.get(nv.norm(nv.ALIAS.get(r["player"].upper(), r["player"]))) or (0, None))[1]
        if team and show(team) != r["nfl"]:
            r["nfl"] = show(team); fixed += 1
    return fixed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--all", action="store_true", help="pull every season again")
    ap.add_argument("--medalists", action="store_true", help="only redo the medalist stars of the seasons in the file")
    ap.add_argument("--teams", action="store_true", help="only redo each pick's NFL team that season (nflverse)")
    ap.add_argument("--weekly", action="store_true", help="pull each finished season's weekly league points (draft value)")
    ap.add_argument("--points", action="store_true", help="fresh season points for the season going on")
    ap.add_argument("--every", type=int, default=0, help="with --points: skip if pulled less than this many minutes ago")
    args = ap.parse_args()

    seasons = load(SEASONS, {}).get("seasons", [])
    have = {s["season"]: s for s in load(OUT, {}).get("seasons", [])} if not args.all else {}
    # a season's draft is final once its picks are in; the live season is re-pulled
    # until it has picks
    if args.weekly:
        token = yc.get_token()
        for s in seasons:
            f = WEEKLY / ("%d.json" % s["season"])
            if s.get("finished") and f.exists() and '"pts":[' in f.read_text() and "null" in f.read_text():
                fill_weekly(s, token)
        for s in seasons:
            if not s.get("finished") or ((WEEKLY / ("%d.json" % s["season"])).exists() and not args.all):
                continue
            weekly_points(s, token)
            token = yc.get_token()      # refresh: a full pull runs long
        return
    if args.points:
        refresh_points(have, seasons, args.every, args.dry_run)
        return
    if args.teams:
        for k in sorted(have):
            try:
                print("%d: %d teams changed" % (k, season_teams(have[k]["picks"], k)))
            except Exception as e:
                print("%d: teams skipped (%s)" % (k, e))
        if not args.dry_run:
            OUT.write_text(json.dumps({"updated": yc.now_iso(), "seasons": [have[k] for k in sorted(have)]}, separators=(",", ":")) + "\n")
            print("Wrote %s" % OUT)
        return
    if args.medalists:
        token = yc.get_token()
        for s in seasons:
            h = have.get(s["season"])
            if not h or not s.get("finished"):
                continue
            med = apply_overrides(s["season"], medalists(s["league_key"], s.get("end_week") or 16, token))
            h["medalists"] = med
            names = {m["player"] for m in med.values()}
            for r in h["picks"]:
                r["star"] = r["player"] in names
            print("%d medalists: %s" % (s["season"], ", ".join("%s %s %.1f" % (p, m["player"], m["pts"]) for p, m in sorted(med.items()))))
        out = {"updated": yc.now_iso(), "seasons": [have[k] for k in sorted(have)]}
        if not args.dry_run:
            OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
            print("Wrote %s" % OUT)
        return
    todo = [s for s in seasons if not (have.get(s["season"]) or {}).get("picks")]
    if not todo:
        print("Drafts up to date.")
        return

    token = yc.get_token()
    for s in todo:
        mgr = {t["team_key"]: t.get("manager") for t in s.get("teams", [])}
        picks = draft_picks(s["league_key"], token)
        info = player_info(s["league_key"], [p["player_key"] for p in picks], token) if picks else {}
        med = apply_overrides(s["season"], medalists(s["league_key"], s.get("end_week") or 16, token)) if picks and s.get("finished") else {}
        top = {m["key"] for m in med.values() if m.get("key")}
        top_names = {m["player"] for m in med.values() if not m.get("key")}
        rows = []
        for p in picks:
            i = info.get(p["player_key"], {})
            rows.append({"pick": p["pick"], "round": p["round"], "manager": mgr.get(p["team_key"]),
                         "player": i.get("player", ""), "pos": i.get("pos", ""), "nfl": i.get("nfl", ""),
                         "pts": i.get("pts"), "cost": p["cost"], "star": p["player_key"] in top or i.get("player") in top_names})
        try:
            season_teams(rows, s["season"])
        except Exception as e:
            print("  teams from nflverse skipped (%s)" % e)
        have[s["season"]] = {"season": s["season"], "medalists": med, "picks": rows}
        unmatched = sum(1 for r in rows if not r["manager"])
        print("%d: %d picks, %d rounds%s. First: %s" % (
            s["season"], len(rows), max([r["round"] for r in rows] or [0]),
            (", %d with no manager" % unmatched) if unmatched else "",
            ("%s -> %s" % (rows[0]["player"], rows[0]["manager"])) if rows else "-"))

    out = {"updated": yc.now_iso(), "seasons": [have[k] for k in sorted(have)]}
    if args.dry_run:
        print(json.dumps(out)[:1500])
        return
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print("Wrote %s" % OUT)


if __name__ == "__main__":
    main()
