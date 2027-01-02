# 440-data

Data + widgets for the 440 & Friends site (`mykal792/440andfriends`). Scripts write JSON in
`docs/`; the widget HTML files in `docs/*.html` are hand-edited and the site pulls them in.

## Colors and design
Follow the league design rules: `DESIGN.md` in the 440andfriends repo (full design system:
https://claude.ai/artifact/Tqj5JAYXLRVeyMMQEw3TVA). Official palette only, plus tints of the
greens and grays: charcoal #333333, white #FFFFFF, mint #8AEBC1, green #2EB57B, blue #0C9BD7,
orange #F4862C, red #ED402E, gray #BABABA, light gray #E4E4E4.
Awards: gold #F6C835, silver #E2E2E2, bronze #CD905E (places, trophies, medals).
Squid Game pink #FB287E (Squid Game only). Kicker purple #A55CEC (K position pill only). Loss red #FF697B for losing (L pills, losses, money down); red #ED402E only for QB on the Dot Pot,
position pills and errors. Win/gain = green, loss/drop = loss red.
Never white text on mint/green/orange. Artwork keeps its own colors (avatars, Squid Game art,
the DraftKings logo, NFL team colors). Switches slide, never jump. Reactions are the site's own
drawings (src/lib/updates/reactions.js there), never stock emoji.

## Dot Pot fixes (commissioner)
The commish fixes a settled dot on the site (Settings > Commissioner > Dot Pot), saved in Supabase `dot_overrides`.
`pull_overrides.py` (a step in live-update.yml + weekly-update.yml, before pull_dots) copies them into `dot-overrides.json`
with the site's public key; `yahoo_common.load_ledger()` lays them over bank-ledger.json for weeks the ledger already has
(the ledger is never rewritten; deleting a fix brings the bot's pick back). A Supabase hiccup keeps the old file.

## Settling a week
`settle_week.py --auto --apply` (in live-update.yml) writes each finished week into `bank-ledger.json` once.
Rosters are always fetched with `roster;week=N` (a plain `roster` is today's lineup: week 13 of 2026 paid
Pick Six off week-14 lineups). A tie for the bonus category or a dot goes to the higher team score that week;
only an equal team score splits the prize (High Score ties always split). Every board flips to the new week on
Tuesday at 6:30 AM Eastern (`FLIP_AT` in `pull_live.py`); until then, once Yahoo has rolled over, it keeps
showing the week that just ended as FINAL. live-update.yml has two Tuesday GitHub crons for the flip
(cron-job.org sleeps 2-9am ET). A ledger or `docs/season.json` change starts a site rebuild right away
(the site's Standings page is built from season.json, the home widget reads it live; GitHub's 30-minute
site timer skipped 9 hours once) through the `SITE_DEPLOY_TOKEN` secret (set Dec 2026: fine-grained token,
440andfriends only, Actions read/write; renew it when it expires or the site waits on its timer again).

## Past weeks (docs/weeks/)
`pull_live.py` keeps each week's snapshot in `docs/weeks/w<N>.json` (the home scoreboard's and the site's Bonus / Dot Pot
arrows read them). `backfill_week.py` (manual workflow backfill-week.yml) rebuilds a missing week from Yahoo; with
`bonus_all` ticked and a range (`1-12`) it only adds `category.all` (every team's category number) to existing weeks,
skipping any week whose #1 doesn't match the saved one. With `bench` ticked it only adds
`bench` (every bench player's points, no IR; pull_live.py saves it from Dec 2026 on; the site's match-up page works out optimal lineups from it),
skipping a week whose starters don't match. Weeks 1-12 of 2026 were filled this way.

## Touchdown Syndicate
`pull_td.py` (a step in live-update.yml) writes `docs/td/` - the week's Sunday-only player board
(nflverse), FanDuel anytime-TD odds (The Odds API, `ODDS_API_KEY` secret, throttled to ~6 pulls a
week) and live rushing + receiving TDs (Yahoo). Which games are on comes from Yahoo too (`game_states`; it has no game status, so: stats showing = on, nothing moved for 25 min and 2 h 40 past kickoff = over). No ESPN in this script: it answers 403. Picks are in Supabase (`td_picks`), not here.
The pick board ranks weeks 1-4 on last season's points + touchdowns with the current nflverse roster (`opening_board`, `td_season` in the file), then this season's.

## Weekly update (commish's inbox)
Claude writes the week's update on Tuesday morning and drops it in the site's commish inbox (440andfriends migration 066), never
straight onto the site: `update_inbox.py put|waiting|done|recent` with the env secret INBOX_BOT_KEY (the commish makes it in Settings >
Commissioner > Inbox). He edits / sends back / publishes there; after he publishes, Claude
learns from his edits and marks the draft `done`. No more Wix copies in `docs/updates/` (owner, Dec 2026); the files there stay for old links. How to write it: `.claude/skills/weekly-league-update/SKILL.md` (the scheduled
runs read this copy; keep it in step with the owner's account skill). Drafts are never committed here (public site).

## Press Room picks (commish's inbox)
On Tuesday mornings Claude suggests who's up for the week's press conference (three members, a reason and 4-5 questions each) with `press_inbox.py
waiting|check|put|add|done` (`add` = one more man for a week already in; same INBOX_BOT_KEY; 440andfriends migration 085, `press_plans`). The commish changes and sends them on the site
(/podium/?setup), one man or two in a week (`put --pair` = the first two go together, always the finalists before the championship); Claude never sends anything to a member. How to pick and write: `.claude/skills/press-questions/SKILL.md`.

## Drafts
`pull_drafts.py` (manual workflow pull-drafts.yml) writes `docs/history/drafts.json`: every pick of every
season (manager, player, position, NFL team, season points) plus each season's medalists = top scorer
at QB/RB/WR/TE over the league's fantasy weeks (1-16 through 2020, 1-17 after; never week 18), which
star the picks. Where the commish's MEDALS tab differs, `docs/history/medalists-overrides.json` wins.
Run it with "medalists" ticked to redo just the stars. The season going on keeps fresh points: `pull_drafts.py --points --every 30` (a live-update.yml step,
~8 Yahoo calls, at most every 30 min, `points_at` in the file; stops after the last fantasy week) re-pulls each pick's season points,
which the Dot Pot page's Big Dots race and the draft grades read (a finished season's draft is pulled once, so they froze before). The site's profile DRAFT drawer reads it.
The site's Draft page (/draft/) also reads it. `docs/Draft/` holds the owner's draft widgets: `<year>-first-round-picks.html`
(first-round flip cards; the site shows them on /draft/<year>/ for any year that has one) and `first-overall/<year>.svg`
(each year's 1st overall pick drawing, for the No. 1 Picks list; add next year's after the draft).
Draft Value Score (the commish's method, Best/Worst picks): "weekly" pulls each finished season's league points
by week into `docs/history/weekly/<season>.json` (Yahoo rate-limits long pulls: a second run fills the gaps), then
`draft_value.py` adds g/s/inj/ppg/vorp/exp/dvs/adj to every pick: VORP = (PPG - replacement PPG) x games
(replacement = 12th QB/TE/K/DEF, 30th RB/WR by PPG, 6+ games), floored at 0 (`FLOOR`); expected = the
average VORP of picks +/-7 overall in the other seasons; adj = VORP - expected x (S - games missed hurt) / S.
Injury = reserve/PUP/NFI or Out/Doubtful (nflverse rosters + injury reports); suspensions never.
`pull_no1_stats.py` (stand-alone, run by hand) writes `docs/history/no1-stats.json`: each year's No. 1 pick's season stats
(nflverse weekly, summed over the fantasy weeks only, never week 18), his league points over those weeks (from `weekly/`)
and where that finished at his position. The site's No. 1 Picks cards show it on their backs. Re-run after the weekly pull.
Each new season: run the workflow with "weekly" ticked after the season ends. Full write-up + yearly steps:
`docs/history/DRAFT-VALUE.md` (keep it current when a setting changes).

## Shelf kit (docs/shelf-kit/)
The trophy shelf builder's parts (README there): `kit.json` (case box + inside, shelf types with shelf/shadow/light-on/light-off
pieces, every item with kind shelf/wall/hang, base, foot, tuck; the starting layout; rules step/minGap/overlap) and the SVGs,
cut from the owner's master Illustrator file. The site's /shelf-lab/ reads it. New item = its SVG in items/ + a line in kit.json.
Every new piece also shows up in the kids' Playroom shelf on the site: if it isn't for kids, add it to `PLAYROOM.shelf.hide` in 440andfriends `src/data/league.js`.
Blank trophies/medals carry `label` (where the typed year goes) + `many`; the side lights are `case.lightIds.on`.
`rules.seat` = how high things stand on a shelf; Stuff items have `sub` (categories in `subs`, missing = random).
Items with `screen` (the TVs, the monitor, the frames) take a member's photo / GIF behind the glass (path `d` or box in the file's units).
v5 (Dec 2026): pieces from the owner's Shelf items / Wall Items / Schilling Shelf files, each once; trophies + medals are blanks only.
The Plate = `plate-<year>` (last place that regular season, only his); the Cyber Trophy = `rival-redhair` (wall). `built/<key>.json` = that member's shelf as the owner drew it (schilling, gangus, graham, greg, scarpitti, scotty, coyne, garrett, hayden, anthony; items with `of` + `scale` = a smaller copy of a kit piece) (the site opens it built); `case.bg` = side shelves, cabinets (behind `case/glass.svg`) and lower cabinet tops, each with a `shade` over its pieces (`lift` = brighten that spot's pieces, side shelves 1.15, counters 1.32). A shelf piece with `lean` (the foam finger) rests on the wall: drawn under the shelf shadows like wall pieces. `items/lava-lamp.svg` holds its moving lava (animated WebP clipped to the glass) so lamp + lava are one piece.

