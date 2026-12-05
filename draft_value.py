#!/usr/bin/env python3
"""
draft_value.py - the Draft Value Score of every pick (the commish's method, "440 and Friends
Draft Value Score"), written into docs/history/drafts.json for the profiles' DRAFT drawer.

Inputs: docs/history/weekly/<season>.json (pull_drafts.py --weekly: this league's points for
each fantasy week, for every drafted player and the top players at each position) and nflverse
(weekly rosters with each player's yahoo_id, game logs, injury reports, schedules).

  1. Replacement level R (points per game) per position and season: rank players who played
     at least MIN_G games by points per game; R = the 12th QB / TE / K / DEF, the 30th RB / WR.
  2. Actual VORP = (P - R) x G   P = points per game, G = games played in fantasy weeks
     1..end_week (16 through 2020, 17 after; never week 18). G = 0 -> 0. Can be negative.
  3. Expected VORP E for an overall pick = the average VORP of the picks within +/- WINDOW
     overall picks in the OTHER finished seasons (smoothed, and a season never sets its own bar).
  4. DVS = VORP - E.  Injury-adjusted DVS = VORP - E x (S - I) / S, S = the team's games in the
     window (byes out), I = games missed hurt (injured reserve / PUP / NFI, or Out / Doubtful on
     the injury report). Suspensions, benchings, being cut: no relief.

Each pick gets: g, s, inj, ppg, vorp (floored at 0, see FLOOR), vraw, exp, dvs, adj. Each season gets repl.

    python3 draft_value.py            # write drafts.json
    python3 draft_value.py --dry-run  # print the league's best / worst
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nflverse_lines as nv

REPO = Path(__file__).resolve().parent
DRAFTS = REPO / "docs" / "history" / "drafts.json"
SEASONS = REPO / "docs" / "history" / "seasons.json"
WEEKLY = REPO / "docs" / "history" / "weekly"

REPL_RANK = {"QB": 12, "TE": 12, "K": 12, "DEF": 12, "RB": 30, "WR": 30}
MIN_G = 6            # games to be ranked for the replacement level
WINDOW = 7           # +/- overall picks averaged for the expected value
FLOOR = True         # value below replacement counts as 0 (he's no worse than a waiver pickup). The method
                     # allows negative VORP, but then the worst list fills with late-round backup QBs who
                     # rack up "below replacement" weeks on a bench; with the floor it's the early flops.
HURT_STATUS = {"R01", "R04", "R05", "R48"}   # reserve: injured, PUP, non-football injury, IR-return
HURT_REPORT = {"Out", "Doubtful"}
# (seasons before ~2020 have no reserve codes, only status RES / PUP: counted as hurt; SUS never is)


def pos_of(p):
    p = (p or "").split(",")[0]
    return "DEF" if p in ("DST", "D/ST") else p


def nfl_season(season, last):
    """per player (by yahoo id): team / status by week, weeks played, weeks on the injury report;
    and each team's game weeks"""
    ros = nv.fetch_csv("weekly_rosters/roster_weekly_%d.csv" % season)
    y2g, info, byname = {}, {}, {}
    for r in ros:
        if r.get("game_type", "REG") not in ("REG", "") or not r.get("gsis_id"):
            continue
        try:
            w = int(r["week"])
        except (KeyError, ValueError):
            continue
        if r.get("yahoo_id"):
            y2g[r["yahoo_id"].split(".")[0]] = r["gsis_id"]
        info[(r["gsis_id"], w)] = (r["team"], r.get("status_description_abbr") or "", r.get("status") or "")
        byname.setdefault((nv.norm(r.get("full_name") or ""), r.get("position") or ""), r["gsis_id"])
    played = set()
    for r in nv.fetch_csv("stats_player/stats_player_week_%d.csv" % season):
        if r.get("season_type", "REG") == "REG":
            played.add((r["player_id"], int(r["week"])))
    hurt = {}
    try:
        for r in nv.fetch_csv("injuries/injuries_%d.csv" % season):
            if r.get("game_type", "REG") == "REG" and r.get("week"):
                hurt[(r["gsis_id"], int(r["week"]))] = r.get("report_status") or ""
    except Exception as e:
        print("  %d: no injury reports (%s)" % (season, e))
    games = {}
    for r in nv.fetch_csv("schedules/games.csv"):
        if r["season"] == str(season) and r["game_type"] == "REG":
            for t in (r["home_team"], r["away_team"]):
                games.setdefault(t, set()).add(int(r["week"]))
    return y2g, info, played, hurt, games, byname


