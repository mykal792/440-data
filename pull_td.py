#!/usr/bin/env python3
"""
pull_td.py - the Touchdown Syndicate board (anytime-TD picks, Sunday games only).

Writes:
    docs/td/current.json    this week's board: Sunday games, the players to pick
                            from, FanDuel anytime-TD odds, and live touchdowns
    docs/td/w<N>.json       the same file, kept for every week (Results tab)
    docs/td/index.json      list of weeks with a file
    docs/td/studs.json      this week's top 15 touchdown scorers (the site caps how
                            often one member can pick each of them, see build_studs)

The site (440andfriends, /td-syndicate) reads these. The PICKS themselves live in
Supabase (td_picks, migration 015) - this script never sees them and needs no
database key. It tracks touchdowns for every player on the board instead.

Sources:
  - nflverse (free CSVs on GitHub): the schedule, every player's weekly stats
    (to rank who goes on the board) and the injury report.
  - The Odds API (the-odds-api.com, key in the ODDS_API_KEY secret): FanDuel's
    anytime-TD odds. Pulled at most once a day Wednesday to Saturday (after 9 AM
    ET) and twice on Sunday morning (9 AM and 11 AM), about 12 credits a pull,
    roughly 300 credits a month. Skipped when fewer than 30 credits are left.
  - Yahoo Fantasy (the league's own token, like every other script here): each
    player's rushing + receiving touchdowns, live, and whether he played at all.
    A player who didn't play (ruled out, inactive) gets "out": 1 and his pick
    doesn't count: no parlay leg, no $0.50, not on the leaderboard.
  - ESPN's public scoreboard (no key): game clock and score for the Live tab only.

The week: the board is the week whose Sunday games come next. It moves to the
following week 6 hours after the Sunday night game kicks off. Picks lock
Sunday 12:00 PM ET. Thursday, Saturday and Monday games are left out on purpose.

Runs inside the Live scoring workflow every 10 minutes. Most runs only refresh
the live part (and only on Sundays); the board is rebuilt every 3 hours until
the lock and then frozen.

    python3 pull_td.py                  # normal run
    python3 pull_td.py --dry-run        # print a summary, write nothing
    python3 pull_td.py --week 13        # force a week (testing)
"""

import argparse
import csv
import io
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent
OUT = REPO / "docs" / "td"
CACHE = Path("/tmp/nflverse")
NFLVERSE = "https://github.com/nflverse/nflverse-data/releases/download/"
ODDS_API = "https://api.the-odds-api.com/v4/sports/americanfootball_nfl/"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/"
ET = ZoneInfo("America/New_York")
UTC = timezone.utc

SHOW = {"QB": 1, "RB": 2, "WR": 3, "TE": 1}      # on the board, per team
MORE = {"QB": 0, "RB": 2, "WR": 2, "TE": 1}      # extra names, found by search only
RECENT_WEEKS = 4                                 # board ranking: points over the team's last 4 games
BOARD_EVERY = timedelta(hours=3)
MIN_CREDITS = 30
STUDS = 15                                       # the top scorers list: how many players
STUDS_LAST_SEASON_WEEKS = 4                      # weeks 1-4 use last season's list, then this season's (the board ranks the same way)
ROOKIE_PICKS = 64                                # weeks 1-4: rookies drafted this high are always searchable

# ESPN / The Odds API team names -> nflverse codes
ESPN_FIX = {"WSH": "WAS", "LAR": "LA", "JAC": "JAX"}
FULL = {
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL", "Buffalo Bills": "BUF",
    "Carolina Panthers": "CAR", "Chicago Bears": "CHI", "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE",
    "Dallas Cowboys": "DAL", "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX", "Kansas City Chiefs": "KC",
    "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC", "Los Angeles Rams": "LA", "Miami Dolphins": "MIA",
    "Minnesota Vikings": "MIN", "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT", "San Francisco 49ers": "SF",
    "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB", "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
}


def log(*a):
    print("[td]", *a, flush=True)


def norm(name):
    """'Amon-Ra St. Brown Jr.' -> 'amonra st brown'  (for matching across sources)"""
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.'`’]", "", s).replace("-", " ")
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


def get(url, timeout=30, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "440-data league bot", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), dict(r.headers)


def get_json(url, timeout=30):
    body, headers = get(url, timeout)
    return json.loads(body), headers


def nflverse_csv(rel, max_age_hours=3):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / rel.replace("/", "__")
    fresh = path.exists() and (datetime.now().timestamp() - path.stat().st_mtime) < max_age_hours * 3600
    if not fresh:
        body, _ = get(NFLVERSE + rel, timeout=90)
        path.write_bytes(body)
    return list(csv.DictReader(io.StringIO(path.read_text())))


