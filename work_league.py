#!/usr/bin/env python3
"""
work_league.py - the owner's OTHER Yahoo league (his work league): weekly
High Score + weekly bonus winners, using the 440 bonus schedule.

Stand-alone and read-only: it never touches the 440 files. It borrows the
fetch / parse / bonus code in yahoo_common.py by pointing that module at a
different league key and team list for the length of the run.

    python work_league.py 63527            # weeks 1-14
    python work_league.py 63527 --weeks 1-14

Writes work-league/<league id>.json and work-league/<league id>.md.
Run by .github/workflows/work-league.yml (Yahoo token = the same secret).
"""

import argparse
import json
import sys
from pathlib import Path

import yahoo_common as yc

OUT_DIR = Path(__file__).resolve().parent / "work-league"


def fetch_ok(path, token):
    try:
        return yc.fetch(path, token)
    except SystemExit as e:
        print("  ! %s" % str(e)[:300])
        return None


def find_league_key(league_id, token, game=None):
    """'63527' -> '470.l.63527'. Tries this season's NFL game first, then
    the user's own league list (covers a league on another game key)."""
    tries = [game] if game else [yc.game_key()]
    for g in tries:
        key = "%s.l.%s" % (g, league_id)
        if fetch_ok("league/" + key, token):
            return key
    data = fetch_ok("users;use_login=1/games;game_codes=nfl/leagues", token)
    if data:
        text = json.dumps(data)
        import re
        for m in re.finditer(r'"league_key":\s*"(\d+\.l\.%s)"' % league_id, text):
            return m.group(1)
    sys.exit("Could not open league %s. Is the Yahoo account in that league?"
             % league_id)


def league_setup(key, token):
    """Point yahoo_common at this league: teams, display names, slots."""
    yc.LEAGUE_KEY = key
    meta = yc.merge_meta(yc.fetch("league/" + key, token)
                         ["fantasy_content"]["league"][0])

    teams = yc.fetch("league/%s/teams" % key, token)["fantasy_content"]["league"]
    tc = yc.find_key(teams[1:], "teams") or {}
    team_map, display, managers = {}, {}, {}
    for tw in yc.numbered(tc):
        t = tw.get("team")
        tm = yc.merge_meta(t[0] if isinstance(t[0], list) else t)
        tid = str(tm.get("team_id"))
        name = yc.clean(tm.get("name", "Team %s" % tid))
        mgr = ""
        mg = tm.get("managers")
        if isinstance(mg, list) and mg:
            mgr = yc.clean((mg[0].get("manager") or {}).get("nickname", ""))
        team_map[tid] = "t" + tid
        display["t" + tid] = name
        managers["t" + tid] = mgr

    settings = yc.fetch("league/%s/settings" % key, token)["fantasy_content"]["league"]
    st = yc.find_key(settings[1:], "settings")
    st = st[0] if isinstance(st, list) else st
    slots = set()
    for rp in (st or {}).get("roster_positions", []):
        pos = (rp.get("roster_position") or {}).get("position")
        if pos and pos not in ("BN", "IR"):
            slots.add(pos)
    flex = [s for s in slots if "/" in s]

    yc.TEAM_MAP = team_map
    yc.MANAGER_KEYS = list(team_map.values())
    yc.DISPLAY = display
    if slots:
        yc.STARTING_SLOTS = slots
    if flex:
        yc.FLEX_SLOT = flex[0]
    return meta, display, managers, sorted(slots)