## Ryder Cup (docs/ryder-cup/)
The scorecards live in Supabase (the site's migration 070), not here. `guests/<key>.svg` = faces for fill-ins who aren't
members (Jeremy, 2026), named in the site's src/data/ryder.js `guests`.

## Illustrations (docs/illustrations/)
Every drawing of every member for the site's Illustrations page (download one for a profile picture anywhere), moved from the
Wix gallery (Dec 2026): `<style>/<key>.jpg` (1800px, what downloads), `thumbs/<style>/<key>.jpg` (420px), `illustrations.json`
(styles in page order + who has one). Cam + Chipper's 2024 pictures were rendered from their avatars-profile / avatars-head SVGs.
README there has the steps to add one.

## Super Dots / Big Dots
`pull_medal_stats.py` (by hand once a season ends, after the weekly pull) writes `docs/history/medals.json` and `medal-games.json` (each Big Dot winner's season week by week, the site's Game by game list; `--games` redoes only that one; it prints a "check" line if the weeks don't add up to his season points).
`animate_super_dots.cjs` (node) turns the owner's flat dot drawings in `docs/super-dots/drawings/<name>.svg` into animated SVGs
`docs/super-dots/<name>.svg` + `dots.json`. ONE dot per position (owner, Dec 2026): qb (red), rb (blue), wr (green), te (orange);
dots.json gives each its `pos` and the site uses only that one. The old 12 characters sit in `docs/super-dots/retired-drawings/`, not built.
Each drawing's parts are named in DOTS (in drawing order). Motion: hops with lagging hair, drift, blink, plus one mood timeline of faces
(cocked brow look, surprised double take, mirrored look with an eyebrow wiggle, a laugh where the mouth opens and closes, a look up).
Mouths now change size (owner, Dec 2026: the big smile grows and shrinks as he laughs). The body color is `var(--dc)`. Re-run after
adding or changing a drawing.
`pull_race_stats.py` (a live-update.yml step, `--every 60`; no Yahoo calls; games stop at the last fantasy week like the points) writes `docs/history/race.json`: the season going on's top 8 drafted players per
position with nflverse season stats + their NFL player library drawing (the Dot Pot page's Big Dots race cards + race list).

## Future: a multi-league platform (owner's goal)
The owner plans to turn this into ONE hosted platform any Yahoo league can join: connect their
league, import its history, and switch features on or off. Updates ship once, to everyone (not a
copy of the site per league). Building out 440 & Friends comes first; nothing is built for the
platform yet. But write new work so it can move over later without a rewrite:
- League facts (team count, fantasy weeks, scoring, payouts, bonus categories, draft type) belong
  in one settings place, not scattered through the code. When you touch something that hardcodes
  one, move it there as part of that work.
- Every league feature (Dot Pot, Squid Game, Touchdown Syndicate, weekly bonuses, Ryder Cup, ...)
  can be switched off cleanly.
- This league's art and history (avatars, songs, champion art, shelves, Wix archive, medalist
  overrides) are content shown by the code, never baked into it; every spot has a plain default
  when the content is missing.
- Data pulls work from a Yahoo league key and don't assume 10 teams, these weeks, this scoring,
  snake drafts or this league's managers.
- Supabase data (posts, polls, chat, notifications, settings) should be easy to keep walled off
  per league later.
