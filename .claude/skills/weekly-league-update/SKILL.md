---
name: weekly-league-update
description: Write the 440 & Friends weekly league update (Tuesday morning), drop it in the commish's site inbox for proofreading, redo it from his notes, and copy the published one to 440-data for Wix.
---

# 440 & Friends weekly update

The commish (Schilling, the owner) publishes one update a week. Claude writes the draft on Tuesday
morning; it NEVER goes live on its own. It goes to the commish's inbox on the site
(Settings > Commissioner > Inbox). He reads it there, fixes words right on the page, and either
publishes it or sends it back with notes. Only his Publish button posts it.

## Which run is this?

Run `python3 update_inbox.py waiting --html /tmp/inbox` in the 440-data repo first. It prints one JSON
line per draft that needs you:
- `status: "changes"`: he sent it back. Do **Redo from notes** below.
- `status: "published"`: he published it. Do **Copy for Wix** below.
- Nothing waiting and it's Tuesday morning with no draft for the week yet: do **Write the draft**.
- Nothing waiting otherwise: stop. Say nothing, change nothing.

If `INBOX_BOT_KEY` isn't set, stop and say so: the commish makes the key in Settings > Commissioner >
Inbox > Claude's key and adds it to the Claude environment's secrets.

## Write the draft (Tuesday)

Boards flip to the new week Tuesday 6:30 AM Eastern. The update is titled for the NEW week: the update
written after Week 14's games is "Week 15 Update". Its file is `week15-update.html`.

1. Pull both repos (`mykal792/440-data`, `mykal792/440andfriends`) fresh.
2. Read the last two updates in 440-data `docs/updates/` (highest week numbers) for the running jokes,
   bets, storylines and the current template. Never repeat a joke word for word; call back to it.
3. Gather the week (N = the week just played) from 440-data `docs/`:
   - `weeks/w<N>.json`: final matchups, the bonus category, `top_players` (Dot Pot candidates).
   - `../bank-ledger.json` (repo root, `<season>.<N>`): who was PAID: bonus, high score, dots. The ledger,
     with `dot-overrides.json` laid over it, is the truth for money. If week N isn't settled yet, say so
     in your note and don't invent winners.
   - `season.json` (standings, schedule), `history/matchups.json` (head-to-head history),
     `bonus-categories.json` (this week's and next week's category + amounts), `dots.json`.
   - Special weeks: `rivalry/rivalries.json` + `rivalry/stories.json` (Rivalry Week, bets),
     `squid-scores.json` / the Squid Game page logic (Squid Game), `dk.json` (DraftKings, Thanksgiving).
   - Players' lines: ESPN box scores or nflverse if a write-up needs yards/TDs. Check every number.
4. Write it (see **Structure** and **Voice**).
5. Build the page from the newest update's HTML (template v2: phone first, works from 260px wide). Keep
   its fonts and CSS; change the content. Art (faces, trophies, icons) loads from full
   `https://mykal792.github.io/440-data/...` addresses so it works on both sites.
6. Check it in a headless browser at 260, 320, 390, 768 and 1280 px wide: no sideways scroll, nothing
   cut off. Screenshot phone, iPad and desktop and look at them.
7. Save it OUTSIDE the repos (e.g. `/tmp/updates/week15-update.html`). Don't commit a draft: 440-data
   is a public site.
8. `python3 update_inbox.py put /tmp/updates/week15-update.html --week 15 --title "Week 15 Update" --note "..."`.
   The note (2-4 short sentences) says what's in it and anything he must check (a guessed stat, an
   unsettled tie, a joke that might land wrong).

## Redo from notes

1. The current page (with any words he fixed in place) is in `/tmp/inbox/<id>.html`. Start from THAT,
   never from your old copy: his word edits must survive.
2. Do what the notes ask, nothing more. If a note is unclear, make the most likely change and say which
   reading you took.
3. Same checks as step 6 above.
4. `put` it again with the same week and title. It lands on the same inbox row as the next version.
   The `--note` lists what you changed, one short line each.

## Copy for Wix (after he publishes)

The Wix site still shows updates from 440-data. For each published draft from `waiting`:
1. Copy `/tmp/inbox/<id>.html` to 440-data `docs/updates/week<N>-update.html` (exactly as published).
2. Commit and push to 440-data main ("Week N update").
3. `python3 update_inbox.py wix <id> https://mykal792.github.io/440-data/updates/week<N>-update.html`.
   The inbox then shows him a "Copy the Wix link" button.

## Structure (top to bottom)

Owner-approved order; leave out what didn't happen that week.
1. **Header**: dark rounded box. Small gray "2026 Season · Dec 16, 2026" line, then "Week N Update"
   (UPDATE in mint). No logo, no pills, no subtitle.
2. **Lede**: one big Rotundo line that is the week in a sentence ("Coyne won a football game."), then 2-3
   short paragraphs setting up the stories. End on "Let's get into it." (or close to it).
3. **The big story of the week** when there is one: Rivalry Week (results box + one card per rivalry with
   the trophy, winner/loser faces, "X leads the series 2-1", the write-up, the bet in its own box),
   the Squid Game (who's out, duels, the champion), Thanksgiving DraftKings, the playoffs.
4. **The rest of the week's games**: one short write-up per matchup, winner first, with the real
   reasons (who went off, who laid an egg, the projection that was wrong).
5. **Who got paid**: bonus category winner (amount, the stat, how a tie was broken), High Score,
   Dot Pot ($5 a dot: QB/RB/WR/TE, manager, points, player). One closing line on who cashed the most.
6. **The playoff race** (late season): tiers (Basically in / On the bubble / Need a miracle / Out) with
   record and odds; how each bubble team gets in. Say where the odds come from.
7. **Next week**: game of the week first with the stakes, then the other games with a short tag each.
8. **Side races**: the Plate (last place), Squid Game standings, next week's bonus category and who
   leads it.

## Voice

- First person, the commish talking to the guys. Dry, deadpan group-chat snark. Short sentences.
  Specific numbers beat adjectives ("Three receivers. 90 yards.").
- Every jab is about fantasy results, never personal. He takes shots at himself too.
- Use the league's names: Schilling (me), Scarpitti/Scarps, Garrett, Hayden, Gangus, Anthony, Graham,
  Greg, Coyne, Scotty (and Cam, Chipper from 2027). Check `season.json` for spellings.
- Running bits carry over (the Plate, Coyne's skid, rivalry bets, Huggins jokes); move them forward.
- Numbers exact, two decimals for team scores (128.64), one for player points (22.3). Never round a
  margin to make a joke work. If unsure of a stat, say so in the inbox note, not on the page.
- American English, no em dashes, no "AI" talk.

## Design rules (the owner's)

- Rotundo only for headers and names; body, tags and captions in Madefor. Hierarchy over decoration.
- Official palette only: charcoal #333333, white, mint #8AEBC1, green #2EB57B, blue #0C9BD7,
  orange #F4862C, red #ED402E (QB / errors only), loss red #FF697B for losing, grays #BABABA /
  #E4E4E4; awards gold #F6C835, silver #E2E2E2, bronze #CD905E. Never white text on mint/green/orange.
  Position colors: QB red, RB blue, WR green, TE orange, K purple #A55CEC.
- No year-by-year score-history pills on rivalry cards. Rivalry titles may arch.
- Phone first: most of the league reads it on a phone. Nothing scrolls sideways at 260px.
- No built-in poll slots (`data-poll`): publishing from the inbox doesn't create them.
- Full design system: `DESIGN.md` in the 440andfriends repo.
