"""The Medals page: each season's four medalists (top QB / RB / WR / TE over the league's fantasy weeks,
the commish's MEDALS tab), the team that gets each medal, and the medalist's season stats (card backs).

Reads docs/history/drafts.json (medalists + picks), docs/history/seasons.json (end_week) and
docs/history/medal-teams.json (the commish's call where the medal didn't go to the drafting team, e.g.
2013 Josh Gordon -> Graham off waivers; season -> position -> manager key), and writes docs/history/medals.json:

    {"seasons": {"2013": {"QB": {"player": "Peyton Manning", "manager": "schilling", "how": "draft",
                                 "round": 3, "pick": 25, "team": "DEN", "pts": 517.3, "finish": 1, ...stats}}}}

how = draft (his drafting team), commish (medal-teams.json) or none (undrafted, no call yet: manager null).
Finished seasons only. Stand-alone, run by hand after a season ends (or after editing medal-teams.json);
also writes docs/history/medal-games.json (each medalist's season game by game, the list under his stats in the profile's
Big Dots drawer: see games_log). Stats come from nflverse (CC-BY 4.0) the same way as pull_no1_stats.py.
    python pull_medal_stats.py
    python pull_medal_stats.py --art   (only re-link the art: medal tiles + NFL player library faces)
    python pull_medal_stats.py --games (only the game logs, from medals.json as it is)
"""
import json
import re
from collections import Counter

import nflverse_lines as nv
from pull_no1_stats import HIST, REPO, bio, end_week, fantasy, num, stats_for

OUT = HIST / "medals.json"
GAMES = HIST / "medal-games.json"
TEAMS = HIST / "medal-teams.json"
POS = ("QB", "RB", "WR", "TE")


def nfl_team(player, pos, season, last):
    """the medalist's NFL team that season: the one he played the most fantasy weeks for (Yahoo's draft
    data carries a player's team as of today, e.g. Michael Thomas 2019 = NYG)"""
    try:
        rows = nv.fetch_csv("stats_player/stats_player_week_%d.csv" % season)
    except Exception:
        return ""
    want = nv.norm(player)
    c = Counter(r.get("team") for r in rows if r.get("season_type", "REG") == "REG" and int(r["week"]) <= last
                and nv.norm(r.get("player_display_name") or r.get("player_name")) == want and r.get("position") == pos)
    t = c.most_common(1)[0][0] if c else ""
    return {"LA": "LAR"}.get(t, t)  # nflverse writes the Rams as LA


def main():
    drafts = json.loads((HIST / "drafts.json").read_text())
    seasons = json.loads((HIST / "seasons.json").read_text()).get("seasons", [])
    calls = json.loads(TEAMS.read_text()) if TEAMS.exists() else {}
    old = json.loads(OUT.read_text()).get("seasons", {}) if OUT.exists() else {}
    res = {}
    for s in drafts.get("seasons", []):
        med = s.get("medalists") or {}
        if not med:
            continue
        y = s["season"]
        last = end_week(y, seasons)
        row = {}
        for pos in POS:
            m = med.get(pos)
            if not m:
                continue
            pick = next((p for p in s["picks"] if p["player"] == m["player"] and p["pos"] == pos), None)
            call = (calls.get(str(y)) or {}).get(pos)
            out = {"player": m["player"],
                   "manager": call or (pick or {}).get("manager"),
                   "how": "commish" if call else ("draft" if pick else "none")}
            if pick:
                out.update({"drafted_by": pick["manager"], "round": pick["round"], "pick": pick["pick"]})
            team = nfl_team(m["player"], pos, y, last) or (pick or {}).get("nfl")
            p = {"player": m["player"], "pos": pos, "nfl": team, "pts": m.get("pts")}
            try:
                st = stats_for(p, y, last)
            except Exception as e:
                print("%d %s: no stats (%s)" % (y, pos, e))
                st = None
            if st:
                pts, finish = fantasy(p, y, last, s["picks"])
                out.update({"team": team, "end_week": last, "pts": m.get("pts") or pts, "finish": finish,
                            **bio(p, y), **st})
            else:                                     # keep what an earlier run found
                keep = (old.get(str(y)) or {}).get(pos) or {}
                out = {**keep, **out, "team": team or keep.get("team", "")}
            row[pos] = out
            print("%d %s %-22s -> %-10s %s" % (y, pos, m["player"], out["manager"], out.get("finish")))
        res[str(y)] = row
    add_art(res)
    OUT.write_text(json.dumps({"seasons": res}, indent=1) + "\n")
    print("wrote", OUT.relative_to(REPO))
    games_log(res)