def kickoff(g):
    """nflverse gameday + gametime (ET) -> aware UTC datetime"""
    t = datetime.strptime(g["gameday"] + " " + (g["gametime"] or "13:00"), "%Y-%m-%d %H:%M")
    return t.replace(tzinfo=ET).astimezone(UTC)


def iso(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) if s else None


def pick_week(games, season, now, force=None):
    """-> (week, [sunday games], [other games that week])"""
    by_week = defaultdict(list)
    for g in games:
        if g["season"] == str(season) and g["game_type"] == "REG":
            by_week[int(g["week"])].append(g)
    for w in sorted(by_week):
        if force and w != force:
            continue
        sun = [g for g in by_week[w] if datetime.strptime(g["gameday"], "%Y-%m-%d").weekday() == 6]
        if not sun:
            continue
        last = max(kickoff(g) for g in sun)
        if force or now < last + timedelta(hours=6):
            other = [g for g in by_week[w] if g not in sun]
            return w, sorted(sun, key=lambda g: (kickoff(g), g["away_team"])), other
    return None, [], []


def lock_time(sun_games):
    d = datetime.strptime(min(g["gameday"] for g in sun_games), "%Y-%m-%d")
    return datetime(d.year, d.month, d.day, 12, 0, tzinfo=ET).astimezone(UTC)


# --- the board ---------------------------------------------------------------

def opening_board(season, week, teams, stats):
    """Weeks 1-4: too few games to go on, so players rank by last season's points (plus this
    season's so far) and show last season's touchdowns, on the team they play for now (nflverse
    roster). Rookies have no last season: they rank by what they've done, then by draft spot.
    -> (cands like build_board's, latest)"""
    def f(r, k):
        try:
            return float(r.get(k) or 0)
        except ValueError:
            return 0.0
    pts, tds = defaultdict(float), defaultdict(int)
    for r in nflverse_csv("stats_player/stats_player_week_%d.csv" % (season - 1)):
        if r["season_type"] == "REG":
            pts[r["player_id"]] += f(r, "fantasy_points_ppr")
            tds[r["player_id"]] += int(f(r, "rushing_tds") + f(r, "receiving_tds"))
    for r in stats:
        if r["season_type"] == "REG" and int(r["week"]) < week:
            pts[r["player_id"]] += f(r, "fantasy_points_ppr")
    cands, latest = defaultdict(list), {}
    for r in nflverse_csv("rosters/roster_%d.csv" % season):
        pid, pos, team = r["gsis_id"], r["position"], r["team"]
        if not pid or pos not in SHOW or r["status"] in ("CUT", "RET", "DEV"):
            continue
        latest[pid] = {"player_id": pid, "player_display_name": r["full_name"], "position": pos, "team": team, "td": tds[pid]}
        if team not in teams:
            continue
        spot = int(f(r, "draft_number")) if r["rookie_year"] == str(season) else 0
        p = {"id": pid, "n": r["full_name"], "p": pos, "t": team, "td": tds[pid]}
        cands[(team, pos)].append((pts[pid], -(spot or 999), p, 0 < spot <= ROOKIE_PICKS))
    return cands, latest


