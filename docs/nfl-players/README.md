# NFL player library

The owner's NFL player drawings, all in one place, ready to use anywhere on the site.

Every NFL player drawing from the owner's art, ONE per player per uniform (NFL team):
`<player>.svg` is his newest look; a player drawn in an older uniform also has `<player>-<team>.svg`
(e.g. `christian-mccaffrey.svg` = 49ers, `christian-mccaffrey-car.svg` = Panthers).
Where he was drawn more than once in the same uniform, the newest drawing is kept, unless he got a new look
(hair): those are listed in `looks.json` and the older look stays too, as `<player>-<team>-<year>.svg`
(e.g. `bijan-robinson-atl-2025.svg`).

`players.json`: `players.<slug>` = `{name, pos, file (newest look), uniforms: [{team, file, seen: [{year, from}]}]}`,
`from` = medal (Medal Tracker card), no1 (No. 1 pick drawing), first-round (first-round flip card) or drawing
(a new drawing in `drawings/`).

## Sizing: always by the gray box
Every file has the same frame, `viewBox="-15 -60 130 156"`, and the gray box behind the player is always
**x 0-100, y 0 to about 94** (scaled so the box is 100 units wide). The hair or helmet rises above y 0 as far as
it goes, so a player with tall hair is not shrunk. To show players at one size, size the gray box, never the
whole drawing: at width W px for the box, the file is drawn W x 1.3 wide and the box starts 15/130 in from the left
and 60/156 down from the top.

Ids inside each file carry a unique prefix (`p-<file>-...`), so any number of them can be inlined on one page.

## Adding a new drawing
Save it (the player on his gray box, any size) in `docs/nfl-players/drawings/` named `<player>_<TEAM>_<year>.svg`,
e.g. `josh-allen_BUF_2026.svg`, and run `python3 make_player_library.py`. Same player + same team = it replaces his
older drawing in that uniform (add the year to `looks.json` to keep both); a new team = a new uniform, kept as well.

## Adding art from the other pages
Drop a new season panel in `docs/medals/rows/<year>.svg`, a No. 1 drawing in `docs/Draft/first-overall/<year>.svg`
or a new `docs/Draft/<year>-first-round-picks.html`, then run `python3 make_player_library.py` (needs node +
playwright; `cut_players.cjs` does the cutting). Names come from `history/medals.json` (QB, RB, WR, TE, left to
right), `history/drafts.json` (pick 1) and the flip cards' own PLAYERS list.
