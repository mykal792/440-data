# Rivalry Week

`rivalries.json` lists each rivalry: its two members, its name and its trophy's name.
`trophies/<key>.svg` is the trophy art with its script name (cut from the owner's rivalry boards);
`<key>-cup.svg` and `<key>-name.svg` are the same art split in two (the drawer shows the name above the cup).

Rivalry Week is week `week` of every season from `start` on. Everything else (who holds the
trophy, wins, average and high scores, the all-time head-to-head since 2013, the live score
during Rivalry Week) is worked out by the site from `history/matchups.json` and `scoreboard.json`.

New rivalry (e.g. Cam and Chipper in 2027): add a line to `rivalries.json` and drop its
trophy art in `trophies/` (no art = a plain cup is drawn instead).

`stories.json` holds the Rivalry page words from the old Wix site: the intro, and for each rivalry its history, trophy and bet.