def build_board(season, week, sun_games):
    early = week <= STUDS_LAST_SEASON_WEEKS
    try:
        stats = nflverse_csv("stats_player/stats_player_week_%d.csv" % season)
    except Exception as e:
        if not early:
            raise
        log("no %d stats yet:" % season, e)      # normal before week 1's games are in
        stats = []
    try:
        injuries = nflverse_csv("injuries/injuries_%d.csv" % season)
    except Exception as e:                       # the injury report is a bonus, never a blocker
        log("injury report skipped:", e)
        injuries = []
    teams = {g["away_team"] for g in sun_games} | {g["home_team"] for g in sun_games}

    team_weeks = defaultdict(set)                # weeks each team has played
    latest = {}                                  # player -> their latest row (current team)
    rows = defaultdict(list)
    for r in stats:
        if r["season_type"] != "REG" or int(r["week"]) >= week:
            continue
        team_weeks[r["team"]].add(int(r["week"]))
        rows[r["player_id"]].append(r)
        if r["player_id"] not in latest or int(r["week"]) > int(latest[r["player_id"]]["week"]):
            latest[r["player_id"]] = r

    status = {}
    for r in injuries:
        if r.get("week") == str(week) and r.get("report_status"):
            status[r["gsis_id"]] = r["report_status"]

    def f(r, k):
        try:
            return float(r.get(k) or 0)
        except ValueError:
            return 0.0

    if early:
        cands, latest = opening_board(season, week, teams, stats)
        rookies = {c[2]["id"] for lst in cands.values() for c in lst if c[3]}
        cands = {k: [c[:3] for c in lst] for k, lst in cands.items()}
        return finish_board(cands, status, teams, rookies), latest

    cands = defaultdict(list)                    # (team, pos) -> [(score, season pts, player)]
    for pid, last in latest.items():
        pos, team = last["position"], last["team"]
        if pos not in SHOW or team not in teams:
            continue
        recent = sorted(team_weeks[team])[-RECENT_WEEKS:]
        mine = rows[pid]
        score = sum(f(r, "fantasy_points_ppr") for r in mine if int(r["week"]) in recent and r["team"] == team)
        total = sum(f(r, "fantasy_points_ppr") for r in mine)
        tds = int(sum(f(r, "rushing_tds") + f(r, "receiving_tds") for r in mine))
        cands[(team, pos)].append((score, total, {
            "id": pid, "n": last["player_display_name"], "p": pos, "t": team, "td": tds}))

    return finish_board(cands, status, teams), latest


def finish_board(cands, status, teams, always=()):
    """Ranks each team's players at each position; `always` = ids kept as search-only extras"""
    players = {}
    for (team, pos), lst in cands.items():
        lst.sort(key=lambda x: (-x[0], -x[1]))
        out = [c for c in lst if status.get(c[2]["id"]) != "Out"]
        for _, _, p in lst[: SHOW[pos] + MORE[pos]]:
            if status.get(p["id"]) == "Out":     # kept so a pick on him is still tracked; not pickable
                p.update(r=99, x=1, inj="O")
                players[p["id"]] = p
        cut = SHOW[pos] + MORE[pos]
        for i, (_, _, p) in enumerate(out[:cut] + [c for c in out[cut:] if c[2]["id"] in always]):
            p["r"] = i
            if i >= SHOW[pos]:
                p["x"] = 1                       # search-only
            if status.get(p["id"]) in ("Questionable", "Doubtful"):
                p["inj"] = status[p["id"]][0]    # Q / D
            players[p["id"]] = p
    log("board: %d players for %d teams" % (len(players), len(teams)))
    return players


# --- the top scorers list --------------------------------------------------------
# The site lets a member pick each player on this list only so many times a season
# (440andfriends src/lib/td.js + migration 071; the database reads studs.json itself).
# Weeks 1-4: last season's leaders. Week 5 on: this season's, redone every Tuesday
# morning once Monday night's game is in the stats, then left alone until the next
# Tuesday. Until it is redone the file keeps the week before's list, and so does the site.

def td_leaders(stats, before=None):
    """The STUDS players with the most rushing + receiving TDs in the regular season
    (weeks before `before`); ties go to more PPR points, then the player id."""
    def f(r, k):
        try:
            return float(r.get(k) or 0)
        except ValueError:
            return 0.0
    sums = {}
    for r in sorted(stats, key=lambda r: int(r["week"])):
        if r["season_type"] != "REG" or (before and int(r["week"]) >= before):
            continue
        x = sums.setdefault(r["player_id"], {"td": 0, "pts": 0.0})
        x["td"] += int(f(r, "rushing_tds") + f(r, "receiving_tds"))
        x["pts"] += f(r, "fantasy_points_ppr")
        x.update(n=r["player_display_name"], p=r["position"], t=r["team"])
    top = sorted((i for i in sums if sums[i]["td"] > 0), key=lambda i: (-sums[i]["td"], -sums[i]["pts"], i))[:STUDS]
    return [{"id": i, "n": sums[i]["n"], "p": sums[i]["p"], "t": sums[i]["t"], "td": sums[i]["td"]} for i in top]


