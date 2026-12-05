# 440-data

Data + widgets for the 440 & Friends site (`mykal792/440andfriends`). Scripts write JSON in
`docs/`; the widget HTML files in `docs/*.html` are hand-edited and the site pulls them in.

## Colors and design
Follow the league design rules: `DESIGN.md` in the 440andfriends repo (full design system:
https://claude.ai/artifact/Tqj5JAYXLRVeyMMQEw3TVA). Official palette only, plus tints of the
greens and grays: charcoal #333333, white #FFFFFF, mint #8AEBC1, green #2EB57B, blue #0C9BD7,
orange #F4862C, red #ED402E, gray #BABABA, light gray #E4E4E4.
Awards: gold #F6C835, silver #E2E2E2, bronze #CD905E (places, trophies, medals).
Squid Game pink #FB287E (Squid Game only). Loss red #FF697B for losing (L pills, losses, money down); red #ED402E only for QB on the Dot Pot,
position pills and errors. Win/gain = green, loss/drop = loss red.
Never white text on mint/green/orange. Artwork keeps its own colors (avatars, Squid Game art,
the DraftKings logo, NFL team colors). Switches slide, never jump. Reactions are the site's own
drawings (src/lib/updates/reactions.js there), never stock emoji.

## Touchdown Syndicate
`pull_td.py` (a step in live-update.yml) writes `docs/td/` - the week's Sunday-only player board
(nflverse), FanDuel anytime-TD odds (The Odds API, `ODDS_API_KEY` secret, throttled to ~6 pulls a
week) and live rushing + receiving TDs (ESPN box scores). Picks are in Supabase (`td_picks`), not here.
