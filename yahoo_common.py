#!/usr/bin/env python3
"""
yahoo_common.py - 440 & Friends, shared Yahoo Fantasy plumbing.

Everything that touches the Yahoo API or its JSON lives here, so the three
scripts that use it can't drift apart:

    pull_live.py       scoreboard.json + bonus.json   (live, every 10 min)
    pull_standings.py  season.json                    (weekly, after games)
    settle_week.py     winner proposal -> bank-ledger.json (by hand)

TRAPS, learned 2026-09-01:

  - The yahoofantasy library reads .yahoofantasy from the CURRENT WORKING
    DIRECTORY, not from home.  Pass yf_dir to get_token().

  - ctx._get_access_token() refreshes the token but returns None.  Call it for
    the side effect, then read ctx._access_token.

  - Do NOT use ctx.get_leagues().  The library's season table stops at 2025 and
    raises ValueError on 2026 before any network call.  We address the league
    by key instead, which sidesteps the table entirely.

  - Manager nicknames are NOT reliable identifiers.  Yahoo returns "M", "Mark",
    "Michael", "I'm Embarrassed".  Managers can change them mid-season.  Map on
    team_id, which is stable for the season.

  - Yahoo HTML-escapes names (&#39;).  Unescape before writing anything the site
    will render.

  - One call returns all ten rosters:
        league/<key>/teams/roster/players/stats;type=week;week=N
    Chaining teams under scoreboard does NOT work ("subresource teams not
    supported").  Fetch the scoreboard separately.

  - Yahoo requires an app to be manually activated against the Fantasy API
    after creation.  The permission checkbox and a successful consent screen are
    NOT sufficient.  Symptom is 403 "This application is not authorized to
    perform this action".  Email Yahoo Fantasy support with App ID, Client ID,
    and Yahoo ID.  Permissions cannot be added to an existing app, and an "&" in
    an app name makes the create form return a 500.
"""

import html
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# --- league identity ---------------------------------------------------------

SEASON = 2026
LEAGUE_KEY = "470.l.63529"      # 2025 was 461.l.29726
API = "https://fantasysports.yahooapis.com/fantasy/v2/"

# Next season: read the "renewed" field off this league's metadata to get the
# new key without waiting for any library update.  ("renew" points backwards.)

# Yahoo team_id -> site manager key.  Verified against Week 1 2026 matchups.
TEAM_MAP = {
    "1": "schilling",     # Schill The Thrill
    "2": "garrett",       # Anderton's Revenge
    "3": "hayden",        # Brian the MG
    "4": "greg",          # Deer Hunter
    "5": "scarpitti",     # Galaxy
    "6": "gangus",        # Gangus
    "7": "graham",        # Crackers
    "8": "coyne",         # LongLivePulledPork
    "9": "scotty",        # Reagan's Raiders
    "10": "anthony",      # OTPHJ
}

MANAGER_KEYS = list(TEAM_MAP.values())
DISPLAY = {k: k.upper() for k in MANAGER_KEYS}

# Roster slots, from league settings: QB, RB x2, WR x2, TE, W/R/T, K, DEF, BN x6, IR x2
STARTING_SLOTS = {"QB", "RB", "WR", "TE", "W/R/T", "K", "DEF"}
FLEX_SLOT = "W/R/T"
BENCH_SLOT = "BN"

REPO = Path(__file__).resolve().parent
CATEGORIES_FILE = REPO / "bonus-categories.json"

# Cache for the NFL-wide stat category table (stat_id -> name), used to read
# individual box-score lines (passing yards, INT, etc.) off each player.
# Resolved once via fetch_stat_categories() and written here, NOT re-fetched
# every run - see load_stat_categories().
STAT_CATEGORIES_FILE = REPO / "stat-categories.json"


def game_key():
    """The numeric game key ('470') off the front of LEAGUE_KEY ('470.l.63529').

    Stat category IDs are defined at the game level (i.e. shared by every NFL
    league in a season), so this is enough to look them up without a
    league-specific call.
    """
    return LEAGUE_KEY.split(".l.")[0]


# --- Yahoo JSON helpers ------------------------------------------------------
# Yahoo nests as lists of single-key dicts and dicts keyed by stringified ints.
# These absorb that so the code above stays readable.

def merge_meta(seq):
    """Flatten Yahoo's list-of-one-key-dicts into a single dict."""
    if isinstance(seq, dict):
        return dict(seq)
    out = {}
    for item in seq or []:
        if isinstance(item, dict):
            out.update(item)
        elif isinstance(item, list):
            out.update(merge_meta(item))
    return out


def numbered(container):
    """Yield values out of a Yahoo {'0':.., '1':.., 'count':N} pseudo-list."""
    if not isinstance(container, dict):
        return
    try:
        n = int(container.get("count", 0))
    except (TypeError, ValueError):
        return
    for i in range(n):
        item = container.get(str(i))
        if item is not None:
            yield item


def find_key(seq, key):
    """Find `key` anywhere in a Yahoo list-of-dicts wrapper."""
    if isinstance(seq, dict):
        return seq.get(key)
    for item in seq or []:
        if isinstance(item, dict) and key in item:
            return item[key]
    return None


