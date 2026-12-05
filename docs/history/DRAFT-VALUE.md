# 440 & Friends Draft Value Score

How the profiles' **Best Draft Picks** and **Worst Draft Picks** are chosen. This is the
commish's method ("440 and Friends Draft Value Score", Dec 2026), with the settings the league
landed on. Re-run it every year; every season is scored again each time, so the lists stay
current as new seasons come in.

## The formula

For every pick of every finished season:

1. **Replacement level (R)**, per position, per season. Rank every player who played at least
   **6 games** by fantasy points per game (this league's scoring). R is the points per game of:
   - the **12th** QB, TE, K and DST
   - the **30th** RB and WR
2. **Value over replacement (VORP)** = (P − R) × G
   - P = his points per game, G = games played, both over the league's fantasy weeks only
     (weeks 1–16 through 2020, 1–17 from 2021; never week 18)
   - G = 0 → 0
   - **Floored at 0.** A player below replacement is worth what a waiver pickup is worth, not
     less. (The original method allowed negative VORP; then the worst list filled up with
     late-round backup QBs who were "below replacement" every week on a bench. With the floor
     it's the early-round flops. Switch: `FLOOR` in `draft_value.py`.)
3. **Expected value (E)** for an overall pick = the average VORP of the picks within
   **±7 overall picks** in all the **other** finished seasons (smoothed; a season never sets
   its own bar).
4. **Draft Value Score (DVS)** = VORP − E. Positive = beat what that pick usually brings.
5. **Injury-adjusted DVS** = VORP − E × (S − I) / S
   - S = games his team played in the fantasy weeks (byes out)
   - I = games he missed **hurt**: injured reserve, PUP, non-football injury, or listed
     Out / Doubtful on the injury report. Suspensions, benchings and being cut get no relief.

**On the profile:**
- **Best Draft Picks** = the manager's 5 highest DVS.
- **Worst Draft Picks** = the manager's 5 lowest injury-adjusted DVS, 4+ games played.
- The pill is the score as a 0-100 grade (Dec 2026): 50 = exactly what that slot usually brings
  (DVS 0), 100 = the best DVS in league history, 0 = the worst injury-adjusted DVS (4+ games); linear
  on each side of 50. Best picks are graded on DVS, worst on adjusted DVS. The lists are still ranked
  on the raw scores. Code: `grade()` in the site's `src/lib/draft-profile.ts`.
- The caption under the pill is where he was drafted at his position and where
  he finished (WR17 → WR1).

The league-wide versions (from the original method) can be read off the same numbers:
greatest pick / worst outcome = highest / lowest DVS; biggest bust = lowest adjusted DVS (4+
games); biggest steal = highest DVS, round 10 or later; unluckiest pick = biggest injury relief
(adjusted − DVS); best first-round pick = highest DVS in round 1; best drafter = highest total
or average DVS.

## Every year (after the season ends)

1. GitHub → 440-data → Actions → **Pull drafts** → Run workflow, with **dry run off** and
   **weekly** ticked. It pulls the new season's weekly league points from Yahoo
   (`docs/history/weekly/<season>.json`), then runs `draft_value.py`, which re-scores every
   pick of every season and writes `docs/history/drafts.json`.
2. If the log says some weeks have "a gap" (Yahoo slows long pulls down), run it once more:
   the second run only fills the gaps.
3. The site picks it up on its next build (every 30 minutes).

Locally: `python3 draft_value.py --dry-run` prints the league's best, worst and biggest busts
without writing anything.

## Where things live

- `pull_drafts.py --weekly`: weekly league points per player (every drafted player plus the top
  30 QB / 60 RB / 60 WR / 30 TE / 20 K / 20 DEF, enough to find replacement level).
- `draft_value.py`: the formula above. Settings at the top: `REPL_RANK`, `MIN_G`, `WINDOW`,
  `FLOOR`, and what counts as hurt.
- nflverse (games played, byes, injured reserve, injury reports), linked to Yahoo by the
  `yahoo_id` in nflverse's weekly rosters.
- Each pick in `drafts.json` keeps `g` (games), `s` (team games), `inj` (missed hurt), `ppg`,
  `vorp`, `vraw` (before the floor), `exp`, `dvs`, `adj`; each season keeps `repl` (replacement
  points per game by position).
- The site: 440andfriends `src/lib/draft-profile.ts`.

If a setting changes (benchmarks, the floor, the window), every season is re-scored the same
way, so the lists stay comparable across years. Note the change here with the date.
