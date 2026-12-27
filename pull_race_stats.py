"""The Big Dots race (the Dot Pot page's Live tab): the season going on's top drafted QB / RB / WR / TE so far
and the next few behind each, with their season stats so far (the race cards' backs and the "who's close" list).

Reads docs/history/drafts.json (each pick's season points, kept fresh by pull_drafts.py --points) and writes
docs/history/race.json:

    {"season": 2026, "through": 14, "updated": "...", "pos": {"QB": [{"player": "Joe Burrow", "nfl": "CIN",
      "manager": "schilling", "pts": 372.26, "g": 13, "pass_yds": ..., "face": "joe-burrow.svg" or null}, ...]}}

Stats come from nflverse (CC-BY 4.0) the same way as pull_no1_stats.py (through the last week nflverse has, never
past the league's last fantasy week, like the points). The cards divide drafts.json's points by g, so g has to keep
up: live-update.yml runs this about once an hour. If nflverse can't be reached the old file is kept. face = his drawing in the NFL player library (docs/nfl-players/), null = no drawing yet.
No Yahoo calls; touches no other file.
    python pull_race_stats.py              (every run pulls)
    python pull_race_stats.py --every 60   (skip if the file is newer than 60 minutes)
    python pull_race_stats.py --top 8      (how many per position)
"""
import argparse
import json
from datetime import datetime, timezone

import nflverse_lines as nv
from pull_medal_stats import slug
from pull_no1_stats import HIST, REPO, end_week, stats_for

OUT = HIST / "race.json"
POS = ("QB", "RB", "WR", "TE")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=8, help="how many per position")
    ap.add_argument("--every", type=int, default=0, help="skip if pulled less than this many minutes ago")
    args = ap.parse_args()
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    now = datetime.now(timezone.utc)
    if args.every and old.get("updated"):
        age = now - datetime.strptime(old["updated"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if age.total_seconds() < args.every * 60:
            return print("Race stats pulled %d min ago; next after %d." % (age.total_seconds() // 60, args.every))
    drafts = json.loads((HIST / "drafts.json").read_text())
    seasons = drafts.get("seasons") or []
    s = max(seasons, key=lambda x: x["season"]) if seasons else None
    if not s:
        return print("no drafts")
    y = s["season"]
    last = end_week(y, json.loads((HIST / "seasons.json").read_text()).get("seasons", []))
    # the season going on changes every week: never use a cached copy of its stats
    (nv.CACHE / ("stats_player/stats_player_week_%d.csv" % y).replace("/", "_")).unlink(missing_ok=True)
    try:
        rows = nv.fetch_csv("stats_player/stats_player_week_%d.csv" % y)
        through = min(last, max(int(r["week"]) for r in rows if r.get("season_type", "REG") == "REG"))
    except Exception as e:
        print("no nflverse stats for %d (%s)" % (y, e))
        if old.get("season") == y and old.get("through"):
            return print("kept the stats from", old["updated"])
        rows, through = [], 0
    lib = json.loads((REPO / "docs" / "nfl-players" / "players.json").read_text())["players"]
    out = {}
    for pos in POS:
        picks = sorted((p for p in s["picks"] if p["pos"] == pos and p.get("pts") is not None), key=lambda p: -p["pts"])[:args.top]
        lst = []
        for p in picks:
            row = {"player": p["player"], "nfl": p.get("nfl"), "manager": p["manager"], "pts": p["pts"],
                   "round": p.get("round"), "pick": p.get("pick")}
            st = None
            if rows:
                try:
                    st = stats_for(p, y, last)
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
                               "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "pos": out}, indent=1) + "\n")
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
