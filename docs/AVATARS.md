# Avatar library

Every manager's artwork lives here, one folder per style, one file per person.
The file name is the manager's key in lowercase: `anthony.svg`, `cam.svg`,
`chipper.svg`, `coyne.svg`, `gangus.svg`, `garrett.svg`, `graham.svg`,
`greg.svg`, `hayden.svg`, `scarpitti.svg`, `schilling.svg`, `scotty.svg`.

| Folder | Style | Used for |
|---|---|---|
| `avatars/` | head on a gray circle | scoreboard, standings, small faces |
| `avatars-head/` | head only, no circle | Weekly Winners flip cards |
| `avatars-profile/` | profile portrait | profile pages |
| `avatars-box/` | head in a rounded box | |
| `avatars-dance/` | dancing | |
| `avatars-motion/` | animated, with jersey | Player Profiles on the home page |
| `avatars-won/` | reaction: happy (won) | Rivalry drawer: the trophy holder |
| `avatars-lost/` | reaction: sad (lost) | Rivalry drawer: the other guy |

To add or update someone: export the SVG from Illustrator, name it with their
key, and upload it into the right folder (GitHub: open the folder,
Add file -> Upload files). The website picks it up on its next build
(within about 30 minutes).

Keep every file in a folder drawn at the same scale (same artboard setup), so
heads come out the same size wherever they're shown.