COLS = {   # the game log's columns per position, in order (nflverse weekly columns)
    "QB": ["completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions", "rushing_yards", "rushing_tds"],
    "RB": ["carries", "rushing_yards", "rushing_tds", "receptions", "receiving_yards", "receiving_tds"],
    "WR": ["targets", "receptions", "receiving_yards", "receiving_tds"],
}
COLS["TE"] = COLS["WR"]
MOVED = {"LV": "OAK", "LAC": "SD", "LA": "STL"}           # today's code -> the one before the team moved


def games_log(res):
    """docs/history/medal-games.json: {"2025": {"QB": [[week, opponent, home 1/0, his team's score, theirs, league points,
    [stats in COLS order]], [7, "bye"], [9, "out", opponent, home, score, theirs], ...]}}, the fantasy weeks only."""
    sched = nv.fetch_csv("schedules/games.csv")
    short = lambda t: {"LA": "LAR"}.get(t, t)
    out = {}
    for y, row in res.items():
        stats = nv.fetch_csv("stats_player/stats_player_week_%s.csv" % y)
        weekly = json.loads((HIST / "weekly" / ("%s.json" % y)).read_text())["players"].values()
        reg = [g for g in sched if g["season"] == y and g["game_type"] == "REG"]
        for pos, m in row.items():
            want = nv.norm(m["player"])
            mine = {int(r["week"]): r for r in stats if r.get("season_type", "REG") == "REG" and r.get("position") == pos
                    and nv.norm(r.get("player_display_name") or "") == want}
            pts = next(v["pts"] for v in weekly if nv.norm(v["name"]) == want and v["pos"].split(",")[0] == pos)
            code = {"LAR": "LA"}.get(m["team"], m["team"])
            codes = {code, MOVED.get(code)}
            log = []
            for w in range(1, m["end_week"] + 1):
                r = mine.get(w)
                t = {r["team"], MOVED.get(r["team"])} if r else codes
                g = next((g for g in reg if int(g["week"]) == w and (g["home_team"] in t or g["away_team"] in t)), None)
                if not g:
                    log.append([w, "bye"])
                    continue
                home = g["home_team"] in t
                us, them = ("home", "away") if home else ("away", "home")
                game = [short(g[them + "_team"]), int(home), int(g[us + "_score"]), int(g[them + "_score"])]
                log.append([w, *game, round(pts[w - 1] or 0, 2), [int(num(r.get(c))) for c in COLS[pos]]] if r else [w, "out", *game])
            out.setdefault(y, {})[pos] = log
            total = round(sum(x[5] for x in log if len(x) == 7), 2)
            if abs(total - (m.get("pts") or 0)) > .05 or sum(len(x) == 7 for x in log) != m.get("g"):
                print("check %s %s %s: log %s in %d, medal %s in %s" % (y, pos, m["player"], total, sum(len(x) == 7 for x in log), m.get("pts"), m.get("g")))
    GAMES.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print("wrote", GAMES.relative_to(REPO))


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "").replace("\u2019", "").replace(".", "")).strip("-")


def add_art(res):
    """art for each medal: tile = the owner's medal square (docs/medals/tiles/<year>-<POS>.svg) if there is one,
    face = his drawing in the NFL player library (docs/nfl-players/, the uniform of that season's team if drawn)"""
    lib = json.loads((REPO / "docs" / "nfl-players" / "players.json").read_text())["players"]
    for y, row in res.items():
        for pos, m in row.items():
            t = REPO / "docs" / "medals" / "tiles" / ("%s-%s.svg" % (y, pos))
            m["tile"] = "tiles/%s.svg" % t.stem if t.exists() else None
            p = lib.get(slug(m["player"]))
            u = p and next((u for u in p["uniforms"] if u["team"] == m.get("team")), None)
            m["face"] = (u or p or {}).get("file")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--art"]:   # only refresh tile / face (after adding art), no stats pull
        d = json.loads(OUT.read_text())
        add_art(d["seasons"])
        OUT.write_text(json.dumps(d, indent=1) + "\n")
        print("art updated in", OUT.relative_to(REPO))
    elif sys.argv[1:] == ["--games"]:
        games_log(json.loads(OUT.read_text())["seasons"])
    else:
        main()