def build_studs(season, week, sun_games, games, now):
    """-> this week's studs.json, or None when it isn't time to redo it yet"""
    if week <= STUDS_LAST_SEASON_WEEKS:
        src, stats = season - 1, nflverse_csv("stats_player/stats_player_week_%d.csv" % (season - 1))
        players = td_leaders(stats)
    else:
        tue = datetime.strptime(min(g["gameday"] for g in sun_games), "%Y-%m-%d") - timedelta(days=5)
        if now < datetime(tue.year, tue.month, tue.day, 6, 30, tzinfo=ET):
            return None
        src, stats = season, nflverse_csv("stats_player/stats_player_week_%d.csv" % season)
        played = {t for g in games if g["season"] == str(season) and g["game_type"] == "REG" and int(g["week"]) == week - 1
                  for t in (g["away_team"], g["home_team"])}
        have = {r["team"] for r in stats if r["season_type"] == "REG" and int(r["week"]) == week - 1}
        # last week's stats not all posted: wait for them, but not past Wednesday 9 AM
        if played - have and now < datetime(tue.year, tue.month, tue.day, 9, 0, tzinfo=ET) + timedelta(days=1):
            log("top scorers: waiting on last week's stats for", ", ".join(sorted(played - have)))
            return None
        players = td_leaders(stats, before=week)
    if len(players) < STUDS:
        log("top scorers: only %d found, list left alone" % len(players))
        return None
    return {"season": season, "week": week, "from_season": src, "updated": iso(now), "players": players}


def update_studs(season, week, sun_games, games, now, write=True):
    path = OUT / "studs.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    if (old.get("season"), old.get("week")) == (season, week):
        return                                   # this week's list is set
    new = build_studs(season, week, sun_games, games, now)
    if not new:
        return
    log("top scorers, week %d (from %d): %s" % (week, new["from_season"], ", ".join("%s %d" % (p["n"], p["td"]) for p in new["players"])))
    if write:
        OUT.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(new, separators=(",", ":"), sort_keys=True) + "\n")


# --- odds ----------------------------------------------------------------------

def odds_due(state, lock, now):
    if now >= lock or lock - now > timedelta(days=7):   # nothing months ahead of week 1
        return False
    et = now.astimezone(ET)
    last = parse_iso(state.get("odds_updated"))
    last_et = last.astimezone(ET) if last else None
    if et.weekday() == 6:                         # Sunday: 9 AM and 11 AM
        for h in (11, 9):
            if et.hour >= h:
                slot = et.replace(hour=h, minute=0, second=0, microsecond=0)
                return not last_et or last_et < slot
        return False
    if et.weekday() in (2, 3, 4, 5) and et.hour >= 9:   # Wed-Sat after 9 AM, once a day
        return not last_et or last_et.date() != et.date()
    return False


def pull_odds(key, sun_games, players, latest):
    """-> ({player_id: '+120'}, credits_left, extra players found only in the odds)"""
    events, _ = get_json(ODDS_API + "events?" + urllib.parse.urlencode({"apiKey": key, "dateFormat": "iso"}))
    want = {(g["away_team"], g["home_team"]): g for g in sun_games}
    by_team = defaultdict(dict)                   # team -> {norm name: player}
    for p in players.values():
        by_team[p["t"]][norm(p["n"])] = p
    pool = defaultdict(dict)                      # every player with stats this season, for names off the board
    for pid, r in latest.items():
        if r["position"] in SHOW:
            pool[r["team"]][norm(r["player_display_name"])] = r

    odds, extra, left = {}, {}, None
    for ev in events:
        a, h = FULL.get(ev.get("away_team")), FULL.get(ev.get("home_team"))
        if (a, h) not in want:
            continue
        url = ODDS_API + "events/%s/odds?%s" % (ev["id"], urllib.parse.urlencode({
            "apiKey": key, "bookmakers": "fanduel", "markets": "player_anytime_td", "oddsFormat": "american"}))
        try:
            data, headers = get_json(url)
        except Exception as e:
            log("odds failed for %s @ %s: %s" % (a, h, e))
            continue
        left = headers.get("x-requests-remaining", headers.get("X-Requests-Remaining", left))
        for bk in data.get("bookmakers", []):
            for mk in bk.get("markets", []):
                if mk.get("key") != "player_anytime_td":
                    continue
                for o in mk.get("outcomes", []):
                    name = o.get("description") or o.get("name")
                    if o.get("description") and str(o.get("name", "")).lower() == "no":
                        continue
                    price = o.get("price")
                    if price is None:
                        continue
                    nm = norm(name)
                    hit = by_team[a].get(nm) or by_team[h].get(nm)
                    if not hit:
                        r = pool[a].get(nm) or pool[h].get(nm)
                        if r:                     # posted by FanDuel but not on the board: searchable extra
                            hit = {"id": r["player_id"], "n": r["player_display_name"], "p": r["position"],
                                   "t": r["team"], "td": r.get("td", 0), "x": 1, "r": 9}
                            extra[hit["id"]] = hit
                    if hit:
                        odds[hit["id"]] = ("+%d" % price) if price > 0 else str(int(price))
        log("odds %s @ %s: %d players so far" % (a, h, len(odds)))
    return odds, left, extra


