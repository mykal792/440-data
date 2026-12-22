#!/usr/bin/env python3
"""
settle_week.py - propose the two bonus winners for a completed week.

    python3 settle_week.py 8              # print the proposal, write nothing
    python3 settle_week.py 8 --apply      # also write it into bank-ledger.json
    python3 settle_week.py --auto --apply # work out which week, then settle it

Run after a week's games finish. --apply is what the Tuesday workflow uses.

TIES. A tie for the bonus category or a dot goes to the manager with the
higher team score that week. Only when that is equal too (and always for
High Score) is every tied manager recorded and the prize divided evenly -
$25 two ways is $12.50 each. The run prints a loud warning when it happens.

TWO THINGS IT WILL NOT DO
  - settle a week Yahoo has not marked final (use --force to override)
  - overwrite a week already in the ledger, ever

The second is the important one. A retried workflow, a manual run after an
automatic one, or a re-triggered Tuesday job must not pay anyone twice, and
must not undo a correction made by hand afterwards. To genuinely redo a week,
delete its key from bank-ledger.json first - a deliberate act.

Stat corrections land Tuesday and Wednesday and are not picked up: the ledger
is written once. They are rare; if one bites, edit the ledger by hand and
re-run pull_standings.py.

FIXED 2026-09-01:
  - imported manager_name from pull_standings, which never defined it. The
    script could not run at all. Shared code now lives in yahoo_common.
  - the old docstring said the nine player-level categories cost ten API calls
    each, one roster per team. They don't:
        league/<key>/teams/roster/players/stats;type=week;week=N
    returns all ten rosters in a single call. Every category is now computed,
    including the nine that used to be left as a manual instruction.

All fifteen categories fall inside the regular season (playoffs start week 16),
so every week has all five matchups.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yahoo_common as yc
import pull_live as pl

RULE = "-" * 52


# ADDED [date] - nothing in the codebase wrote docs/weeks/wN.json, the file
# the site's back-arrow history reads. pull_live.py never claimed to (see its
# own docstring: it writes exactly four files, none of them in weeks/).
# backfill_week.py expected a function called update_week_archive() to
# exist for this - it doesn't, anywhere. This is that function, called from
# the one place a week's real, final result is already being computed: the
# --apply path below, which is what the unattended Tuesday job runs. No new
# schedule, no new manual step - it rides on the automation that already runs.
def write_week_archive(week, status, matchups, rosters, standings,
                       stat_buckets, bonus_category, bonus_high,
                       out_dir="docs"):
    out_dir = Path(out_dir)
    weeks_dir = out_dir / "weeks"
    weeks_dir.mkdir(parents=True, exist_ok=True)
    target = weeks_dir / ("w%d.json" % week)

    if target.exists():
        # Same rule settle() already follows for the ledger: never silently
        # overwrite a FINAL snapshot. If a real correction is needed, that's
        # a deliberate act (delete the file). A snapshot still marked live or
        # pregame is replaced: pull_live.py stops writing week N the moment
        # Yahoo rolls over, which left week 13 of 2026 stuck at "live".
        try:
            old_status = json.loads(target.read_text()).get("status")
        except Exception:                                # noqa: BLE001
            old_status = None
        if old_status == "final":
            print("  docs/weeks/w%d.json is already final - leaving it alone."
                 % week)
            return

    scoreboard = pl.build_scoreboard(week, status, matchups, {})
    top_players = pl.build_top_players(week, status, rosters, stat_buckets)

    snapshot = {
        "week": week,
        "status": status,
        "updated": yc.now_iso(),
        "matchups": scoreboard["matchups"],
        "bonus": {"category": bonus_category, "high": bonus_high},
        "top_players": top_players["players"],
    }
    tmp = str(target) + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(json.dumps(snapshot, indent=2) + "\n")
    Path(tmp).replace(target)

    # index.json: add this week to the known list, but do NOT touch
    # "current" - by the time a week is settled, the live week may already
    # be the next one, and this function has no business overwriting that.
    # (Same reasoning backfill_week.py already applies for the same reason.)
    index_path = weeks_dir / "index.json"
    try:
        idx = json.loads(index_path.read_text())
    except Exception:                                    # noqa: BLE001
        idx = {"current": week, "weeks": []}
    if week not in idx.get("weeks", []):
        idx.setdefault("weeks", []).append(week)
        idx["weeks"].sort()
    index_path.write_text(json.dumps(idx, indent=2) + "\n")

    print("  wrote docs/weeks/w%d.json and updated the index." % week)


def settle(week, yf_dir=None, apply_it=False, force=False):
    meta = yc.load_categories()
    cat = meta["_by_week"].get(week)

    token = yc.get_token(yf_dir)
    # Needed for the archive's per-player stat lines ("312 PASS YD - 2 TD").
    # pull_live.py already loads this every run; settle_week.py never did,
    # because it never used to need per-player stat text - only totals.
    stat_categories = yc.load_stat_categories(token=token)
    stat_buckets = yc.resolve_stat_buckets(stat_categories)
    sb_week, status, matchups = yc.parse_scoreboard(yc.fetch_scoreboard(token, week))
    if not matchups:
        sys.exit("No matchups returned for week %d." % week)

    standings = yc.parse_standings(yc.fetch_standings(token))
    # Dot Pot needs a starter's points at QB/RB/WR/TE every single week,
    # independent of whichever category is rotating in that week - so unlike
    # the old category-only logic, rosters are no longer conditional on
    # ROSTER_WEEKS. One extra call on weeks that didn't need it before.
    rosters = yc.parse_rosters(yc.fetch_rosters(token, week))

    print("\nWeek %d - %d" % (week, yc.SEASON))
    print(RULE)
    if status != "final":
        print("  ! week status is %r, not 'final'. Numbers may still move.\n"
              % status)

    sides = []
    for m in matchups:
        (hm, hs), (am, asc) = m["home"], m["away"]
        sides.append((hm, hs, hs > asc, round(hs - asc, 2)))
        sides.append((am, asc, asc > hs, round(asc - hs, 2)))

    for manager, points, won, margin in sorted(sides, key=lambda s: -s[1]):
        print("  %-12s %7.2f  %s  %+7.2f"
              % (yc.DISPLAY.get(manager, manager), points,
                 "W" if won else "L", margin))

    print()
    # top 3 for the week archive's High Score board; only rank 1 is paid
    high = yc.rank_rows(yc.high_score_rows(rosters, matchups, standings))
    top = [h for h in high if h["rank"] == 1]
    if high:
        print("  HIGH SCORE  ($%d)  ->  %s  (%s)"
              % (meta["high_score"]["amount"],
                 ", ".join(h["manager"] for h in top), top[0]["value"]))
        if len(top) > 1:
            print("     !! tie - the $%d is split"
                  % meta["high_score"]["amount"])

    winners, cat_all = [], []
    if not cat:
        print("  CATEGORY    ->  no bonus defined for week %d" % week)
    else:
        rows, ascending = yc.compute_bonus(week, rosters, matchups, standings, status)
        leaders = yc.rank_rows(rows, ascending=ascending)
        # every team's number, for the Bonus page's "Show all"
        cat_all = yc.rank_rows(list(rows), ascending=ascending, limit=len(rows))
        # League rule: a tie for first goes to whoever scored more fantasy
        # points that week; only an identical team score splits the $25.
        winners = yc.break_tie_by_team_score(
            leaders, yc.team_scores_from_matchups(matchups))
        if winners and winners[0].get("tiebreak"):
            print("     (tie for first broken by higher team score)")
        leaders = yc.rerank_after_tiebreak(leaders, winners)
        print("\n  %s ($%d) - %s"
              % (cat["label"].upper(), meta.get("category_amount", 25),
                 cat["description"]))
        if not leaders:
            print("     no result - check the week is finished")
        for l in leaders:
            print("     %d. %-12s %8s   %s"
                  % (l["rank"], l["manager"], l["value"], l["detail"]))
        if len(winners) > 1:
            print("     !! tie between %s - the $%d is split"
                  % (", ".join(w["manager"] for w in winners),
                     meta.get("category_amount", 25)))

    print("\n  DOT POT  ($%d/dot)" % yc.DOT_VALUE)
    dot_by_pos = yc.top_scorers_by_position(
        rosters, team_scores=yc.team_scores_from_matchups(matchups))
    dots_entry = {}
    for pos in yc.DOT_POSITIONS:
        # not `leaders`: that name is the bonus category's, saved in the week
        # archive below (reusing it put week 15's TE winner on its bonus board)
        pos_leaders = dot_by_pos.get(pos) or []
        pos_winners = [l for l in pos_leaders if l["rank"] == 1]
        if not pos_winners:
            print("     %-3s  no starter found" % pos)
            dots_entry[pos] = None
            continue
        print("     %-3s  %-12s %8s   %s"
              % (pos, pos_winners[0]["manager"], pos_winners[0]["value"],
                 pos_winners[0]["detail"]))
        if pos_winners[0].get("tiebreak"):
            print("          (tie broken by higher team score)")
        if len(pos_winners) > 1:
            print("          !! tie between %s - the $%d dot is split"
                  % (", ".join(w["manager"] for w in pos_winners), yc.DOT_VALUE))
        dots_entry[pos] = {"managers": [w["manager"] for w in pos_winners],
                           "value": pos_winners[0]["value"],
                           "detail": pos_winners[0]["detail"]}

    # The ledger carries the value and detail as well as the name: the
    # Weekly Winners card shows "Christian Watson 27.62" on the back, and
    # the DraftKings High Score column shows the winning score. Both read
    # from here, so a name alone isn't enough. This always prints now, even
    # on a week with no category bonus defined - it used to be nested
    # inside "if cat", so a category-less week silently printed nothing to
    # paste at all, not even High Score or Dot Pot.
    # "managers" is a list even when there is one winner, so a tie needs no
    # special case downstream - the money is divided between whoever is in it.
    entry = {
        "high": {"managers": [h["manager"] for h in top] if high else [],
                 "value": top[0]["value"] if high else "0.00"},
        "category": {"managers": [w["manager"] for w in winners],
                     "value": winners[0]["value"] if winners else "0.00",
                     "detail": winners[0]["detail"] if winners else ""},
        "dots": dots_entry,
    }
    any_tie = (len(winners) > 1 or (high and len(top) > 1) or
               any(len([l for l in (dot_by_pos.get(p) or []) if l["rank"] == 1]) > 1
                   for p in yc.DOT_POSITIONS))
    if any_tie:
        print("\n  !! TIE — the prize is split evenly between everyone listed\n"
              "     at rank 1 above. Recorded that way in the ledger.")

    if not apply_it:
        print("\n  Paste into bank-ledger.json under \"%d\":" % yc.SEASON)
        print('    "%d": %s\n' % (week, json.dumps(entry)))
        return

    if status != "final" and not force:
        sys.exit("\n  Week %d is %r, not 'final'. Nothing written.\n"
                 "  Re-run once the last game is over, or pass --force."
                 % (week, status))

    print("\n  " + yc.write_ledger_week(week, entry) + "\n")

    # The ledger write above is the part that pays people - it just
    # succeeded and must not be undone by anything below. If the archive
    # write hits a problem this run hasn't been tested against, it's logged
    # and the run still exits clean; the week just stays backfill-able,
    # same as any other missing week, rather than turning a successful
    # payout into a failed, alarming workflow run.
    try:
        write_week_archive(week, status, matchups, rosters, standings,
                           stat_buckets,
                           bonus_category={
                               "key": cat.get("key", "no-bonus") if cat else "no-bonus",
                               "label": cat["label"] if cat else "No Bonus",
                               "description": cat.get("description", "") if cat else "",
                               "amount": meta.get("category_amount", 25),
                               "leaders": leaders if cat else [],
                               "all": cat_all,
                           },
                           bonus_high={
                               "key": "high-score",
                               "label": meta["high_score"]["label"],
                               "description": meta["high_score"]["description"],
                               "amount": meta["high_score"]["amount"],
                               "leaders": high,
                           })
    except Exception as e:                                # noqa: BLE001
        print("  ! week %d settled and paid, but the archive snapshot failed:\n"
             "    %r\n"
             "    Fix the cause, then: python3 backfill_week.py %d --force"
             % (week, e, week))


def unsettled_weeks(token):
    """Every finished week that isn't in the ledger yet, oldest first.

    The first version only checked the current week and the one before it, so
    one missed Tuesday orphaned that week forever - the next run looked past
    it. Now it walks every week from 1 up to the current one and settles all
    the finished, unsettled ones. A missed Tuesday simply catches up next time.
    Stops at the playoffs: bonus weeks are 1-15.
    """
    current = yc.current_week(token)
    settled, _awards = yc.load_ledger()
    todo = []
    for week in range(1, min(current, 15) + 1):
        if week in settled:
            continue
        _w, status, matchups = yc.parse_scoreboard(yc.fetch_scoreboard(token, week))
        if matchups and status == "final":
            todo.append(week)
    return todo


if __name__ == "__main__":
    args = sys.argv[1:]
    apply_it = "--apply" in args
    force = "--force" in args
    auto = "--auto" in args

    yf = None
    if "--yf-dir" in args:
        i = args.index("--yf-dir")
        if i + 1 < len(args):
            yf = args[i + 1]

    weeks = [a for a in args if a.isdigit()]

    if auto:
        # --auto NEVER fails the job. Settling is a bonus on top of the
        # standings, not a gate in front of them: if anything goes wrong here,
        # it is logged and the workflow carries on, and the week is retried on
        # the next run because it is still missing from the ledger.
        try:
            tok = yc.get_token(yf)
            todo = unsettled_weeks(tok)
        except SystemExit as e:
            print("Could not check for unsettled weeks - will retry next run.\n  %s" % e)
            sys.exit(0)
        except Exception as e:
            print("Could not check for unsettled weeks - will retry next run.\n  %r" % e)
            sys.exit(0)
        if not todo:
            print("Nothing to settle: every finished week is already in the ledger.")
            sys.exit(0)
        print("Settling week(s): %s" % ", ".join(map(str, todo)))
        for week in todo:
            try:
                settle(week, yf, apply_it, force)
            except SystemExit as e:
                print("  Week %d not settled - will retry next run. %s" % (week, e))
            except Exception as e:
                print("  Week %d not settled - will retry next run. %r" % (week, e))
        sys.exit(0)
    elif len(weeks) == 1:
        settle(int(weeks[0]), yf, apply_it, force)
    else:
        sys.exit("Usage: settle_week.py <week> [--apply] [--force] [--yf-dir DIR]\n"
                 "       settle_week.py --auto --apply")