def season_value(wk, season):
    last = wk["end_week"]
    y2g, info, played, hurt, games, byname = nfl_season(season, last)
    alias = {"LA": ["LA", "LAR", "STL"], "LAR": ["LA", "LAR", "STL"], "STL": ["STL", "LA"], "LAC": ["LAC", "SD"], "SD": ["SD", "LAC"],
             "LV": ["LV", "OAK"], "OAK": ["OAK", "LV"]}

    def team_weeks(t):
        for c in alias.get(t, [t]):
            if c in games:
                return games[c]
        return None

    out = {}
    for yid, p in wk["players"].items():
        pos, pts = pos_of(p["pos"]), [x or 0 for x in p["pts"]]
        if pos == "DEF":
            codes = [c for c in nv.TEAMS.get(str(p["name"]).upper(), []) if c in games]
            gw = games[codes[0]] if codes else set(range(1, last + 1))
            elig = [w for w in range(1, last + 1) if w in gw]
            out[yid] = {"pos": pos, "name": p["name"], "pts": sum(pts), "g": len(elig), "s": len(elig), "inj": 0}
            continue
        gid = y2g.get(yid) or byname.get((nv.norm(nv.ALIAS.get(str(p["name"]).upper(), p["name"])), pos))
        g = s = inj = 0
        team = None
        for w in range(1, last + 1):
            t = info.get((gid, w)) if gid else None
            if t:
                team = t[0]
            tw = team_weeks(team) if team else None
            on = (gid, w) in played or pts[w - 1] != 0
            bye = tw is not None and w not in tw and not on
            if bye:
                continue
            s += 1
            if on:
                g += 1
            elif t and (t[1] in HURT_STATUS or (t[2] in ("RES", "PUP") and t[1] in ("", "A01", "I01"))
                        or hurt.get((gid, w)) in HURT_REPORT):
                inj += 1
            elif not t and gid and hurt.get((gid, w)) in HURT_REPORT:
                inj += 1
        out[yid] = {"pos": pos, "name": p["name"], "pts": sum(pts), "g": g, "s": max(s, g), "inj": inj, "linked": bool(gid)}
    # replacement level
    repl = {}
    for pos, n in REPL_RANK.items():
        ppg = sorted((v["pts"] / v["g"] for v in out.values() if v["pos"] == pos and v["g"] >= MIN_G), reverse=True)
        if ppg:
            repl[pos] = round(ppg[min(n, len(ppg)) - 1], 3)
    for v in out.values():
        r = repl.get(v["pos"])
        v["ppg"] = v["pts"] / v["g"] if v["g"] else 0
        v["vorp"] = (v["ppg"] - r) * v["g"] if (r is not None and v["g"]) else 0.0
    return out, repl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    drafts = json.loads(DRAFTS.read_text())
    fin = {s["season"] for s in json.loads(SEASONS.read_text())["seasons"] if s.get("finished")}
    by_season = {}
    for s in drafts["seasons"]:
        f = WEEKLY / ("%d.json" % s["season"])
        if s["season"] not in fin or not f.exists():
            continue
        wk = json.loads(f.read_text())
        vals, repl = season_value(wk, s["season"])
        names = {}
        for yid, v in vals.items():
            names.setdefault(v["name"], yid)
        miss = 0
        for p in s["picks"]:
            v = vals.get(names.get(p["player"], ""))
            if not v:
                miss += 1
                continue
            p.update({"g": v["g"], "s": v["s"], "inj": v["inj"], "ppg": round(v["ppg"], 2),
                      "vorp": round(max(0.0, v["vorp"]) if FLOOR else v["vorp"], 1), "vraw": round(v["vorp"], 1)})
        s["repl"] = repl
        by_season[s["season"]] = s
        unl = sum(1 for p in s["picks"] if "vorp" in p and vals.get(names.get(p["player"], ""), {}).get("linked") is False and pos_of(p["pos"]) != "DEF")
        print("%d: replacement %s; %d picks without weekly points%s" % (
            s["season"], " ".join("%s %.1f" % kv for kv in sorted(repl.items())), miss,
            (", %d not found in nflverse rosters (no bye/injury info)" % unl) if unl else ""))
    # expected VORP by overall pick, from the other seasons
    for y, s in by_season.items():
        for p in s["picks"]:
            if "vorp" not in p:
                continue
            near = [q["vorp"] for z, o in by_season.items() if z != y for q in o["picks"]
                    if "vorp" in q and abs(q["pick"] - p["pick"]) <= WINDOW]
            e = sum(near) / len(near) if near else 0.0
            p["exp"] = round(e, 1)
            p["dvs"] = round(p["vorp"] - e, 1)
            p["adj"] = round(p["vorp"] - e * (p["s"] - p["inj"]) / p["s"], 1) if p["s"] else p["dvs"]
    allp = [(y, p) for y, s in by_season.items() for p in s["picks"] if "dvs" in p]
    show = lambda t: "%d %-24s %-3s r%-2d %s G%d/%d inj%d VORP %6.1f E %6.1f DVS %6.1f ADJ %6.1f" % (
        t[0], t[1]["player"][:24], t[1]["pos"], t[1]["round"], t[1]["manager"], t[1]["g"], t[1]["s"], t[1]["inj"], t[1]["vorp"], t[1]["exp"], t[1]["dvs"], t[1]["adj"])
    print("-- league best (DVS)"); [print(show(t)) for t in sorted(allp, key=lambda t: -t[1]["dvs"])[:8]]
    print("-- league worst (DVS)"); [print(show(t)) for t in sorted(allp, key=lambda t: t[1]["dvs"])[:8]]
    print("-- biggest busts (adjusted, 4+ games)"); [print(show(t)) for t in sorted([t for t in allp if t[1]["g"] >= 4], key=lambda t: t[1]["adj"])[:8]]
    if not args.dry_run:
        DRAFTS.write_text(json.dumps(drafts, separators=(",", ":")) + "\n")
        print("Wrote %s" % DRAFTS)


if __name__ == "__main__":
    main()