# --- live ------------------------------------------------------------------------

def espn_live(sun_games, players):
    """-> ({game_id: {state, clock, as, hs}}, {}) - game clock and score only"""
    dates = sorted({g["gameday"].replace("-", "") for g in sun_games})
    by_espn = {g["espn"]: g for g in sun_games if g.get("espn")}
    by_teams = {(g["away_team"], g["home_team"]): g for g in sun_games}
    status, tds = {}, {}
    idx = defaultdict(dict)
    for p in players.values():
        idx[p["t"]][norm(p["n"])] = p["id"]
    for d in dates:
        sb, _ = get_json(ESPN + "scoreboard?dates=" + d)
        for ev in sb.get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            side = {c.get("homeAway"): c for c in comp.get("competitors", [])}
            ab = lambda c: ESPN_FIX.get(c["team"]["abbreviation"], c["team"]["abbreviation"])
            if "home" not in side or "away" not in side:
                continue
            g = by_espn.get(str(ev.get("id"))) or by_teams.get((ab(side["away"]), ab(side["home"])))
            if not g:
                continue
            st = (ev.get("status") or {}).get("type", {})
            state = st.get("state", "pre")
            status[g["game_id"]] = {"state": state, "clock": st.get("shortDetail", ""),
                                    "as": side["away"].get("score"), "hs": side["home"].get("score")}
    return status, tds


# --- Yahoo: touchdowns (the same Yahoo feed the rest of the league data uses) -----
# Each board player is matched to his Yahoo player key once (docs/td/yahoo-ids.json):
# first from the DynastyProcess id table (nflverse id -> Yahoo id), then by a Yahoo
# name search for anyone missing (rookies), matched on name + team.
# Stats: league/<key>/players;player_keys=.../stats;type=week;week=N, 25 players a call,
# only for games that have kicked off. Rushing TD = stat 10, receiving TD = stat 13.
# Didn't play (ruled out / inactive): Yahoo's games-played stat (0) is 0 once his game
# is over, or Yahoo lists him Out after the lock -> "out": 1, and the pick doesn't count.

IDMAP = OUT / "yahoo-ids.json"
DP_IDS = "https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_playerids.csv"
YAHOO_TEAM_FIX = {"LAR": "LA", "WSH": "WAS", "JAC": "JAX"}
OUT_STATUS = {"O", "IR", "IR-R", "PUP-P", "PUP-R", "NFI-A", "NFI-R", "SUSP", "NA", "DNR", "COVID-19"}
SEARCH_CAP = 120                                 # Yahoo name searches per run, at most
GAME_LENGTH = timedelta(hours=4, minutes=30)     # "over" by the clock if ESPN can't say


def yahoo_token():
    import yahoo_common as yc
    here = os.getcwd()
    try:
        return yc.get_token(os.environ.get("YF_DIR") or str(REPO))
    finally:
        os.chdir(here)


def yahoo_fetch(path, token):
    import yahoo_common as yc
    try:
        return yc.fetch(path, token)
    except SystemExit as e:                      # yc.fetch exits on errors; don't take the run down
        msg = str(e)
        raise RuntimeError(msg[:120] + ' ... ' + msg[-400:] if len(msg) > 520 else msg)


def yahoo_players(payload):
    """-> [(meta dict, {stat_id: value} or None)] from any league/.../players response"""
    import yahoo_common as yc
    league = payload.get("fantasy_content", {}).get("league") or []
    box = yc.find_key(league[1:] if isinstance(league, list) else [league], "players") or {}
    out = []
    for item in yc.numbered(box):
        pl = item.get("player") or []
        meta = yc.merge_meta(pl[0] if pl else [])
        stats = None
        for part in pl[1:]:
            if isinstance(part, dict) and "player_stats" in part:
                stats = yc._parse_stat_block(part["player_stats"])
        out.append((meta, stats))
    return out


def yteam(meta):
    t = (meta.get("editorial_team_abbr") or "").upper()
    return YAHOO_TEAM_FIX.get(t, t)


