# Medals art

The owner's Medals page art (from the Wix Medal Tracker, Dec 2026).

- `rows/<year>.svg` - one season's panel: the year ribbon and the four medal cards (QB, RB, WR, TE), each
  with the player drawing, name and manager. Add next season's panel here after the season ends.
- `rows/cards.json` - where each card sits in its panel (x, y, w, h in the SVG's units). The site crops the
  cards and the ribbon out of the panel, so a new panel needs its line here (same layout = copy last year's).

A season with no panel shows a plain card drawn from the data instead. Who got each medal and the season
stats come from `history/medals.json` (`pull_medal_stats.py`).

## Medal Tracker art (owner's Wix art)
- `tracker-title.svg`: the MEDAL TRACKER banner (the Medals page title).
- `medal-QB|RB|WR|TE.svg`: the ribboned medal alone, cut from his medal squares.
- `tiles/<year>-<POS>.svg`: his medal squares (name arched over the medal, laurel, year), one per medal, cut
  from his Wix pop-ups. The profile's MEDALS drawer and the Medals page show them; a medal with no square yet
  gets a drawn one in the same look. Add next season's squares here, then `python3 pull_medal_stats.py --art`
  (links each medal to its square and to the player's drawing in docs/nfl-players/).
