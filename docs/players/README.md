# Player library

Every NFL player drawing from the owner's art, one file per player per year:
`<player>-<year>.svg` (medal card) and `<player>-<year>-no1.svg` (No. 1 pick drawing).
`players.json` lists them: `players.<slug>` = `{name, file (newest drawing), drawings: [{year, file, pos, team, source}]}`.

## Sizing: always by the gray box
Every file has the same frame, `viewBox="-15 -60 130 156"`, and the gray box behind the player is always
**x 0-100, y 0 to about 94** (scaled so the box is 100 units wide). The hair or helmet rises above y 0 as far as
it goes, so a player with tall hair is not shrunk. To show players at one size, size the gray box, never the
whole drawing: at width W px for the box, the file is drawn W x 1.3 wide and the box starts 15/130 in from the left
and 60/156 down from the top.

Ids inside each file carry a unique prefix (`p-<player>-<year>-...`), so any number of them can be inlined on one page.

## Adding art
Drop a new season panel in `docs/medals/rows/<year>.svg` or a No. 1 drawing in `docs/Draft/first-overall/<year>.svg`,
then run `python3 make_player_library.py` (needs node + playwright; `cut_players.cjs` does the cutting). Names come
from `history/medals.json` (QB, RB, WR, TE, left to right) and `history/drafts.json` (pick 1).