def yahoo_map(token, players, now):
    """Fill docs/td/yahoo-ids.json for every board player. -> {gsis_id: player_key}"""
    import yahoo_common as yc
    gk = yc.game_key()
    m = json.loads(IDMAP.read_text()) if IDMAP.exists() else {}
    keys, miss = m.setdefault("keys", {}), m.setdefault("miss", {})
    need = [p for p in players.values() if p["id"] not in keys]
    if need:
        try:
            body, _ = get(DP_IDS, timeout=60)
            dp = {r["gsis_id"]: r["yahoo_id"] for r in csv.DictReader(io.StringIO(body.decode()))
                  if r.get("gsis_id") not in (None, "", "NA") and r.get("yahoo_id") not in (None, "", "NA")}
            for p in need:
                if p["id"] in dp:
                    keys[p["id"]] = "%s.p.%s" % (gk, dp[p["id"]].split(".")[0])
        except Exception as e:
            log("id table skipped:", e)
    searched = 0
    for p in players.values():
        if p["id"] in keys or searched >= SEARCH_CAP:
            continue
        tried = parse_iso(miss.get(p["id"]))
        if tried and now - tried < timedelta(hours=20):
            continue
        words = [w for w in norm(p["n"]).split() if w]
        if not words:
            continue
        found = []
        for term in (" ".join(words), words[-1]):
            searched += 1
            try:
                found = yahoo_players(yahoo_fetch("league/%s/players;search=%s" % (
                    yc.LEAGUE_KEY, urllib.parse.quote(term)), token))
            except Exception as e:
                log("yahoo search failed:", p["n"], e)
            if any(norm((mt.get("name") or {}).get("full", "")) == norm(p["n"]) for mt, _ in found):
                break
        same = [mt for mt, _ in found if norm((mt.get("name") or {}).get("full", "")) == norm(p["n"])]
        hit = [mt for mt in same if yteam(mt) == p["t"]] or (same if len(same) == 1 else [])
        if hit:
            keys[p["id"]] = hit[0]["player_key"]; miss.pop(p["id"], None)
        else:
            miss[p["id"]] = iso(now)
    left = [p["n"] for p in players.values() if p["id"] not in keys]
    log("yahoo ids: %d of %d matched, %d searches%s" % (len(players) - len(left), len(players), searched,
        (", unmatched: " + ", ".join(left[:12])) if left else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    IDMAP.write_text(json.dumps(m, indent=0, sort_keys=True) + "\n")
    return keys


players_name = {}


def yahoo_stats(token, keys, pids, week):
    """-> {gsis_id: (meta, stats)} for the given board players"""
    import yahoo_common as yc
    back = {keys[i]: i for i in pids if keys.get(i)}
    bad = []
    res = {}

    def batch(ks):
        try:
            payload = yahoo_fetch("league/%s/players;player_keys=%s/stats;type=week;week=%d"
                                  % (yc.LEAGUE_KEY, ",".join(ks), week), token)
        except RuntimeError as e:
            if len(ks) == 1:                     # a key Yahoo won't take: forget it, search again later
                log("yahoo key refused:", ks[0], players_name.get(back[ks[0]], ""), str(e)[-160:])
                bad.append(back[ks[0]]); return
            h = len(ks) // 2
            batch(ks[:h]); batch(ks[h:]); return
        for meta, stats in yahoo_players(payload):
            if meta.get("player_key") in back:
                res[back[meta["player_key"]]] = (meta, stats or {})

    ks = list(back)
    for i in range(0, len(ks), 25):
        batch(ks[i:i + 25])
    if bad and IDMAP.exists():
        m = json.loads(IDMAP.read_text())
        for pid in bad:
            m.get("keys", {}).pop(pid, None)
        IDMAP.write_text(json.dumps(m, indent=0, sort_keys=True) + "\n")
    return res


def did_not_play(stats):
    """True / None (can't tell) from one player's Yahoo week stats. Yahoo has no
    games-played stat; a player who never got on the field comes back with bare
    number zeros (or dashes), one who played with text values ("0", "66")."""
    vals = list(stats.values())
    if vals and all(v in (None, "", "-") or (not isinstance(v, str) and not v) for v in vals):
        return True
    return None


def yahoo_live(token, players, sun_games, live, week, now, lock):
    """Sets p["s"] (rushing + receiving TDs) and p["out"] on board players whose game started."""
    keys = yahoo_map(token, players, now)
    game_of = {}
    for g in sun_games:
        for t in (g["away_team"], g["home_team"]):
            game_of[t] = g
    started = [p["id"] for p in players.values() if p["t"] in game_of and now >= kickoff(game_of[p["t"]])]
    if not started:
        return 0
    got = yahoo_stats(token, keys, started, week)
    for pid in started:
        p, g = players[pid], game_of[players[pid]["t"]]
        if pid not in got:
            continue
        meta, st = got[pid]
        def n(k):
            try:
                return int(float(st.get(k) or 0))
            except ValueError:
                return 0
        p["s"] = n("10") + n("13")
        over = (live.get(g["game_id"]) or {}).get("state") == "post" or now >= kickoff(g) + GAME_LENGTH
        dnp = did_not_play(st) if over else None
        if p["s"] == 0 and (dnp or (now >= lock and (meta.get("status") or "") in OUT_STATUS)):
            p["out"] = 1
        else:
            p.pop("out", None)
    return len(got)


def yahoo_probe(week, players):
    """--yahoo-probe N: match ids and print week N's Yahoo stats for the board. Writes nothing."""
    token = yahoo_token()
    now = datetime.now(UTC)
    players_name.update({k: p["n"] for k, p in players.items()})
    keys = yahoo_map(token, players, now)
    got = yahoo_stats(token, keys, list(players), week)
    seen = defaultdict(int)
    for _, st in got.values():
        for k in st:
            seen[k] += 1
    log("probe week %d: stats for %d of %d players; stat ids seen: %s" % (week, len(got), len(players), dict(sorted(seen.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 999))))
    for pid, (meta, st) in list(got.items())[:2]:
        log("sample", players[pid]["n"], json.dumps(meta)[:300], json.dumps(st))
    for pid, (meta, st) in got.items():
        p = players[pid]
        td = sum(int(float(st.get(k) or 0)) for k in ("10", "13") if (st.get(k) or "-") != "-")
        dnp = did_not_play(st)
        if td or dnp or meta.get("status") or not all(isinstance(v, str) for v in st.values()):
            log("  %-26s %-3s td=%d gp=%s dnp=%s status=%s" % (p["n"], p["t"], td, st.get("0"), dnp, meta.get("status", "")))


def settle_weeks(season):
    """Finished weeks get a final check against nflverse's official weekly stats
    (posted a day or two after the games): touchdowns, and who actually played.
    Fixes the rare Yahoo call where a player got on the field without a touch."""
    todo = []
    for f in sorted(OUT.glob("w*.json")):
        d = json.loads(f.read_text())
        if d.get("final") and not d.get("settled") and d.get("season") == season:
            todo.append((f, d))
    if not todo:
        return
    stats = nflverse_csv("stats_player/stats_player_week_%d.csv" % season)
    for f, d in todo:
        rows = {r["player_id"]: r for r in stats if r["week"] == str(d["week"]) and r["season_type"] == "REG"}
        if not rows:
            continue
        def n(r, k):
            try:
                return int(float(r.get(k) or 0))
            except ValueError:
                return 0
        fixed = 0
        for pid, p in d["players"].items():
            r = rows.get(pid)
            s = n(r, "rushing_tds") + n(r, "receiving_tds") if r else 0
            out = r is None
            if p.get("s") != s or bool(p.get("out")) != out:
                fixed += 1
            p["s"] = s
            if out:
                p["out"] = 1
            else:
                p.pop("out", None)
        d["settled"] = True
        text = json.dumps(d, separators=(",", ":"), sort_keys=True) + "\n"
        f.write_text(text)
        cur = OUT / "current.json"
        if cur.exists() and json.loads(cur.read_text()).get("week") == d["week"]:
            cur.write_text(text)
        log("settled week %d from nflverse (%d players changed)" % (d["week"], fixed))


# --- main --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--week", type=int)
    ap.add_argument("--season", type=int)
    ap.add_argument("--force-odds", action="store_true", help="pull odds now (spends credits)")
    ap.add_argument("--yahoo-probe", type=int, metavar="WEEK", help="test: print Yahoo stats for WEEK, write nothing")
    args = ap.parse_args()

    now = datetime.now(UTC)
    season = args.season or (now.year if now.month >= 3 else now.year - 1)
    games = nflverse_csv("schedules/games.csv")
    if not args.dry_run and not args.yahoo_probe:
        try:
            settle_weeks(season)
        except Exception as e:
            log("settle skipped:", e)
    week, sun, other = pick_week(games, season, now, args.week)
    if not week:
        log("no Sunday games left this season"); return
    lock = lock_time(sun)
    path = OUT / ("w%d.json" % week)
    state = json.loads(path.read_text()) if path.exists() else {}
    if state.get("season") != season:            # last year's file for this week: start clean
        state = {}
    log("week %d, %d Sunday games, lock %s" % (week, len(sun), iso(lock)))

    # 0. the top scorers list (the pick cap); never a blocker for the board
    if not args.yahoo_probe:
        try:
            update_studs(season, week, sun, games, now, write=not args.dry_run)
        except Exception as e:
            log("top scorers skipped:", e)

    # 1. the board: rebuilt every 3 hours until the lock, then frozen
    built = parse_iso(state.get("board_updated"))
    if not state.get("players") or (now < lock and (not built or now - built > BOARD_EVERY)):
        players, latest = build_board(season, week, sun)
        # keep odds already pulled, and any odds-only extras
        for pid, p in (state.get("players") or {}).items():
            if pid in players and p.get("o"):
                players[pid]["o"] = p["o"]
            elif pid not in players and p.get("o") and p.get("x"):
                players[pid] = p
        state["players"] = players
        state["board_updated"] = iso(now)
        if not args.dry_run and not args.yahoo_probe:
            try:                                 # match Yahoo ids now, so Sunday's first run is quick
                yahoo_map(yahoo_token(), players, now)
            except Exception as e:
                log("yahoo ids skipped:", e)
    else:
        latest = None
    players = state["players"]

    if args.yahoo_probe:
        yahoo_probe(args.yahoo_probe, players); return

    # 2. FanDuel odds
    key = os.environ.get("ODDS_API_KEY", "").strip()
    credits = state.get("odds_credits_left")
    if key and (args.force_odds or odds_due(state, lock, now)) and (credits is None or int(credits) >= MIN_CREDITS):
        if latest is None:
            _, latest = build_board(season, week, sun)
        try:
            odds, left, extra = pull_odds(key, sun, players, latest)
            for pid, p in extra.items():
                players.setdefault(pid, p)
            for pid, o in odds.items():
                players[pid]["o"] = o
            if odds:
                state["odds_updated"] = iso(now)
            state["odds_credits_left"] = int(left) if left not in (None, "") else credits
            log("odds: %d players priced, %s credits left" % (len(odds), state["odds_credits_left"]))
        except Exception as e:
            log("odds pull failed:", e)
    elif not key:
        log("no ODDS_API_KEY - odds skipped")

    # 3. live touchdowns (from 10 minutes before the first kickoff)
    first = min(kickoff(g) for g in sun)
    live = {}
    if now >= first - timedelta(minutes=10) and not state.get("final"):
        try:
            live, _ = espn_live(sun, players)
        except Exception as e:
            log("ESPN scoreboard skipped (clock/score only):", e)
        try:
            n = yahoo_live(yahoo_token(), players, sun, live, week, now, lock)
            log("yahoo: stats for %d players, %d with a touchdown, %d didn't play" % (
                n, sum(1 for p in players.values() if p.get("s")), sum(1 for p in players.values() if p.get("out"))))
        except Exception as e:
            log("yahoo touchdowns failed:", e)
        last_kick = max(kickoff(g) for g in sun)
        done = lambda g: (live.get(g["game_id"]) or {}).get("state") == "post"
        if all(done(g) for g in sun) or now >= last_kick + timedelta(hours=6):
            state["final"] = True
    prev = {g["id"]: g for g in state.get("games", [])}

    state.update({
        "td_season": season - 1 if week <= STUDS_LAST_SEASON_WEEKS else season,   # whose touchdowns "td" counts
        "season": season, "week": week, "lock": iso(lock), "updated": iso(now),
        "games": [{
            "id": g["game_id"], "a": g["away_team"], "h": g["home_team"], "kick": iso(kickoff(g)),
            **{k: v for k, v in (live.get(g["game_id"]) or prev.get(g["game_id"], {})).items()
               if k in ("state", "clock", "as", "hs")},
        } for g in sun],
        "left_out": ["%s @ %s (%s)" % (g["away_team"], g["home_team"], g["weekday"][:3]) for g in other],
    })
    playing = {g["away_team"] for g in games if g["season"] == str(season) and g["week"] == str(week)} | \
              {g["home_team"] for g in games if g["season"] == str(season) and g["week"] == str(week)}
    state["byes"] = sorted(set(FULL.values()) - playing)

    if args.dry_run:
        shown = [p for p in players.values() if not p.get("x")]
        log("dry run: %d on the board, %d with odds, final=%s" % (len(shown), sum(1 for p in players.values() if p.get("o")), state.get("final")))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    text = json.dumps(state, separators=(",", ":"), sort_keys=True)
    path.write_text(text + "\n")
    (OUT / "current.json").write_text(text + "\n")
    weeks = sorted(int(p.stem[1:]) for p in OUT.glob("w*.json"))
    (OUT / "index.json").write_text(json.dumps({"season": season, "weeks": weeks, "current": week}) + "\n")
    log("wrote", path.name)


if __name__ == "__main__":
    main()
