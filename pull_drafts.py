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
    args = ap.parse_args()

    seasons = load(SEASONS, {}).get("seasons", [])
    have = {s["season"]: s for s in load(OUT, {}).get("seasons", [])} if not args.all else {}
    # a season's draft is final once its picks are in; the live season is re-pulled
    # until it has picks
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
