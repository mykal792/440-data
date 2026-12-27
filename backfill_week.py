#!/usr/bin/env python3
"""backfill_week.py - write a past week into docs/weeks/ after the fact.

The archive only started when update_week_archive() went in, so any week that
settled before that has no snapshot and can't be browsed. Yahoo still has the
data, so this rebuilds one.

    python3 backfill_week.py 1 --dry-run     # show what it would write
    python3 backfill_week.py 1               # write docs/weeks/w1.json

SAFE BY DESIGN: this only ever touches docs/weeks/wN.json and
docs/weeks/index.json. It does NOT write scoreboard.json, bonus.json or
top-players.json, so the live board keeps showing the current week while this
runs. Running pull_live.py --week 1 would have clobbered all three.

It also refuses to overwrite an existing snapshot unless you pass --force. A
week that was archived while it was live is the real record; this is a
reconstruction, and the real thing wins.

ONE ACCURACY NOTE. pull_live.py fetches rosters as:

    team/<key>/roster/players/stats;type=week;week=N

which is TODAY's roster with week N's stats - correct while N is the current
week, wrong afterwards, because waiver moves and drops have happened since.
A bench bonus computed that way would score players who weren't on that bench.
This script asks for the roster AS IT WAS instead:

    team/<key>/roster;week=N/players/stats;type=week;week=N

Matchups, scores and standings come straight from the week's scoreboard, so
those are exact either way.

--bonus-all: weeks archived before pull_live.py wrote `category.all` (every
team's category number, for the new site's Bonus page) only kept the top 3.
This mode adds `all` to the EXISTING snapshot and changes nothing else in it.
Takes a range, e.g. `1-12` or `3,5`. It checks its #1 against the saved #1 and
skips the week if they disagree.

    python3 backfill_week.py 1-12 --bonus-all --dry-run
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yahoo_common as yc
import pull_live as pl


def fetch_rosters_as_they_were(token, week):
    """Ten rosters as they stood in `week`, not as they stand today."""
    out = {}
    for team_id in yc.TEAM_MAP:
        out[team_id] = yc.fetch(
            "team/%s.t.%s/roster;week=%d/players/stats;type=week;week=%d"
            % (yc.LEAGUE_KEY, team_id, week, week), token)
    return out


def weeks_from(spec):
    out = []
    for part in str(spec).replace(" ", "").split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            out += list(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def add_bonus_all(args):
    """Fill category.all into snapshots that only kept the top 3."""
    token = yc.get_token(args.yf_dir)
    meta = yc.load_categories(args.categories)
    standings = yc.parse_standings(yc.fetch_standings(token))
    for week in weeks_from(args.week):
        target = Path(args.out_dir) / "weeks" / ("w%d.json" % week)
        if not target.exists():
            print("week %d: no snapshot, skipped" % week); continue
        snap = json.loads(target.read_text(encoding="utf-8"))
        cat = (snap.get("bonus") or {}).get("category") or {}
        if cat.get("all") and not args.force:
            print("week %d: already has all (%d), skipped" % (week, len(cat["all"]))); continue
        rosters = yc.parse_rosters(fetch_rosters_as_they_were(token, week))
        sb_raw = yc.fetch_scoreboard(token, week)
        _, status, matchups = yc.parse_scoreboard(sb_raw)
        bonus = pl.build_bonus(week, "final", rosters, matchups, standings, meta,
                               True, yc.parse_projected(sb_raw), None)
        new_all = bonus["live"]["category"].get("all") or []
        saved = [l.get("face") for l in (cat.get("leaders") or []) if l.get("rank") == 1]
        mine = [l.get("face") for l in new_all if l.get("rank") == 1]
        print("week %d %-16s saved #1 %s | rebuilt #1 %s (%s) | %d teams"
              % (week, cat.get("label", "?"), saved, mine,
                 new_all[0].get("value") if new_all else "-", len(new_all)))
        if not new_all or (saved and not set(saved) & set(mine)):
            print("  ! #1 doesn't match the saved one - left alone"); continue
        if args.dry_run:
            continue
        cat["all"] = new_all
        target.write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8")
        print("  wrote %s" % target)


def plain(name):
    """'Kenneth Walker III' and 'Kenneth Walker' are the same guy: Yahoo adds suffixes mid-season."""
    words = name.replace(".", "").split()
    return " ".join(w for w in words if w.lower() not in ("jr", "sr", "ii", "iii", "iv", "v"))


def add_bench(args):
    """Add `bench` (every bench player's points) to snapshots that don't have it.

    Changes nothing else in the snapshot. The starters Yahoo gives back have to
    be the ones already saved; a team that doesn't match skips the week.
    """
    token = yc.get_token(args.yf_dir)
    buckets = yc.resolve_stat_buckets(yc.load_stat_categories(token=token))
    for week in weeks_from(args.week):
        target = Path(args.out_dir) / "weeks" / ("w%d.json" % week)
        if not target.exists():
            print("week %d: no snapshot, skipped" % week); continue
        snap = json.loads(target.read_text(encoding="utf-8"))
        if snap.get("bench") and not args.force:
            print("week %d: already has the bench, skipped" % week); continue
        rosters = yc.parse_rosters(fetch_rosters_as_they_were(token, week))
        mine = {(m, plain(p["name"])) for m, t in rosters.items() for p in t["players"]
                if p["slot"] in yc.STARTING_SLOTS}
        saved = {(p["manager"], plain(p["name"])) for p in snap.get("top_players") or []}
        bench = pl.build_bench(rosters, buckets)
        print("week %d: %d bench players, %d teams, best %s"
              % (week, len(bench), len({b["manager"] for b in bench}),
                 "%s %.2f" % (bench[0]["name"], bench[0]["points"]) if bench else "-"))
        if not bench or mine != saved:
            print("  ! starters don't match the saved ones - left alone: %s"
                  % sorted(mine ^ saved)[:6]); continue
        if args.dry_run:
            continue
        snap["bench"] = bench
        target.write_text(json.dumps(snap, indent=2) + "\n", encoding="utf-8")
        print("  wrote %s" % target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("week", help="week number to rebuild (a range like 1-12 with --bonus-all / --bench)")
    ap.add_argument("--bonus-all", action="store_true",
                    help="only add every team's category number to existing snapshots")
    ap.add_argument("--bench", action="store_true",
                    help="only add the bench players' points to existing snapshots")
    ap.add_argument("--out-dir", default="docs")
    ap.add_argument("--categories", default="bonus-categories.json")
    ap.add_argument("--yf-dir")
    ap.add_argument("--force", action="store_true",
                    help="overwrite an existing snapshot")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.bonus_all:
        add_bonus_all(args)
        return
    if args.bench:
        add_bench(args)
        return
    week = int(args.week)
    out_dir = Path(args.out_dir)
    target = out_dir / "weeks" / ("w%d.json" % week)

    if target.exists() and not args.force:
        print("%s already exists. It was written while the week was live, "
              "which beats a reconstruction. Pass --force to replace it."
              % target)
        return

    token = yc.get_token(args.yf_dir)
    meta = yc.load_categories(args.categories)

    print("rebuilding week %d from Yahoo..." % week)
    rosters_raw = fetch_rosters_as_they_were(token, week)
    sb_raw = yc.fetch_scoreboard(token, week)
    standings_raw = yc.fetch_standings(token)

    rosters = yc.parse_rosters(rosters_raw)
    standings = yc.parse_standings(standings_raw)
    sb_week, status, matchups = yc.parse_scoreboard(sb_raw)
    projected = yc.parse_projected(sb_raw)
    remaining = yc.remaining_starters(sb_raw, rosters)

    # load_stat_categories() parses the payload into {stat_id: name} and
    # caches it. Calling fetch_stat_categories() directly hands resolve_stat_
    # buckets() the raw Yahoo payload instead, every bucket comes back empty,
    # and every player's stat line is silently blank - which is exactly what
    # the first backfill of week 1 produced.
    stat_categories = yc.load_stat_categories(token=token)
    stat_buckets = yc.resolve_stat_buckets(stat_categories)
    if not stat_categories:
        print("  ! stat categories empty - stat lines will be blank")

    print("  week %d | status %s | %d managers | %d matchups"
          % (sb_week or week, status, len(rosters), len(matchups)))
    if status != "final":
        print("  ! Yahoo does not call this week final yet - the snapshot will")
        print("    say '%s'. Re-run once it settles." % status)

    scoreboard = pl.build_scoreboard(week, status, matchups, projected)
    bonus = pl.build_bonus(week, status, rosters, matchups, standings, meta,
                           True, projected, remaining)
    top_players = pl.build_top_players(week, status, rosters, stat_buckets)

    for label, race in (("category", bonus["live"]["category"]),
                        ("high", bonus["live"]["high"])):
        top = (race.get("leaders") or [{}])[0]
        print("  %-8s %-14s %s %s" % (label, race.get("label", "?"),
                                      top.get("manager", "-"),
                                      top.get("value", "-")))

    # update_week_archive() sets index.json's "current" to the week it just
    # wrote - correct for the live run, wrong here: backfilling week 1 would
    # tell the widget week 1 IS now, the arrows go dead and the board
    # disagrees with the live feeds until the next scheduled run repairs it.
    # So remember the real current week and put it back.
    index_path = out_dir / "weeks" / "index.json"
    real_current = None
    try:
        real_current = json.loads(index_path.read_text()).get("current")
    except Exception:                                   # noqa: BLE001
        pass

    pl.update_week_archive(out_dir, week, scoreboard, bonus, top_players,
                           args.dry_run, pl.build_bench(rosters, stat_buckets))

    if real_current is not None and real_current != week and not args.dry_run:
        idx = json.loads(index_path.read_text())
        idx["current"] = real_current
        index_path.write_text(json.dumps(idx, indent=2) + "\n")
        print("  kept current = week %d (this is a backfill, not the live week)"
              % real_current)
    if args.dry_run:
        print("\n--dry-run: nothing written. Snapshot would be:")
        print(json.dumps({"week": week, "status": status,
                          "matchups": scoreboard["matchups"]}, indent=2)[:900])
    else:
        print("\nwrote %s and refreshed the index." % target)
        print("Commit docs/weeks/ and the arrows will find it.")


if __name__ == "__main__":
    main()
