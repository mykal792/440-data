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

star = the season's top scorer at his position (QB/RB/WR/TE) in this league.

pts = the player's fantasy points that whole season in this league's scoring (who it
was a good pick for). A finished season's draft never changes, so seasons already in
the file are kept and only new ones are pulled (use --all to pull everything again).

    python3 pull_drafts.py --dry-run
    python3 pull_drafts.py               # new seasons only
    python3 pull_drafts.py --all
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


def top_scorers(key, token):
    """the season's top scorer at each position in this league (the medalist star)"""
    top = {}
    for pos in ("QB", "RB", "WR", "TE"):
        lg = league(get("league/%s/players;position=%s;sort=PTS;sort_type=season;count=1" % (key, pos), token, tries=2))
        for pw in yc.numbered(yc.find_key((lg or [None])[1:], "players") or {}):
            p = pw.get("player")
            if p:
                top[pos] = yc.merge_meta(p[0] if isinstance(p[0], list) else p).get("player_key")
    return top


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--all", action="store_true", help="pull every season again")
    args = ap.parse_args()

    seasons = load(SEASONS, {}).get("seasons", [])
    have = {s["season"]: s for s in load(OUT, {}).get("seasons", [])} if not args.all else {}
    # a season's draft is final once its picks are in; the live season is re-pulled
    # until it has picks
    todo = [s for s in seasons if not (have.get(s["season"]) or {}).get("picks")]
    if not todo:
        print("Drafts up to date.")
        return

    token = yc.get_token()
    for s in todo:
        mgr = {t["team_key"]: t.get("manager") for t in s.get("teams", [])}
        picks = draft_picks(s["league_key"], token)
        info = player_info(s["league_key"], [p["player_key"] for p in picks], token) if picks else {}
        top = set(top_scorers(s["league_key"], token).values()) if picks and s.get("finished") else set()
        rows = []
        for p in picks:
            i = info.get(p["player_key"], {})
            rows.append({"pick": p["pick"], "round": p["round"], "manager": mgr.get(p["team_key"]),
                         "player": i.get("player", ""), "pos": i.get("pos", ""), "nfl": i.get("nfl", ""),
                         "pts": i.get("pts"), "cost": p["cost"], "star": p["player_key"] in top})
        have[s["season"]] = {"season": s["season"], "picks": rows}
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
