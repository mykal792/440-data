"""The Big Dots race (the Dot Pot page's Live tab): the season going on's top drafted QB / RB / WR / TE so far
and the next few behind each, with their season stats so far (the race cards' backs and the "who's close" list).

Reads docs/history/drafts.json (each pick's season points, kept fresh by pull_drafts.py --points) and writes
docs/history/race.json:

    {"season": 2026, "through": 14, "updated": "...", "pos": {"QB": [{"player": "Joe Burrow", "nfl": "CIN",
      "manager": "schilling", "pts": 372.26, "g": 13, "pass_yds": ..., "face": "joe-burrow.svg" or null}, ...]}}

Stats come from nflverse (CC-BY 4.0) the same way as pull_no1_stats.py (regular season, through the last week
nflverse has). face = his drawing in the NFL player library (docs/nfl-players/), null = no drawing yet.
Stand-alone; touches no other file.
    python pull_race_stats.py            (TOP = how many per position, default 8)
"""
import json
import sys
from datetime import datetime, timezone

import nflverse_lines as nv
from pull_medal_stats import slug
from pull_no1_stats import HIST, REPO, stats_for

OUT = HIST / "race.json"
POS = ("QB", "RB", "WR", "TE")
TOP = int(sys.argv[1]) if len(sys.argv) > 1 else 8


def main():
    drafts = json.loads((HIST / "drafts.json").read_text())
    seasons = drafts.get("seasons") or []
    s = max(seasons, key=lambda x: x["season"]) if seasons else None
    if not s:
        return print("no drafts")
    y = s["season"]
    # the season going on changes every week: never use a cached copy of its stats
    (nv.CACHE / ("stats_player/stats_player_week_%d.csv" % y).replace("/", "_")).unlink(missing_ok=True)
    try:
        rows = nv.fetch_csv("stats_player/stats_player_week_%d.csv" % y)
        through = max(int(r["week"]) for r in rows if r.get("season_type", "REG") == "REG")
    except Exception as e:
        print("no nflverse stats for %d (%s)" % (y, e))
        rows, through = [], 0
    lib = json.loads((REPO / "docs" / "nfl-players" / "players.json").read_text())["players"]
    out = {}
    for pos in POS:
        picks = sorted((p for p in s["picks"] if p["pos"] == pos and p.get("pts") is not None), key=lambda p: -p["pts"])[:TOP]
        lst = []
        for p in picks:
            row = {"player": p["player"], "nfl": p.get("nfl"), "manager": p["manager"], "pts": p["pts"],
                   "round": p.get("round"), "pick": p.get("pick")}
            st = None
            if rows:
                try:
                    st = stats_for(p, y, 99)
                except Exception as e:
                    print("%s: no stats (%s)" % (p["player"], e))
            row.update(st or {})
            art = lib.get(slug(p["player"]))
            u = art and next((u for u in art["uniforms"] if u["team"] == p.get("nfl")), None)
            row["face"] = (u or art or {}).get("file")
            lst.append(row)
            print("%s %-24s %6.1f  g=%s  face=%s" % (pos, p["player"], p["pts"], row.get("g"), row["face"]))
        out[pos] = lst
    OUT.write_text(json.dumps({"season": y, "through": through,
                               "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "pos": out}, indent=1) + "\n")
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