def winners_for(rows, ascending, team_scores, tiebreak=True):
    leaders = yc.rank_rows(rows, ascending=ascending, limit=3)
    top = (yc.break_tie_by_team_score(leaders, team_scores) if tiebreak
           else [l for l in leaders if l["rank"] == 1])
    return top, leaders


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("league_id")
    ap.add_argument("--weeks", default="1-15")
    ap.add_argument("--game", default=None, help="Yahoo game key, e.g. 470")
    a = ap.parse_args()
    lo, _, hi = a.weeks.partition("-")
    weeks = range(int(lo), int(hi or lo) + 1)

    token = yc.get_token()
    key = find_league_key(a.league_id, token, a.game)
    meta, display, managers, slots = league_setup(key, token)
    print("League %s: %s (%s teams, slots %s)" % (
        key, yc.clean(meta.get("name", "")), len(display), ", ".join(slots)))

    cats = yc.load_categories()
    st = yc.fetch("league/%s/settings" % key, token)["fantasy_content"]["league"]
    st = yc.find_key(st[1:], "settings")
    st = st[0] if isinstance(st, list) else st
    playoff_start = int(yc.fnum((st or {}).get("playoff_start_week"), 99))
    print("Playoffs start week %s" % playoff_start)
    out = {"league_key": key, "league_name": yc.clean(meta.get("name", "")),
           "season": meta.get("season"), "current_week": meta.get("current_week"),
           "slots": slots, "playoff_start_week": playoff_start, "updated": yc.now_iso(),
           "teams": {k: {"name": v, "manager": managers.get(k, "")}
                     for k, v in display.items()},
           "weeks": []}

    for w in weeks:
        print("Week %d" % w)
        sb = fetch_ok("league/%s/scoreboard;week=%d" % (key, w), token)
        if not sb:
            continue
        _, status, matchups = yc.parse_scoreboard(sb)
        scores = yc.team_scores_from_matchups(matchups)
        rosters = {}
        if w in yc.ROSTER_WEEKS:
            rosters = yc.parse_rosters(yc.fetch_rosters(token, w))

        hs_rows = [(k, v, "") for k, v in scores.items()]
        hs_top, hs_board = winners_for(hs_rows, False, scores, tiebreak=False)

        cat = cats["_by_week"].get(w)
        calc = yc.CALCULATORS.get(w)
        b_top, b_board = [], []
        if calc and w in yc.STANDINGS_WEEKS:
            standings = yc.parse_standings(yc.fetch_standings(token))
            out["standings"] = standings
            # Same number summed from the weekly scoreboards, as a check.
            pa = {}
            for wk in out["weeks"]:
                if wk["week"] >= playoff_start:
                    continue
                for m in wk["matchups"]:
                    pa[m["home"][0]] = pa.get(m["home"][0], 0) + m["away"][1]
                    pa[m["away"][0]] = pa.get(m["away"][0], 0) + m["home"][1]
            out["pa_from_scoreboards"] = {k: round(v, 2) for k, v in pa.items()}
            rows = calc(rosters, matchups, standings, status="final")
            b_top, b_board = winners_for(rows, w in yc.ASCENDING, scores)
        elif calc:
            rows = calc(rosters, matchups, None, status="final")
            b_top, b_board = winners_for(rows, w in yc.ASCENDING, scores)

        out["weeks"].append({
            "week": w, "status": status,
            "matchups": [{"home": list(m["home"]), "away": list(m["away"])}
                         for m in matchups],
            "rosters": rosters,
            "high_score": {"winners": hs_top, "top3": hs_board},
            "bonus": {"key": (cat or {}).get("key"),
                      "label": (cat or {}).get("label"),
                      "description": (cat or {}).get("description"),
                      "winners": b_top, "top3": b_board},
        })

    # Playoff field: settings + the first playoff week's matchups.
    out["playoff_settings"] = {k: (st or {}).get(k) for k in (
        "num_playoff_teams", "playoff_start_week", "has_playoff_consolation_games",
        "num_playoff_consolation_teams", "uses_playoff_reseeding", "uses_playoff")}
    if not out.get("standings"):
        out["standings"] = yc.parse_standings(yc.fetch_standings(token))
    po = fetch_ok("league/%s/scoreboard;week=%d" % (key, playoff_start), token)
    games = []
    if po:
        lg = po["fantasy_content"]["league"]
        sbx = yc.find_key(lg[1:], "scoreboard") or {}
        mc = (sbx.get("0", {}).get("matchups") or sbx.get("matchups") or {})
        for mw in yc.numbered(mc):
            m = mw.get("matchup")
            mm = yc.merge_meta(m) if isinstance(m, list) else m
            sides = []
            for tw in yc.numbered(mm.get("0", {}).get("teams") or {}):
                t = tw.get("team")
                tm = yc.merge_meta(t[0] if isinstance(t[0], list) else t)
                pts = yc.find_key(t[1:], "team_points") or {}
                sides.append([display.get("t" + str(tm.get("team_id")), ""),
                              yc.fnum(pts.get("total"))])
            games.append({"teams": sides, "status": mm.get("status"),
                          "is_playoffs": mm.get("is_playoffs"),
                          "is_consolation": mm.get("is_consolation")})
    out["playoff_week"] = {"week": playoff_start, "matchups": games}
    print(json.dumps(out["playoff_settings"]), json.dumps(games))

    # Tallies
    tally = {k: {"high_scores": 0, "bonuses": 0} for k in display}
    for wk in out["weeks"]:
        hs = wk["high_score"]["winners"]
        for x in hs:
            tally[x["face"]]["high_scores"] += 1.0 / len(hs)
        bw = wk["bonus"]["winners"]
        for x in bw:
            tally[x["face"]]["bonuses"] += 1.0 / len(bw)
    out["tally"] = tally

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / ("%s.json" % a.league_id)).write_text(json.dumps(out, indent=2) + "\n")

    def who(lst):
        return " / ".join("%s (%s)" % (display.get(x["face"], x["face"]),
                                        managers.get(x["face"], "")) for x in lst) or "-"

    md = ["# %s - weeks %s" % (out["league_name"], a.weeks), "",
          "| Wk | High Score | Pts | Bonus | Winner | Value | Detail |",
          "|---|---|---|---|---|---|---|"]
    for wk in out["weeks"]:
        hs, b = wk["high_score"]["winners"], wk["bonus"]["winners"]
        md.append("| %d | %s | %s | %s | %s | %s | %s |" % (
            wk["week"], who(hs), hs[0]["value"] if hs else "",
            wk["bonus"]["label"] or "", who(b), b[0]["value"] if b else "",
            "; ".join(x["detail"] for x in b) if b else ""))
    md += ["", "| Team | Manager | High Scores | Bonuses |", "|---|---|---|---|"]
    for k, t in sorted(tally.items(), key=lambda kv: (-kv[1]["high_scores"] - kv[1]["bonuses"])):
        md.append("| %s | %s | %g | %g |" % (display[k], managers.get(k, ""),
                                             t["high_scores"], t["bonuses"]))
    (OUT_DIR / ("%s.md" % a.league_id)).write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
