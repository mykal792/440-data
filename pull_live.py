#!/usr/bin/env python3
"""
pull_live.py - 440 & Friends, live board.

Writes THREE files, all overwritten every run:

    docs/scoreboard.json    current week's matchups and scores
    docs/bonus.json         current week's bonus + high score, live top 3
    docs/top-players.json   every starter's points, highest to lowest, plus
                             a short per-player stat line (yards, TD, etc.)

It does NOT touch season.json. That belongs to pull_standings.py, which also
merges the bank ledger into it - two scripts writing one file would clobber
each other.

top-players.json rides on the same ten roster calls the bonus board already
makes - no new PER-RUN API traffic. It only lists starters: bench
performances already have a home in the Bench Warmer bonus category, and
mixing the two would just duplicate it. The stat line comes from the SAME
roster payload too (the "stats" subresource already returns the raw
per-category breakdown alongside the point total, parse_rosters just wasn't
reading it before).

The one real addition: mapping a raw stat_id to "PASS YD" etc. needs the
season's stat category table, which costs one extra call the very first
time this ever runs (or if stat-categories.json goes missing) and is then
read from that local file - see yc.load_stat_categories().

Twelve API calls per run in steady state (ten rosters, one scoreboard, one
standings), so a 10-minute cadence during games is comfortable.

    python3 pull_live.py                           # current week -> docs/
    python3 pull_live.py --week 3                  # force a week
    python3 pull_live.py --dry-run                 # print, write nothing
    python3 pull_live.py --fixtures ~/440-samples  # offline, saved JSON

The bonus board answers "do I have a shot at this week's bonus". Weekly winners
are settled separately with settle_week.py once a week is final.
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yahoo_common as yc


# When the boards move on to the new week: Tuesday, 6:30 AM Eastern.
FLIP_DAY = 1          # Monday = 0, Tuesday = 1
FLIP_AT = (6, 30)


def before_flip(now=None):
    """True from Monday through Tuesday 6:29 AM Eastern - the stretch when
    Yahoo may already be on the new week but the old one stays on the boards."""
    now = now or datetime.now(ZoneInfo("America/New_York"))
    day = now.weekday()
    if day == FLIP_DAY - 1:
        return True
    return day == FLIP_DAY and (now.hour, now.minute) < FLIP_AT


def build_scoreboard(week, status, matchups, projected, remaining=None, rosters=None, live_fields=None, yahoo_left=None, games=None):
    """`score` is always the truth; `projected` sits alongside it.

    Before kickoff every score is 0.00, which reads as if nobody is playing.
    Yahoo's projected total gives the cards a real number to show instead, and
    it stays useful during games because Yahoo updates it live - a team on 40
    with six starters left still projects near 110.

    The block decides what to display: projections while `status` is
    "pregame", actual scores once it is "live" or "final". Keeping both in the
    feed means that choice can change without touching this script.
    """
    # `left` / `live_projected` are new-site only (the Wix blocks never read them):
    # starters still to play, and points banked + the pregame projection for those
    # starters (yc.live_projection). The Rivalry win chance runs on live_projected.
    def side(key):
        manager = key[0]
        out = {"name": yc.DISPLAY.get(manager, ""),
               "face": manager,
               "score": round(key[1], 2),
               "projected": projected.get(manager, 0.0)}
        if remaining is not None and manager in remaining:
            out["left"] = remaining[manager]
            out["live_projected"] = yc.live_projection_weighted(
                out["score"], out["projected"],
                ((rosters or {}).get(manager) or {}).get("players"),
                (yahoo_left or {}).get(manager), manager in (live_fields or set()), games)
        return out

    return {
        "week": week,
        "status": status,
        "updated": yc.now_iso(),
        "matchups": [{"home": side(m["home"]), "away": side(m["away"])}
                     for m in matchups],
    }


def build_bonus(week, status, rosters, matchups, standings, meta, show_pregame,
                projected, remaining=None):
    cat = meta["_by_week"].get(week, {})
    rows, ascending = yc.compute_bonus(week, rosters, matchups, standings, status)

    # ALWAYS exactly three rows in both lists. The bonus board sizes itself to
    # its content and the HTML blocks can't talk to each other, so a list that
    # shrinks leaves white space on the page. Before kickoff every value is
    # 0.00 and all ten managers would tie, so pregame shows placeholders only.
    # cat_all = every team's category number (the new site's Bonus page shows
    # top 5 + "Show all"); `leaders` stays the top 3 the home widget reads.
    cat_all = []
    if status == "pregame" and not show_pregame:
        cat_leaders, high_leaders = [], []
    else:
        # Same all-zero guard as High Score below: if nobody has scored yet
        # (e.g. Tuesday before Thursday kickoff) the "leader" is just whoever
        # sorts first, so show placeholders instead of a fake #1.
        if rows and all(r[1] == 0 for r in rows):
            cat_leaders = []
        else:
            cat_leaders = yc.rank_rows(rows, ascending=ascending)
            cat_all = yc.rank_rows(list(rows), ascending=ascending, limit=len(rows))
            # Ties for first go to the week's higher team score, the same
            # rule settle_week.py pays by. While live a tie is just a tie.
            if status == "final":
                winners = yc.break_tie_by_team_score(
                    cat_leaders, yc.team_scores_from_matchups(matchups))
                cat_leaders = yc.rerank_after_tiebreak(cat_leaders, winners)
        high_rows = yc.high_score_rows(rosters, matchups, standings, remaining)
        # high_score_rows() builds a row for every manager regardless of
        # whether they've actually scored - it has no "nobody's played yet"
        # concept of its own. If literally everyone is still at 0, ranking
        # them isn't a real result, it's a full tie - and rank_rows() breaks
        # ties by whatever order the rows arrived in, which is just the
        # matchup list's fixed order. That reliably makes the same team
        # "win" every tied week, looking exactly like a real #1 when it's
        # actually a sorting artifact. Same empty-list/placeholder treatment
        # the comment above already intends for this exact situation.
        if high_rows and max(r[1] for r in high_rows) == 0:
            high_leaders = []
        else:
            high_leaders = yc.rank_rows(high_rows)

    cat_leaders = yc.pad_leaders(cat_leaders)
    high_leaders = yc.pad_leaders(high_leaders)

    category = {
        "week": week,
        "key": cat.get("key", "no-bonus"),
        "label": cat.get("label", "No Bonus"),
        "description": cat.get("description", ""),
        "amount": meta.get("category_amount", 25),
        "leaders": cat_leaders,
        "all": cat_all,
    }
    high = {
        "key": "high-score",
        "label": meta["high_score"]["label"],
        "description": meta["high_score"]["description"],
        "amount": meta["high_score"]["amount"],
        "leaders": high_leaders,
    }
    return {
        "league": {"season": yc.SEASON},
        "live": {
            "state": status,
            "week": week,
            "updated": yc.now_iso(),
            "category": category,
            "high": high,
        },
    }


def build_top_players(week, status, rosters, stat_buckets):
    """Every starter's points this week, highest to lowest.

    One flat list, not pre-sliced by position - the block filters client-side
    the same way the draft-selections page does, so a design change there
    doesn't require touching this script.

    stat_buckets is yc.resolve_stat_buckets(...) - already resolved once in
    main() so this doesn't redo that work per player.
    """
    rows = []
    for manager, team in rosters.items():
        for p in team["players"]:
            if p["slot"] not in yc.STARTING_SLOTS:
                continue
            rows.append({
                "name": p["name"],
                "position": p["display_position"],
                "team": p.get("team", ""),
                "manager": manager,
                "manager_display": yc.DISPLAY.get(manager, manager),
                "points": round(p["points"], 2),
                "stats": yc.summarize_stats(p.get("raw_stats"), stat_buckets),
            })
    rows.sort(key=lambda r: -r["points"])
    return {
        "week": week,
        "status": status,
        "updated": yc.now_iso(),
        "players": rows,
    }


def build_bench(rosters, stat_buckets):
    """Every bench player's points this week, highest to lowest (no IR).

    Only for weeks/wN.json, where the site's match-up page works out each
    team's optimal lineup. top-players.json stays starters only.
    """
    rows = []
    for manager, team in rosters.items():
        for p in team["players"]:
            if p["slot"] != yc.BENCH_SLOT:
                continue
            rows.append({
                "name": p["name"],
                "position": p["display_position"],
                "team": p.get("team", ""),
                "manager": manager,
                "points": round(p["points"], 2),
                "stats": yc.summarize_stats(p.get("raw_stats"), stat_buckets),
            })
    rows.sort(key=lambda r: -r["points"])
    return rows


def write_json(path, payload, dry_run):
    text = json.dumps(payload, indent=2) + "\n"
    if dry_run:
        print("--- would write %s ---" % path)
        print(text[:1800])
        return
    tmp = str(path) + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)
    print("wrote %s" % path)


def update_week_archive(out_dir, week, scoreboard_payload, bonus_payload, top_players_payload, dry_run,
                        bench=None):
    """Permanent per-week snapshot, read by the scoreboard's and the Dot Pot
    board's "previous weeks" browsing (see their WEEKS_INDEX/WEEK_SOURCE).

    This is deliberately separate from scoreboard.json/bonus.json/
    top-players.json, which always describe "whatever week is current" and
    get overwritten every run. weeks/wN.json is refreshed every run too -
    that's how it goes from pregame to live to final as this week plays out
    - but once week N+1 starts, nothing ever writes to weeks/wN.json again.
    That's what actually stops settling a new week from erasing the last one.
    """
    weeks_dir = out_dir / "weeks"
    if not dry_run:
        weeks_dir.mkdir(parents=True, exist_ok=True)

    snapshot = {
        "week": week,
        "status": scoreboard_payload["status"],
        "updated": scoreboard_payload["updated"],
        "matchups": scoreboard_payload["matchups"],
        "bonus": {"category": bonus_payload["live"]["category"],
                  "high": bonus_payload["live"]["high"]},
        "top_players": top_players_payload["players"],
        "bench": bench or [],
    }
    write_json(weeks_dir / ("w%d.json" % week), snapshot, dry_run)

    index_path = weeks_dir / "index.json"
    known = set()
    if index_path.exists():
        try:
            known = set(json.loads(index_path.read_text(encoding="utf-8")).get("weeks", []))
        except (ValueError, OSError):
            pass  # corrupt or unreadable - rebuild it from what we know now
    known.add(week)
    write_json(index_path, {"weeks": sorted(known), "current": week}, dry_run)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=int, help="override the week number")
    ap.add_argument("--out-dir", default="docs", help="where the json files live")
    ap.add_argument("--yf-dir", help="directory holding .yahoofantasy")
    ap.add_argument("--fixtures", help="parse saved JSON from this dir, no network")
    ap.add_argument("--categories", help="path to bonus-categories.json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--show-pregame", action="store_true",
                    help="list leaders even before kickoff (all zeros)")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).expanduser().resolve()
    meta = yc.load_categories(args.categories)
    force_final = False   # set when last week is shown until kickoff

    if args.fixtures:
        fx = Path(args.fixtures).expanduser()
        rosters_raw = {tid: json.loads((fx / ("roster_t%s.json" % tid)).read_text())
                       for tid in yc.TEAM_MAP
                       if (fx / ("roster_t%s.json" % tid)).exists()}
        standings_raw = json.loads(
            (fx / ("league_%s_standings.json" % yc.LEAGUE_KEY)).read_text())
        sb_path = fx / "scoreboard_sample.json"
        sb_raw = json.loads(sb_path.read_text()) if sb_path.exists() else None
        stat_categories = yc.load_stat_categories(fixtures_dir=args.fixtures)
    else:
        token = yc.get_token(args.yf_dir)
        week = args.week or yc.current_week(token)
        sb_raw = yc.fetch_scoreboard(token, week)
        # Yahoo moves to the next week overnight Monday into Tuesday. Until
        # Tuesday FLIP_AT (6:30 AM Eastern) keep showing the week that just
        # ended, as FINAL: that gives its weeks/wN.json a final snapshot (the
        # week 13 bug: it froze at "live" when Yahoo rolled over overnight).
        # From Tuesday 6:30 AM on, every board shows the new week, like the
        # Wix site always did. (Holding it until the new week scored a point
        # left week 13 up until Thursday night.)
        if not args.week and week > 1 and before_flip():
            if yc.parse_scoreboard(sb_raw)[1] == "pregame":
                week -= 1
                sb_raw = yc.fetch_scoreboard(token, week)
                force_final = True
        rosters_raw = yc.fetch_rosters(token, week)
        standings_raw = yc.fetch_standings(token)
        stat_categories = yc.load_stat_categories(token=token)

    stat_buckets = yc.resolve_stat_buckets(stat_categories)
    if not stat_categories:
        print("  ! no stat-categories.json and no fixture for it - "
              "top-players.json stat lines will come back empty")

    rosters = yc.parse_rosters(rosters_raw)
    standings = yc.parse_standings(standings_raw)

    if sb_raw:
        sb_week, status, matchups = yc.parse_scoreboard(sb_raw)
        if force_final:
            status = "final"
        remaining = yc.remaining_starters(sb_raw, rosters)
        projected = yc.parse_projected(sb_raw)
        live_fields = yc.live_projection_fields(sb_raw)
    else:
        sb_week, status, matchups = (args.week or 1), "pregame", []
        remaining = yc.remaining_starters(None, rosters)
        projected = {}
        live_fields = set()

    week = args.week or sb_week or 1

    # who is still to play comes from the NFL game clock (ESPN); points can't tell
    # (on Monday night every starter in the late game has some). Yahoo's own
    # team_remaining_games wins if it ever shows up; None = clock unavailable.
    games = None
    if status == "live":
        games = yc.fetch_nfl_share_left(week, args.fixtures)
        if games is not None and not (yc.remaining_starters(sb_raw, {}) if sb_raw else {}):
            remaining = yc.remaining_from_games(rosters, games)

    print("week %d | %s | %d managers | %d matchups"
          % (week, status, len(rosters), len(matchups)))
    if len(rosters) != 10:
        print("  ! expected 10 managers - check TEAM_MAP in yahoo_common.py")

    # Yahoo's own remaining-games counts only ({} outside game windows)
    yahoo_left = yc.remaining_starters(sb_raw, {}) if sb_raw else {}
    scoreboard_payload = build_scoreboard(week, status, matchups, projected,
                                          remaining, rosters, live_fields, yahoo_left, games)
    bonus_payload = build_bonus(week, status, rosters, matchups, standings, meta,
                                 args.show_pregame, projected, remaining)
    top_players_payload = build_top_players(week, status, rosters, stat_buckets)

    write_json(out_dir / "scoreboard.json", scoreboard_payload, args.dry_run)
    write_json(out_dir / "bonus.json", bonus_payload, args.dry_run)
    write_json(out_dir / "top-players.json", top_players_payload, args.dry_run)

    update_week_archive(out_dir, week, scoreboard_payload, bonus_payload,
                         top_players_payload, args.dry_run,
                         build_bench(rosters, stat_buckets))


if __name__ == "__main__":
    main()
