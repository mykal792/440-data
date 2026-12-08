"""Season stats for each year's No. 1 overall pick (the back of the Draft page's No. 1 Picks cards).

Reads docs/history/drafts.json (the picks) and docs/history/seasons.json (each season's fantasy
end_week), adds up nflverse weekly player stats over the league's fantasy weeks only (1-16 through
2020, 1-17 after; never week 18), and writes docs/history/no1-stats.json:

    {"seasons": {"2019": {"player": "Christian McCaffrey", "pos": "RB", "team": "CAR", "end_week": 16,
                          "g": 16, "pass_yds": 0, ..., "rush_att": 287, "rush_yds": 1387, ...}}}

A season still in progress counts the weeks played so far. Stand-alone: touches no other file.
nflverse (https://github.com/nflverse/nflverse-data) is CC-BY 4.0.
pts = his league points over those weeks, finish = where that ranked at his position;
ht / wt / college / age (on Sept 1) from that season's nflverse roster.
    python pull_no1_stats.py            # every season in drafts.json
"""
import json
from pathlib import Path

import nflverse_lines as nv

REPO = Path(__file__).resolve().parent
HIST = REPO / "docs" / "history"
OUT = HIST / "no1-stats.json"

SUMS = {   # our name -> nflverse weekly column
    "pass_cmp": "completions", "pass_att": "attempts", "pass_yds": "passing_yards", "pass_td": "passing_tds",
    "int": "passing_interceptions", "rush_att": "carries", "rush_yds": "rushing_yards", "rush_td": "rushing_tds",
    "rec": "receptions", "tgt": "targets", "rec_yds": "receiving_yards", "rec_td": "receiving_tds",
    "fum_lost": "fumbles_lost_total",
}


def end_week(season, seasons):
    """the league's last fantasy week that season (the championship); never NFL week 18"""
    s = next((x for x in seasons if x.get("season") == season), {})
    return s.get("end_week") or (16 if season <= 2020 else 17)


def num(v):
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def stats_for(pick, season, last):
    rows = nv.fetch_csv("stats_player/stats_player_week_%d.csv" % season)
    want = nv.norm(pick["player"])
    mine = [r for r in rows if r.get("season_type", "REG") == "REG" and nv.norm(r.get("player_display_name") or r.get("player_name")) == want
            and (r.get("position") or "") == pick["pos"]]
    teams = {r.get("team") for r in mine}
    if len(teams) > 1 and pick.get("nfl") in teams:           # two players with one name: keep the drafted one's team
        ids = {r["player_id"] for r in mine if r.get("team") == pick["nfl"]}
        mine = [r for r in mine if r["player_id"] in ids]
    mine = [r for r in mine if int(r["week"]) <= last]
    if not mine:
        return None
    out = {k: int(round(sum(num(r.get(c)) for r in mine))) for k, c in SUMS.items()}
    out["g"] = len({int(r["week"]) for r in mine})
    out["weeks"] = max(int(r["week"]) for r in mine)
    return out


def bio(pick, season):
    """height, weight, college and age that season (on Sept 1) from that year's nflverse roster"""
    try:
        rows = nv.fetch_csv("rosters/roster_%d.csv" % season)
    except Exception:
        return {}
    want = nv.norm(pick["player"])
    mine = [r for r in rows if nv.norm(r.get("full_name") or "") == want and (r.get("position") or "") == pick["pos"]]
    mine = [r for r in mine if r.get("team") == pick.get("nfl")] or mine
    if not mine:
        return {}
    r = mine[-1]
    out = {}
    try:
        h = int(float(r["height"]))
        out["ht"] = "%d'%d\"" % (h // 12, h % 12)
    except (KeyError, ValueError):
        pass
    if (r.get("weight") or "").strip():
        out["wt"] = int(float(r["weight"]))
    if (r.get("college") or "").strip():
        out["college"] = r["college"].split(";")[0].strip()      # "Alabama; Georgia Tech" -> the first listed
    b = (r.get("birth_date") or "")[:10]
    if len(b) == 10:
        y, m, d = map(int, b.split("-"))
        out["age"] = season - y - (1 if (m, d) > (9, 1) else 0)
    return out


def fantasy(pick, season, last, picks):
    """his league points over the fantasy weeks only and where that finished at his position.
    Finished seasons: docs/history/weekly/<season>.json (every scorer the weekly pull kept, weeks 1..end_week).
    A season still going (no weekly file yet): his points so far, ranked among that season's drafted players."""
    f = HIST / "weekly" / ("%d.json" % season)
    if f.exists():
        tot = {}
        for v in json.loads(f.read_text())["players"].values():
            if (v.get("pos") or "").split(",")[0] != pick["pos"]:
                continue
            tot[nv.norm(v["name"])] = sum(x or 0 for x in v["pts"][:last])
        mine = tot.get(nv.norm(pick["player"]))
        if mine is not None:
            return round(mine, 2), 1 + sum(1 for x in tot.values() if x > mine)
    same = [q.get("pts") or 0 for q in picks if q.get("pos") == pick["pos"]]
    mine = pick.get("pts") or 0
    return pick.get("pts"), 1 + sum(1 for x in same if x > mine)


def main():
    drafts = json.loads((HIST / "drafts.json").read_text())
    seasons = json.loads((HIST / "seasons.json").read_text()).get("seasons", [])
    res = {}
    for s in drafts.get("seasons", []):
        p = next((x for x in s.get("picks", []) if x.get("pick") == 1), None)
        if not p or p.get("pos") in ("DEF", "K"):
            continue
        last = end_week(s["season"], seasons)
        try:
            st = stats_for(p, s["season"], last)
        except Exception as e:                                # season not on nflverse yet
            print("%d: no stats (%s)" % (s["season"], e))
            continue
        if not st:
            print("%d: %s not found in nflverse" % (s["season"], p["player"]))
            continue
        pts, finish = fantasy(p, s["season"], last, s["picks"])
        res[str(s["season"])] = {"player": p["player"], "pos": p["pos"], "team": p.get("nfl") or "", "end_week": last,
                                 "pts": pts, "finish": finish, **bio(p, s["season"]), **st}
        print("%d %-22s %s" % (s["season"], p["player"], st))
    OUT.write_text(json.dumps({"seasons": res}, indent=1) + "\n")
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
