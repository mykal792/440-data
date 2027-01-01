# Avatar library

Every manager's artwork lives here, one folder per style, one file per person.
The file name is the manager's key in lowercase: `anthony.svg`, `cam.svg`,
`chipper.svg`, `coyne.svg`, `gangus.svg`, `garrett.svg`, `graham.svg`,
`greg.svg`, `hayden.svg`, `scarpitti.svg`, `schilling.svg`, `scotty.svg`.

| Folder | Style | Used for |
|---|---|---|
| `avatars/` | head on a gray circle | scoreboard, standings, small faces |
| `avatars-head/` | head only, no circle | Weekly Winners flip cards |
| `avatars-profile/` | animated, profile portrait | profile pages |
| `avatars-box/` | head + jersey in a light gray box (no Cam, Chipper yet) | box scores |
| `avatars-dance/` | animated, sunglasses (Gangus: his Blippi outfit) | champion + celebration spots |
| `avatars-motion/` | animated, with jersey | Player Profiles on the home page |
| `avatars-won/` | animated, happy (no Cam, Chipper yet) | Rivalry drawer: the trophy holder |
| `avatars-lost/` | animated, sad (no Cam, Chipper yet) | Rivalry drawer: the other guy |

To add or update someone: export the SVG from Illustrator, name it with their
key, and upload it into the right folder (GitHub: open the folder,
Add file -> Upload files). The website picks it up on its next build
(within about 30 minutes).

Keep every file in a folder drawn at the same scale (same artboard setup), so
heads come out the same size wherever they're shown.

Before uploading, zoom in on the hair and the head outline: a stroke whose ends
meet can show a spike, a flat end or a notch there. Fix = `stroke-linejoin:round`
on that one path (all of them were checked Jan 2027).

After changing a drawing, redraw the pictures made from it, in the 440andfriends
repo: `scripts/share-cards.cjs` (link previews) and `scripts/email-pngs.cjs`.