def fnum(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def clean(text):
    return html.unescape(text) if isinstance(text, str) else text


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- auth + fetch ------------------------------------------------------------

def get_token(yf_dir=None):
    """Refresh and return a valid access token.

    yf_dir is the directory containing .yahoofantasy.  Defaults to $YF_DIR, then
    the current directory.  In GitHub Actions, write the credentials file into
    the workspace and leave this unset.
    """
    target = yf_dir or os.environ.get("YF_DIR") or os.getcwd()
    target = os.path.expanduser(target)
    if not os.path.exists(os.path.join(target, ".yahoofantasy")):
        sys.exit("No .yahoofantasy in %s\nRun 'yahoofantasy login' there, or set "
                 "YF_DIR." % target)
    os.chdir(target)

    from yahoofantasy import Context
    ctx = Context()
    ctx._get_access_token()        # refreshes; returns None
    token = ctx._access_token
    if not token:
        sys.exit("Could not obtain an access token. Re-run 'yahoofantasy login'.")
    return token


def fetch(path, token):
    import requests
    r = requests.get(API + path + "?format=json",
                     headers={"Authorization": "Bearer " + token}, timeout=30)
    if r.status_code == 403:
        sys.exit("403 from Yahoo for %s\n"
                 "The app is not activated against the Fantasy API. This is a "
                 "manual step on Yahoo's side - email Fantasy support with the "
                 "App ID, Client ID, and Yahoo ID.\n%s" % (path, r.text[:300]))
    if r.status_code != 200:
        sys.exit("Yahoo returned %s for %s\n%s" % (r.status_code, path, r.text[:400]))
    return r.json()


def fetch_rosters(token, week):
    """All ten rosters, as {team_id: payload}.

    TEN CALLS, ON PURPOSE. The league-wide form looks like an obvious
    optimisation and is a trap:

        league/<key>/teams/roster/players/stats;type=week;week=N

    returns 200 with all 150 players and their selected_position, but NO
    player_points blocks at all - verified 2026-09-01, with and without the
    type/week parameters. Every bonus would silently compute as 0.00 for the
    whole season. Only the per-team form carries points:

        team/<key>.t.<id>/roster/players/stats;type=week;week=N

    Ten calls per refresh is roughly 60/hour at a 10-minute cadence, which is
    well inside normal use.

    THE LINEUP HAS TO BE ASKED FOR BY WEEK TOO. "stats;type=week;week=N"
    only picks which week's POINTS come back; a plain "roster" is TODAY's
    lineup. Once Yahoo rolls to the next week (Tuesday morning), that is
    next week's lineup scored with last week's points - how week 13 of 2026
    paid Pick Six to the Bears, a defense Graham only started in week 14.
    "roster;week=N" pins the lineup to the week being scored.
    """
    out = {}
    for team_id in TEAM_MAP:
        try:
            out[team_id] = fetch(
                "team/%s.t.%s/roster;week=%d/players/stats;type=week;week=%d"
                % (LEAGUE_KEY, team_id, week, week), token)
        except SystemExit as e:
            # Insurance only: never let the week-pinned form take the whole
            # live board down. Today's lineup is right while week N is current.
            print("  ! roster;week=%d refused for team %s, using today's "
                  "lineup: %s" % (week, team_id, str(e)[:200]))
            out[team_id] = fetch(
                "team/%s.t.%s/roster/players/stats;type=week;week=%d"
                % (LEAGUE_KEY, team_id, week), token)
    return out


def fetch_scoreboard(token, week):
    return fetch("league/%s/scoreboard;week=%d" % (LEAGUE_KEY, week), token)


def fetch_standings(token):
    return fetch("league/%s/standings" % LEAGUE_KEY, token)


def fetch_league_meta(token):
    return merge_meta(fetch("league/" + LEAGUE_KEY, token)["fantasy_content"]["league"][0])


def fetch_stat_categories(token):
    """The NFL game's full stat table for this season: {stat_id, name, ...}.

    game/<key>/stat_categories - a "game" resource, not a "league" one, so
    this is one call for the whole season, not one per league or per week.
    NOT verified against a live response yet; the shape below is modeled on
    the same list-of-single-key-dicts pattern every other Yahoo resource in
    this file uses. Confirm with a real payload before trusting it blind.
    """
    return fetch("game/%s/stat_categories" % game_key(), token)


def current_week(token):
    return int(fnum(fetch_league_meta(token).get("current_week"), 1))


# --- parsers -----------------------------------------------------------------

def _parse_stat_block(raw):
    """A player's player_stats block -> {stat_id(str): value(str)}.

    Shape mirrors player_points: a "stats" list of {"stat": {"stat_id",
    "value"}} pairs. Silently returns {} for anything unexpected (a DNP
    player, a bye, or - until confirmed - a real payload that doesn't match
    this guess) rather than raising, since a missing stat line should mean
    "no stat line shown", not a crashed run.
    """
    if raw is None:
        return {}
    container = raw.get("stats") if isinstance(raw, dict) else find_key(raw, "stats")
    out = {}
    for item in container or []:
        stat = item.get("stat") if isinstance(item, dict) else None
        if not stat:
            continue
        sid = str(stat.get("stat_id", ""))
        if sid:
            out[sid] = stat.get("value")
    return out


def parse_stat_categories(payload):
    """fetch_stat_categories() payload -> {stat_id(str): name}.

    e.g. {"4": "Passing Yards", "9": "Rushing Yards", ...}. Not fixture-
    tested - see fetch_stat_categories().
    """
    game = payload.get("fantasy_content", {}).get("game")
    if not game:
        return {}
    cats = find_key(game if isinstance(game, list) else [game], "stat_categories") or {}
    stats_list = cats.get("stats") if isinstance(cats, dict) else None
    out = {}
    for item in stats_list or []:
        stat = item.get("stat") if isinstance(item, dict) else None
        if not stat:
            continue
        sid = str(stat.get("stat_id", ""))
        name = stat.get("name", "")
        if sid and name:
            out[sid] = name
    return out


def load_stat_categories(token=None, fixtures_dir=None):
    """id -> name for every stat category this season, from cache if present.

    Costs one extra API call the FIRST time this ever runs (or if
    stat-categories.json is deleted) - after that it's a local file read,
    same spirit as load_categories() for bonus-categories.json. Pass
    fixtures_dir when running offline; expects a stat_categories.json in
    that directory in the same shape fetch_stat_categories() returns. If
    neither a cache, a token, nor fixtures produce anything, returns {} and
    every player's stat line comes back empty rather than the run failing.
    """
    if fixtures_dir:
        fx = Path(fixtures_dir).expanduser() / "stat_categories.json"
        if fx.exists():
            return parse_stat_categories(json.loads(fx.read_text()))
        return {}
    if STAT_CATEGORIES_FILE.exists():
        return json.loads(STAT_CATEGORIES_FILE.read_text())
    if token is None:
        return {}
    id_to_name = parse_stat_categories(fetch_stat_categories(token))
    if id_to_name:
        STAT_CATEGORIES_FILE.write_text(json.dumps(id_to_name, indent=2) + "\n")
    return id_to_name


# Which Yahoo category NAMES feed each abbreviation on the Top Players stat
# line, and the order they're shown in. Names are copied from Yahoo's own
# scoring-category reference (help.yahoo.com/kb/SLN6490.html) - NOT yet
# checked against this league's actual stat_categories response, so treat
# these as a first draft. If a name doesn't match exactly (extra plural,
# different casing) that category will just never populate - it fails quiet,
# not loud, so it's worth spot-checking against stat-categories.json once
# that file exists.
STAT_ORDER = ["PASS YD", "RUSH YD", "REC YD", "REC", "TD", "INT", "FUM"]
STAT_NAME_BUCKETS = {
    "PASS YD": ["Passing Yards"],
    "RUSH YD": ["Rushing Yards"],
    "REC YD":  ["Receiving Yards"],
    "REC":     ["Receptions"],
    "TD":      ["Passing Touchdowns", "Rushing Touchdowns",
                "Receiving Touchdowns", "Return Touchdowns", "Touchdowns"],
    "INT":     ["Interceptions Thrown", "Interceptions Made", "Interceptions"],
    "FUM":     ["Fumble Lost", "Fumbles Lost"],
}


def resolve_stat_buckets(id_to_name):
    """{stat_id: name} -> {abbrev: set(stat_id)} using STAT_NAME_BUCKETS."""
    out = {abbrev: set() for abbrev in STAT_NAME_BUCKETS}
    for sid, name in (id_to_name or {}).items():
        for abbrev, names in STAT_NAME_BUCKETS.items():
            if name in names:
                out[abbrev].add(sid)
    return out


def summarize_stats(raw_stats, buckets):
    """A player's raw_stats + the resolved buckets -> the Top Players stat
    line: only non-zero categories, in STAT_ORDER, as
    [{"stat": "PASS YD", "value": 224}, ...]. Whole numbers come back as
    int; anything else rounds to one decimal.
    """
    out = []
    for abbrev in STAT_ORDER:
        total, found = 0.0, False
        for sid in buckets.get(abbrev) or ():
            v = (raw_stats or {}).get(sid)
            if v in (None, "", "-"):
                continue
            found = True
            total += fnum(v)
        if found and total:
            value = int(total) if total == int(total) else round(total, 1)
            out.append({"stat": abbrev, "value": value})
    return out


def parse_rosters(payloads):
    """-> {manager_key: {'team_id', 'team_name', 'players': [...]}}

    Takes {team_id: payload} from fetch_rosters. Each payload is a single-team
    response: fantasy_content.team = [ [metadata...], {roster...} ].

    player: {name, display_position, team, slot, is_flex, points, raw_stats}
    """
    out = {}
    for team_id, payload in (payloads or {}).items():
        manager = TEAM_MAP.get(str(team_id))
        if manager is None:
            continue
        team = payload.get("fantasy_content", {}).get("team")
        if not team:
            continue

        meta = merge_meta(team[0] if isinstance(team[0], list) else team)
        roster = find_key(team[1:], "roster")
        players_container = None
        if isinstance(roster, dict):
            players_container = (roster.get("0", {}).get("players")
                                 or roster.get("players"))

        players = []
        for pw in numbered(players_container or {}):
            p = pw.get("player")
            if p is None:
                continue
            pmeta = merge_meta(p[0] if isinstance(p[0], list) else p)
            sel = merge_meta(find_key(p[1:], "selected_position") or [])
            pts = find_key(p[1:], "player_points") or {}
            raw_stats = find_key(p[1:], "player_stats")
            players.append({
                "name": clean((pmeta.get("name") or {}).get("full", "")),
                "display_position": pmeta.get("display_position", ""),
                "team": pmeta.get("editorial_team_abbr", ""),
                "slot": sel.get("position", ""),
                "is_flex": str(sel.get("is_flex", "0")) == "1",
                "points": fnum(pts.get("total")),
                # {stat_id(str): raw value(str)}, box-score line for this
                # week - same "stats;type=week" payload as points, just the
                # per-category breakdown instead of the computed total.
                "raw_stats": _parse_stat_block(raw_stats),
            })

        out[manager] = {"team_id": str(team_id),
                        "team_name": clean(meta.get("name", "")),
                        "players": players}
    return out


def parse_scoreboard(payload):
    """-> (week, status, matchups)

    matchup: {'home': (manager, score), 'away': (manager, score), 'status': str}
    status is 'pregame' | 'live' | 'final' for the week as a whole.
    """
    league = payload["fantasy_content"]["league"]
    sb = find_key(league[1:], "scoreboard") or league[1].get("scoreboard")
    week = int(fnum((sb or {}).get("week"), 0))
    matchups_container = ((sb or {}).get("0", {}).get("matchups")
                          or (sb or {}).get("matchups"))

    matchups, statuses = [], []
    for mw in numbered(matchups_container or {}):
        m = mw.get("matchup")
        if m is None:
            continue
        mm = merge_meta(m) if isinstance(m, list) else m
        statuses.append(mm.get("status", ""))

        # NOTE: teams sit one level deeper than you'd expect - mm['0']['teams'].
        teams_c = mm.get("0", {}).get("teams") or mm.get("teams") or {}
        sides = []
        for tw in numbered(teams_c):
            team = tw.get("team")
            if team is None:
                continue
            tmeta = merge_meta(team[0] if isinstance(team[0], list) else team)
            manager = TEAM_MAP.get(str(tmeta.get("team_id", "")))
            pts = find_key(team[1:], "team_points") or {}
            sides.append((manager, fnum(pts.get("total"))))

        if len(sides) == 2:
            matchups.append({"home": sides[0], "away": sides[1],
                             "status": mm.get("status", "")})

    if statuses and all(s == "postevent" for s in statuses):
        status = "final"
    elif any(s in ("midevent", "postevent") for s in statuses):
        status = "live"
    else:
        status = "pregame"
    # Yahoo calls a week "midevent" from the moment it becomes current -
    # Tuesday morning, two days before the first kickoff. Not one point on
    # the board means no game has started: call it pregame, so the
    # scoreboard doesn't pulse LIVE all of Tuesday and Wednesday.
    if status == "live" and not any(
            sc for m in matchups for _mgr, sc in (m["home"], m["away"])):
        status = "pregame"
    return week, status, matchups


def parse_projected(payload):
    """-> {manager_key: float} from team_projected_points on the scoreboard.

    Yahoo's projected total is LIVE, not frozen at kickoff: it swaps each
    starter's projection for their actual score as they play, so it converges
    on the real total and equals it once every starter is done. That makes it
    useful before kickoff (a real number instead of 0.00) and during games (a
    team on 40 with six starters left still projects near 110).

    Returns {} if the field is absent.
    """
    league = payload["fantasy_content"]["league"]
    sb = find_key(league[1:], "scoreboard") or league[1].get("scoreboard")
    container = (sb or {}).get("0", {}).get("matchups") or (sb or {}).get("matchups")

    out = {}
    for wrapper in numbered(container or {}):
        m = wrapper.get("matchup")
        mm = merge_meta(m) if isinstance(m, list) else (m or {})
        teams_c = mm.get("0", {}).get("teams") or mm.get("teams") or {}
        for tw in numbered(teams_c):
            team = tw.get("team")
            if team is None:
                continue
            tmeta = merge_meta(team[0] if isinstance(team[0], list) else team)
            manager = TEAM_MAP.get(str(tmeta.get("team_id", "")))
            if manager is None:
                continue
            # team_live_projected_points is the number Yahoo's site shows as
            # "projected final" during games - points banked so far plus a
            # projection for the starters still to play. It only appears once
            # the week is live; before kickoff only the pregame field exists,
            # and that one barely moves after games start. Live first.
            proj = None
            for field in ("team_live_projected_points", "team_projected_points"):
                found = find_key(team[1:], field)
                if isinstance(found, dict) and found.get("total") is not None:
                    proj = found
                    break
            if proj is not None:
                out[manager] = round(fnum(proj.get("total")), 2)
    return out


def live_projection_fields(payload):
    """-> set of manager keys whose projection came from Yahoo's LIVE field
    (team_live_projected_points). For everyone else parse_projected fell back to
    the pregame total, which does NOT move once games start."""
    out = set()
    league = payload["fantasy_content"]["league"]
    sb = find_key(league[1:], "scoreboard") or league[1].get("scoreboard")
    container = (sb or {}).get("0", {}).get("matchups") or (sb or {}).get("matchups")
    for wrapper in numbered(container or {}):
        m = wrapper.get("matchup")
        mm = merge_meta(m) if isinstance(m, list) else (m or {})
        teams_c = mm.get("0", {}).get("teams") or mm.get("teams") or {}
        for tw in numbered(teams_c):
            team = tw.get("team")
            if team is None:
                continue
            tmeta = merge_meta(team[0] if isinstance(team[0], list) else team)
            manager = TEAM_MAP.get(str(tmeta.get("team_id", "")))
            found = find_key(team[1:], "team_live_projected_points")
            if manager and isinstance(found, dict) and found.get("total") is not None:
                out.add(manager)
    return out


# Average points per starting slot in this league, 2020-2025 box scores
# (docs/boxscores). Used to weigh which starters are still to play: a QB left
# is worth ~2.7 kickers. Rebuild with the snippet in live_projection_weighted's
# docstring if the scoring or the lineup changes.
SLOT_WEIGHT = {"QB": 22.3, "RB": 13.8, "WR": 13.5, "W/R/T": 12.1, "TE": 9.6, "DEF": 9.0, "K": 8.3}


# ---- NFL game clock (ESPN's public scoreboard, no auth) ------------------------------
# Who is "still to play" can't come from points: on a Monday night every starter in the
# late game already has some, so counting starters on 0.00 says nobody is left and the
# site reads the live score as final (win chance 100%). The game clock is the test.
ESPN_SCOREBOARD = ("https://site.api.espn.com/apis/site/v2/sports/football/nfl/"
                   "scoreboard?seasontype=2&week=%d")
NFL_TEAMS = {
    "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN", "DET",
    "GB", "HOU", "IND", "JAX", "KC", "LAC", "LAR", "LV", "MIA", "MIN", "NE",
    "NO", "NYG", "NYJ", "PHI", "PIT", "SEA", "SF", "TB", "TEN", "WSH",
}
# Yahoo editorial_team_abbr -> ESPN (after upper-casing)
TEAM_ALIAS = {"WAS": "WSH", "JAC": "JAX", "LA": "LAR", "OAK": "LV", "SD": "LAC"}


def nfl_abbr(abbr):
    if not abbr:
        return None
    a = str(abbr).strip().upper()
    return TEAM_ALIAS.get(a, a)


def game_share_left(status):
    """ESPN competition status -> share of the game still to play (0..1)."""
    t = (status or {}).get("type") or {}
    state = t.get("state")
    if state == "pre":
        return 1.0
    if state == "post":
        return 0.0
    if state != "in":
        return None
    period = int(fnum(status.get("period"), 1)) or 1
    clock = fnum(status.get("clock"), 450.0)          # seconds left in the period
    if period > 4:                                    # overtime: about done
        return round(min(clock, 600.0) / 3600.0, 3)
    return round(max(0.0, ((4 - period) * 900.0 + min(clock, 900.0)) / 3600.0), 3)


def fetch_nfl_share_left(week, fixtures_dir=None):
    """-> {ESPN team abbr: share of its game left} for this NFL week, or None.

    A team in NFL_TEAMS with no entry is on bye (0 left). None = couldn't tell,
    which sends every player back to the zero-points rule; never an empty dict.
    """
    import urllib.request
    try:
        if fixtures_dir:
            path = Path(fixtures_dir) / "espn_scoreboard.json"
            if not path.exists():
                return None
            data = json.loads(path.read_text())
        else:
            req = urllib.request.Request(ESPN_SCOREBOARD % week,
                                         headers={"User-Agent": "pull_live/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        out = {}
        for ev in data.get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            share = game_share_left(comp.get("status") or ev.get("status"))
            if share is None:
                continue
            for c in comp.get("competitors", []):
                abbr = nfl_abbr((c.get("team") or {}).get("abbreviation"))
                if abbr:
                    out[abbr] = share
        return out or None
    except Exception as exc:                                  # network, JSON
        print("  ! NFL scoreboard unavailable (%s) - zero-point rule for all" % exc)
        return None


def starter_share_left(player, games):
    """One starter's share of his game still to play: from the NFL clock when we
    know his team's game, else the old rule (1 if he has no points yet, else 0)."""
    abbr = nfl_abbr(player.get("team"))
    if games is not None and abbr in NFL_TEAMS:
        return games.get(abbr, 0.0)                   # no game = bye
    return 1.0 if not player.get("points") else 0.0


def remaining_from_games(rosters, games):
    """-> {manager: starters whose NFL game isn't over} (live in-progress counts)."""
    return {m: sum(1 for p in t["players"]
                   if p["slot"] in STARTING_SLOTS and starter_share_left(p, games) > 0)
            for m, t in rosters.items()}


def live_projection_weighted(score, pregame, players, yahoo_left=None, is_live=False, games=None):
    """Projected final while games are on, weighing starters by position.

    points banked + pregame team projection x (weight of starters still to
    play / weight of all starters), weights from SLOT_WEIGHT.

    Who is still to play: starters on 0.00. Yahoo's team_remaining_games, when
    it is in the feed, corrects that count both ways:
      - fewer left than zeros: some zeros are finished (a real 0), so the
        zeros' weight is scaled down to Yahoo's count;
      - more left than zeros: some players with points are mid-game; each
        of those adds half an average scored starter (half their game to go).
    Yahoo's own live projection wins when it's there.

    Weights snippet: average p['pts'] by p['slot'] over docs/boxscores/*.json,
    starters only, season >= 2020.
    """
    if is_live:
        return round(max(pregame, score), 2)
    starters = [p for p in players or [] if p.get("slot") in STARTING_SLOTS]
    if not starters or not pregame:
        return round(max(pregame or 0.0, score), 2)
    w = lambda p: SLOT_WEIGHT.get(p["slot"], 12.0)
    total = sum(w(p) for p in starters)
    if games is not None:
        # the NFL clock knows who is still to play, and how much of a game in progress is left
        left_w = sum(w(p) * starter_share_left(p, games) for p in starters)
        return round(score + pregame * min(left_w, total) / total, 2)
    zero = [p for p in starters if not p.get("points")]
    done = [p for p in starters if p.get("points")]
    left_w = sum(w(p) for p in zero)
    if yahoo_left is not None:
        if yahoo_left < len(zero):
            left_w *= yahoo_left / len(zero)
        elif yahoo_left > len(zero) and done:
            extra = min(yahoo_left - len(zero), len(done))
            left_w += 0.5 * extra * sum(w(p) for p in done) / len(done)
    return round(score + pregame * min(left_w, total) / total, 2)


def live_projection(score, pregame, left, starters, is_live=False):
    """Projected final while games are on: points banked + the pregame
    projection for the share of starters still to play.

    Yahoo's live field already is that, so it is used as is when present. The
    pregame total is spread evenly over the starters (no per-player projections
    in the feed), so it is a rough split, but it moves with the game and never
    sits below what a team has already scored.
    """
    if is_live:
        return round(max(pregame, score), 2)
    if not starters or left is None:
        return round(max(pregame, score), 2)
    left = max(0, min(left, starters))
    return round(score + pregame * left / starters, 2)


def parse_standings(payload):
    """-> {manager_key: {rank, wins, losses, ties, points_for, points_against}}"""
    league = payload["fantasy_content"]["league"]
    standings = find_key(league[1:], "standings") or league[1].get("standings")
    if isinstance(standings, list):
        standings = standings[0]
    teams = (standings or {}).get("teams", {})

    out = {}
    for wrapper in numbered(teams):
        team = wrapper.get("team")
        if team is None:
            continue
        meta = merge_meta(team[0] if isinstance(team[0], list) else team)
        manager = TEAM_MAP.get(str(meta.get("team_id", "")))
        if manager is None:
            continue
        ts = find_key(team[1:], "team_standings") or {}
        totals = ts.get("outcome_totals", {}) or {}
        out[manager] = {
            "rank": int(fnum(ts.get("rank"))),
            "wins": int(fnum(totals.get("wins"))),
            "losses": int(fnum(totals.get("losses"))),
            "ties": int(fnum(totals.get("ties"))),
            "points_for": fnum(ts.get("points_for")),
            "points_against": fnum(ts.get("points_against")),
        }
    return out


# --- bonus categories --------------------------------------------------------

def load_categories(path=None):
    """Read bonus-categories.json. Single source of truth for keys and labels."""
    p = Path(path) if path else CATEGORIES_FILE
    meta = json.loads(p.read_text(encoding="utf-8"))
    meta["_by_week"] = {int(c["week"]): c for c in meta.get("categories", [])}
    return meta


# --- bank ledger -------------------------------------------------------------
# bank-ledger.json is the single source of truth for money and winners. It feeds
# the bank column in standings, the Weekly Winners cards, and the High Score
# list on the DraftKings board.
#
#   {"2026": {
#      "1": {"high":     {"manager": "GREG",  "value": "142.88"},
#            "category": {"manager": "COYNE", "value": "27.62",
#                         "detail": "Christian Watson"}},
#      "awards": [{"manager": "GREG", "label": "Playoff 1st",
#                  "short": "P1", "amount": 500}]}}
#
# Playoff payouts, the DraftKings Challenge, and the Thanksgiving DK all go in
# "awards" - never edit the HTML, or the numbers end up somewhere no script can
# see and the boards drift apart.

LEDGER_FILE = REPO / "bank-ledger.json"

# --- Dot Pot -------------------------------------------------------------
# $5 to whoever has the week's highest-scoring STARTER at QB, RB, WR, and TE.
# Settled into bank-ledger.json exactly like High Score and the weekly
# category bonus - never auto-paid off a live "final" flag from the API.
# Same reasoning as everywhere else in this file: a bonus is real money, and
# a tie is a human call, not a script's.
DOT_POSITIONS = ("QB", "RB", "WR", "TE")
DOT_VALUE = 5
DOT_POT_WEEKS = 15
DOT_POT_TOTAL = DOT_VALUE * len(DOT_POSITIONS) * DOT_POT_WEEKS  # $300


def manager_key(name):
    """Accept 'GREG', 'greg', ' Greg ' -> 'greg'. None if unrecognised."""
    slug = str(name or "").strip().lower()
    return slug if slug in DISPLAY else None


def normalize_winner(entry):
    """Accept any of three shapes and return {manager, managers, value, detail}.

        "GREG"                                          (oldest, name only)
        {"manager": "GREG", "value": "142.88"}          (single winner)
        {"managers": ["GREG","COYNE"], "value": "..."}  (tie - split)

    `managers` is ALWAYS a list, usually of one. `manager` is always the first
    of them, so every board that displays a single name keeps working untouched
    - only the money math reads `managers`. That is deliberate: ties are about
    a once-in-eight-years event, and making every consumer tie-aware to handle
    it would be a lot of new ways to break something that already works.
    """
    if not entry:
        return None

    if isinstance(entry, str):
        keys = [k for k in [manager_key(entry)] if k]
        value = detail = ""
    else:
        raw = entry.get("managers")
        if raw is None:
            raw = [entry.get("manager")]
        elif not isinstance(raw, list):
            raw = [raw]
        keys, seen = [], set()
        for name in raw:
            k = manager_key(name)
            if k and k not in seen:
                seen.add(k)
                keys.append(k)
        value = str(entry.get("value", ""))
        detail = str(entry.get("detail", ""))

    if not keys:
        return None
    return {"manager": keys[0], "managers": keys, "value": value, "detail": detail}


def split_amount(amount, winners):
    """A prize divided evenly among tied winners, rounded to the cent.

    One dot at $5 split two ways is $2.50 each. Whole dollars stay ints so the
    common case renders as "$25", not "$25.0".
    """
    n = max(1, len(winners or []))
    if n == 1:
        return amount
    share = round(float(amount) / n, 2)
    return int(share) if share == int(share) else share


def normalize_dots(entry):
    """A week's 'dots' ledger entry -> {position: normalize_winner(...) or None}."""
    entry = entry or {}
    return {pos: normalize_winner(entry.get(pos)) for pos in DOT_POSITIONS}


# --- Commissioner's Dot Pot fixes ----------------------------------------
# The commish can change a settled dot on the website (Settings > Commissioner >
# Dot Pot). Those fixes live in Supabase (dot_overrides); pull_overrides.py copies
# them into dot-overrides.json, and load_ledger() lays them over the ledger's own
# winner. The ledger itself is never rewritten, so removing a fix on the site brings
# the original winner back. Only weeks already in the ledger are touched: a fix
# can't settle a week early (settle_week.py would then skip it for good).
OVERRIDES_FILE = REPO / "dot-overrides.json"


def load_dot_overrides(path=None):
    """-> {(week, POS): winner-in-ledger-shape} for the current season."""
    p = Path(path) if path else OVERRIDES_FILE
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    out = {}
    for o in raw.get("overrides", []) or []:
        try:
            if int(o.get("season", SEASON)) != SEASON:
                continue
            week, pos = int(o["week"]), str(o["pos"]).upper()
        except (KeyError, TypeError, ValueError):
            continue
        if pos not in DOT_POSITIONS:
            continue
        pts = o.get("points")
        out[(week, pos)] = {
            "managers": [str(m).upper() for m in (o.get("managers") or [])],
            "value": "%.2f" % float(pts) if pts not in (None, "") else "",
            "detail": o.get("player") or "",
        }
    return out


def _dollars(value):
    """A ledger amount, kept to the cent. Whole dollars stay ints so they
    render as "$75"; the waiver-tax DraftKings pot can land on $62.50, which
    int() used to truncate to $62."""
    amount = round(fnum(value), 2)
    return int(amount) if amount == int(amount) else amount


def load_ledger(path=None):
    """-> (weeks, awards) for the current season.

    weeks: {week_int: {"high": {...} or None, "category": {...} or None,
                        "dots": {"QB": {...} or None, "RB": ..., ...}}}
    awards: [{manager, label, short, amount, kind?, week?, place?}, ...]
    """
    p = Path(path) if path else LEDGER_FILE
    if not p.exists():
        return {}, []
    raw = json.loads(p.read_text(encoding="utf-8"))
    season = raw.get(str(SEASON), {}) or {}

    weeks = {}
    for week_str, entry in season.items():
        if not str(week_str).isdigit() or not isinstance(entry, dict):
            continue
        weeks[int(week_str)] = {
            "high": normalize_winner(entry.get("high")),
            "category": normalize_winner(entry.get("category")),
            "dots": normalize_dots(entry.get("dots")),
        }

    # the commish's fixes from the site (see OVERRIDES_FILE), only on the
    # real ledger and only for weeks it already has
    if path is None:
        for (week, pos), entry in load_dot_overrides().items():
            if week in weeks:
                winner = normalize_winner(entry)
                if winner:
                    weeks[week]["dots"][pos] = winner

    awards = []
    for a in season.get("awards", []) or []:
        key = manager_key(a.get("manager"))
        if key:
            award = {"manager": key,
                     "label": a.get("label", "Award"),
                     "short": a.get("short", a.get("label", "")),
                     "amount": _dollars(a.get("amount"))}
            # kind files it on the standings page (playoff / squid / dk);
            # week lets a mid-season win count from that week on when the
            # page is rewound, instead of only at Final. Both optional.
            if a.get("kind"):
                award["kind"] = str(a["kind"]).strip().lower()
            if str(a.get("week", "")).strip().isdigit():
                award["week"] = int(a["week"])
            # place (1, 2, 3) picks the playoff tag: League Champion,
            # 2nd Place, 3rd Place.
            if str(a.get("place", "")).strip().isdigit():
                award["place"] = int(a["place"])
            awards.append(award)
    return weeks, awards


# --- bonus calculators -------------------------------------------------------
# Each returns [(manager_key, value, detail), ...] unsorted.

def _best_player(rosters, predicate):
    rows = []
    for manager, team in rosters.items():
        best = None
        for p in team["players"]:
            if predicate(p) and (best is None or p["points"] > best["points"]):
                best = p
        if best:
            rows.append((manager, best["points"], best["name"]))
    return rows


def _starting(p):
    return p["slot"] in STARTING_SLOTS


def team_scores_from_matchups(matchups):
    """-> {manager_key: that manager's total team score this week}."""
    out = {}
    for m in matchups:
        for side in ("home", "away"):
            mgr, score = m[side][0], m[side][1]
            out[mgr] = score
    return out


def top_scorers_by_position(rosters, positions=DOT_POSITIONS,
                            team_scores=None):
    """The starting lineup's highest scorer at each of `positions` this
    week, across every manager - the Dot Pot candidates.

    Reuses _best_player + rank_rows, the same machinery every other bonus
    category uses, so ties are handled identically: shared rank, left for
    a human to record the split rather than guessed at here.

    -> {position: [rank-1 leader dicts from rank_rows(..., limit=1)]}
       (a list, not a single dict - a tie means more than one entry)
    """
    out = {}
    for pos in positions:
        rows = _best_player(
            rosters,
            lambda p, pos=pos: _starting(p) and p["display_position"] == pos)
        leaders = rank_rows(rows, limit=1)
        out[pos] = break_tie_by_team_score(leaders, team_scores)
    return out


def break_tie_by_team_score(leaders, team_scores):
    """League rule for the Dot Pot and the weekly bonus category: a tie for
    first goes to the manager with the most fantasy points that week. If
    their team scores are identical too, they stay tied and the prize is
    split. (High Score is itself the team score, so it never uses this.)

    leaders: rank_rows output. Returns the rank-1 winners only; ones that
    won a tiebreak are marked "tiebreak": "team score".
    """
    top = [l for l in leaders if l["rank"] == 1]
    if not team_scores or len(top) < 2:
        return top
    best = max(team_scores.get(l["face"], 0) for l in top)
    kept = [l for l in top if team_scores.get(l["face"], 0) == best]
    if len(kept) < len(top):
        for l in kept:
            l["tiebreak"] = "team score"
    return kept


def rerank_after_tiebreak(leaders, winners, limit=3):
    """The leaders list as the boards show it once a tie for first is
    broken: winner(s) at rank 1, the tied managers who lost the tiebreak at
    rank 2, everyone else one rank lower, trimmed to `limit` ranks."""
    won = {id(w) for w in winners}
    lost = {id(l) for l in leaders if l["rank"] == 1 and id(l) not in won}
    if not lost:
        return leaders
    out = []
    for l in leaders:
        if id(l) in won:
            out.append(l)
        elif id(l) in lost:
            out.append(dict(l, rank=2))
        else:
            out.append(dict(l, rank=l["rank"] + 1))
    return [l for l in out if l["rank"] <= limit]


def _margins(matchups):
    """-> [(winner, loser, margin), ...], ties excluded."""
    out = []
    for m in matchups:
        (hm, hs), (am, asc) = m["home"], m["away"]
        if hs > asc:
            out.append((hm, am, round(hs - asc, 2)))
        elif asc > hs:
            out.append((am, hm, round(asc - hs, 2)))
    return out


def c_bench_warmer(r, m, s, status=None):
    return _best_player(r, lambda p: p["slot"] == BENCH_SLOT)


def c_matchup_blues(r, m, s, status=None):
    verb = "lost to" if status == "final" else "losing to"
    rows = []
    for w, l, _ in _margins(m):
        for mu in m:
            for manager, score in (mu["home"], mu["away"]):
                if manager == l:
                    rows.append((l, score, "%s %s" % (verb, DISPLAY.get(w, w))))
    return rows


def c_beast_mode(r, m, s, status=None):
    return _best_player(r, lambda p: _starting(p) and p["display_position"] == "RB")


def c_lucky_duck(r, m, s, status=None):
    verb = "beat" if status == "final" else "beating"
    rows = []
    for w, l, _ in _margins(m):
        for mu in m:
            for manager, score in (mu["home"], mu["away"]):
                if manager == w:
                    rows.append((w, score, "%s %s" % (verb, DISPLAY.get(l, l))))
    return rows


def c_the_sheriff(r, m, s, status=None):
    return _best_player(r, lambda p: _starting(p) and p["display_position"] == "QB")


def c_photo_finish(r, m, s, status=None):
    verb = "beat" if status == "final" else "beating"
    return [(w, margin, "%s %s" % (verb, DISPLAY.get(l, l))) for w, l, margin in _margins(m)]


def c_the_flex(r, m, s, status=None):
    return _best_player(r, lambda p: p["slot"] == FLEX_SLOT or p["is_flex"])


def c_nice_hands(r, m, s, status=None):
    return _best_player(r, lambda p: _starting(p) and p["display_position"] == "WR")


def c_blow_out(r, m, s, status=None):
    return c_photo_finish(r, m, s)


def c_bad_beat(r, m, s, status=None):
    verb = "lost to" if status == "final" else "losing to"
    return [(l, margin, "%s %s" % (verb, DISPLAY.get(w, w))) for w, l, margin in _margins(m)]


def c_hammer_toe(r, m, s, status=None):
    return _best_player(r, lambda p: p["slot"] == "K")


def c_one_two_punch(r, m, s, status=None):
    """The two dedicated RB slots. A flex RB has slot 'W/R/T', so it's excluded."""
    rows = []
    for manager, team in r.items():
        rbs = [p for p in team["players"] if p["slot"] == "RB"]
        if not rbs:
            continue
        total = round(sum(p["points"] for p in rbs), 2)
        detail = " + ".join(p["name"] for p in sorted(rbs, key=lambda x: -x["points"]))
        rows.append((manager, total, detail))
    return rows


def c_pick_six(r, m, s, status=None):
    return _best_player(r, lambda p: p["slot"] == "DEF")


def c_tighty_whities(r, m, s, status=None):
    return _best_player(r, lambda p: _starting(p) and p["display_position"] == "TE")


def c_points_against(r, m, s, status=None):
    return [(k, round(v["points_against"], 2), "season total")
            for k, v in (s or {}).items()]


CALCULATORS = {
    1: c_bench_warmer,   2: c_matchup_blues,  3: c_beast_mode,
    4: c_lucky_duck,     5: c_the_sheriff,    6: c_photo_finish,
    7: c_the_flex,       8: c_nice_hands,     9: c_blow_out,
    10: c_bad_beat,      11: c_hammer_toe,    12: c_one_two_punch,
    13: c_pick_six,      14: c_tighty_whities, 15: c_points_against,
}

# Weeks where the LOWEST value wins.
ASCENDING = {4, 6, 10}

# Weeks needing player-level data (one extra API call, not ten).
ROSTER_WEEKS = {1, 3, 5, 7, 8, 11, 12, 13, 14}
SCOREBOARD_WEEKS = {2, 4, 6, 9, 10}
STANDINGS_WEEKS = {15}


def remaining_starters(payload, rosters):
    """-> {manager_key: int} starters who have not played yet.

    Yahoo publishes team_remaining_games on live scoreboards but omits it
    outside game windows, so this falls back to counting starters with no
    score. The fallback slightly overstates late in a week (a genuine zero
    keeps counting) which is the safe direction: it never claims a team is
    done when it isn't.
    """
    out = {}
    if payload:
        league = payload["fantasy_content"]["league"]
        sb = find_key(league[1:], "scoreboard") or league[1].get("scoreboard")
        container = ((sb or {}).get("0", {}).get("matchups")
                     or (sb or {}).get("matchups"))
        for wrapper in numbered(container or {}):
            m = wrapper.get("matchup")
            mm = merge_meta(m) if isinstance(m, list) else (m or {})
            teams_c = mm.get("0", {}).get("teams") or mm.get("teams") or {}
            for tw in numbered(teams_c):
                team = tw.get("team")
                if team is None:
                    continue
                tmeta = merge_meta(team[0] if isinstance(team[0], list) else team)
                manager = TEAM_MAP.get(str(tmeta.get("team_id", "")))
                if manager is None:
                    continue
                rg = find_key(team[1:], "team_remaining_games")
                total = merge_meta(rg).get("total") if rg is not None else None
                if total is not None:
                    out[manager] = int(fnum(total))

    if len(out) < len(MANAGER_KEYS):
        out = {manager: sum(1 for p in team["players"]
                            if p["slot"] in STARTING_SLOTS and p["points"] == 0.0)
               for manager, team in rosters.items()}
    return out


def _left(remaining, manager, final=False):
    """How much of this team's week is still to come.

    'Final' once the week is settled, '5 to play' while starters are still
    waiting, 'All played' when everyone has a score but Yahoo has not closed
    the week out. Sentence case, to sit alongside the player names that
    occupy this same line in the other race card.

    A caveat worth knowing: Yahoo omits team_remaining_games, so the count
    comes from starters with no points yet. A player who is on the field
    right now but has not scored still counts as 'to play'. It never claims
    a team is done when it isn't, which is the safe direction.
    """
    if final:
        return "Final"
    n = (remaining or {}).get(manager)
    if n is None:
        return ""
    return "%d to play" % n if n else "All played"


def high_score_rows(rosters, matchups, standings, remaining=None, final=False):
    rows = []
    for m in matchups:
        for manager, score in (m["home"], m["away"]):
            rows.append((manager, score, _left(remaining, manager, final)))
    return rows


def rank_rows(rows, ascending=False, limit=3):
    """Rank rows into leader dicts. Ties share a rank.

    `manager` carries the UPPERCASE display name because that is what the
    bonus board renders. The lowercase key is in `face`, matching
    scoreboard.json, so avatars can be wired to it later.
    """
    rows = [r for r in rows if r[0]]
    if not rows:
        return []
    rows.sort(key=lambda r: r[1], reverse=not ascending)

    leaders, seen = [], []
    for manager, value, detail in rows:
        if not seen or value != seen[-1]:
            if len(seen) >= limit:
                break
            seen.append(value)
        leaders.append({
            "rank": len(seen),
            "manager": DISPLAY.get(manager, manager),
            "face": manager,
            "value": "%.2f" % value,
            "detail": detail,
        })
    return leaders


def write_ledger_week(week, entry, path=None):
    """Insert one settled week into bank-ledger.json. Returns a status string.

    NEVER overwrites a week that is already recorded. A rerun - a retried
    workflow, a manual run after an automatic one, a re-triggered Tuesday job -
    must not pay anyone twice, and must not quietly undo a hand correction the
    commissioner made after the fact. If you genuinely need to redo a week,
    delete that week's key from the ledger first; that is a deliberate act.

    Everything else in the file is preserved byte-for-byte in structure: the
    _comment, the awards array, and any other season.
    """
    p = Path(path) if path else LEDGER_FILE
    raw = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    season = raw.setdefault(str(SEASON), {})
    if not isinstance(season, dict):
        return "ledger's %s block is not an object - refusing to touch it" % SEASON

    if str(week) in season:
        return "week %d already in the ledger - left untouched" % week

    season[str(week)] = entry
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)
    return "week %d written to the ledger" % week


def dot_pot_summary(weeks):
    """load_ledger()'s weeks -> the Dot Pot leaderboard's data shape.

    Only weeks with a settled 'dots' entry count toward totals or the pot -
    same rule as every other dollar in this file: nothing counts until a
    human has put it in the ledger, a live 'final' flag from the API is
    never enough on its own.
    """
    totals = {k: {pos: 0 for pos in DOT_POSITIONS} for k in DISPLAY}
    history = []
    dots_awarded = 0
    for week in sorted(weeks):
        dots = weeks[week].get("dots") or {}
        if not any(dots.get(pos) for pos in DOT_POSITIONS):
            continue  # week not settled yet - not final, or not pasted in
        row = {"week": week, "positions": {}}
        for pos in DOT_POSITIONS:
            winner = dots.get(pos)
            if not winner:
                row["positions"][pos] = None
                continue
            # One dot per POSITION comes out of the pot, however many people
            # tied for it - but each tied manager is credited with the dot on
            # the leaderboard, because they did win it.
            dots_awarded += 1
            for key in winner["managers"]:
                if key in totals:
                    totals[key][pos] += 1
            row["positions"][pos] = {
                "manager": winner["manager"],
                "manager_display": DISPLAY.get(winner["manager"], winner["manager"]),
                "managers": [DISPLAY.get(k, k) for k in winner["managers"]],
                "value": winner["value"],
                "detail": winner["detail"],
            }
        history.append(row)

    paid_out = dots_awarded * DOT_VALUE
    return {
        "season": SEASON,
        "updated": now_iso(),
        "pot": {
            "total": DOT_POT_TOTAL,
            "dot_value": DOT_VALUE,
            "paid_out": paid_out,
            "remaining": DOT_POT_TOTAL - paid_out,
        },
        "totals": totals,
        "history": history,
    }


def pad_leaders(leaders, size=3):
    """Always exactly `size` rows.

    The bonus board sizes itself to its content, so a list that shrinks leaves
    white space between HTML blocks that cannot talk to each other. Real
    leaders first, placeholders to fill, hard cap at `size` - a three-way tie
    would otherwise push the list to four rows and grow the block.

    settle_week.py deliberately does NOT pad or cap: when money is being paid
    out, every tied manager must be visible.
    """
    out = list(leaders[:size])
    for i in range(len(out), size):
        out.append({
            "rank": i + 1,
            "manager": "TBD",
            "face": "",
            "value": "--",
            "detail": "",
        })
    return out


def compute_bonus(week, rosters, matchups, standings, status=None):
    """-> (rows, ascending) for the given week, or ([], False) if no bonus.

    status threads through to the four categories whose detail text names
    a winner/loser (Lucky Duck, Photo Finish, Matchup Blues, Bad Beat) so
    they can say "beating"/"losing to" while the week is still live and
    switch to "beat"/"lost to" once it's final. Every other category
    ignores it - status=None is a safe default for any caller that
    doesn't have it handy.
    """
    calc = CALCULATORS.get(week)
    if not calc:
        return [], False
    return calc(rosters, matchups, standings, status=status), week in ASCENDING
