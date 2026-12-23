# Trophy shelf kit

Pieces for the trophy shelf builder (the site's /shelf-lab/ test page). `kit.json` lists them all.
Every piece is its own SVG, cut from the owner's master file at the same coordinates, so
`x / y / w / h` in kit.json are where it sits on the case artboard (`case.box`).

- `case/back.svg` - the room, cabinets, decorative side shelves (not editable) and the tower's wood back.
  The side shelves' lights are the groups listed in `case.lightIds.on` (hidden when lights are off; the gray strips under
  them show). `case.sideStrips` = where those lights sit (tap areas). `case.sideLines` = the id of the frame's two side
  lines in front.svg (drawn under the shelves).
- `case/front.svg` - the tower frame (crown, sides, base); drawn over everything.
- `case.inside` - the editable area: the tower's inside (x0..x1, crown bottom `top`, base top `bottom`).
- `shelves/<type>*.svg` - a movable shelf type: the shelf, its shadow, its light on and off.
  `top` = the shelf's top edge in the master file; every part moves with it. The short shelf
  slides sideways too (`x0`).
- `items/<id>.svg` - one item each. `kind`: `shelf` (sits on a shelf: its bottom minus `base` lands on
  the shelf top; `foot` = the solid part left..right, so trophy shadows may overlap a neighbour),
  `wall` (hangs on the wood back, behind shelf shadows and lights), `hang` (medals: drape over a
  shelf's front, in front of it and the shelf items; the ribbon starts `tuck` units above the shelf top, under its top stroke). `top` = [x0, x1, y] in the item's own box: a flat top other items can stand on (board games, TV, tape
  rack); they ride along with it. `cat` = the tray tab.

Draw order, back to front: back, wall items, shelf shadows, shelf lights, hanging medals, shelves,
shelf items, front.

Adding an item: export it as its own SVG (or add it to the master file), drop it in `items/`,
add a line to `kit.json` (`id, name, kind, cat, file, x, y, w, h`, plus `base` for shelf items).

## Blank trophies / medals (years)
An item with `label` gets the year the member types: `{x, y, size, fill, max, italic}` in the item's own box
(x = centre, y = baseline, max = widest the text may run before it is squeezed). `many: true` = can be placed more than once.
Current kit (v5, Dec 2026): Shelf items.svg + Wall Items.svg + Schilling Shelf.svg, each piece once (73 items). Trophies and
medals are blanks only (gold / silver / bronze / DK / big Champion trophy, QB / RB / WR / TE medals): the site prints the year.
The back (room, side shelves, cabinets, light switch `case.switch`) and `case/glass.svg` (cabinet glass + doors, the shading beside
the tower, the tower's wood back; drawn over background pieces, in the file's own order) come from Schilling Shelf.svg. Shelf types: full, short, mid (medium), small (its lights are the short shelf's, squeezed).

## Seat + Stuff categories
`rules.seat` = where things stand on a shelf, in units from the shelf's `top` (0, owner Dec 2026: pieces stand a hair INTO the shelf and the site draws
the shelf in front of them, so nothing floats). `rules.bgSeat` = the same for background spots (-1.5). Each item's `base` = how far its
resting line sits above the file's bottom (per column the lowest dark pixel; columns within 6 units of the lowest; the 40th percentile),
so a cup stands on its base, not its rim, and tipped books rest on their low corner.
`subs` = the Stuff tab's small categories ([key, name], in order); each Stuff item has `sub` (missing = random).
`screen` (TVs, frames) = the see-through glass a member's photo / GIF shows behind, in the item file's own units: a path `d`
(retro TV) or a box `x`/`y`/`w`/`h` (widescreen TV, wall TV, the computer monitor). A new frame = its SVG with the glass left see-through + a `screen` line.
Blank trophies / medals (`label`) are templates (trophies: `box` = the black plate the year is centered on): the site prints the year of what that member won; nobody types one.

`mouth` [x0, x1, y] on a cup = where a piece with `dip` (the flag) goes in, `dip` units below the rim, drawn IN FRONT of the cup (owner: flags layer on the outside).
`drape` on a hang piece (Terrible Towel) = it may run down over the shelf and pieces below.

## Built shelves (built/<key>.json)
Each member's shelf opens the way the owner drew it. One file per member: `shelves` ({type, top, x, noLight?, dark?}) and
`items`, each at its spot on the case artboard: `x` = left edge, `b` = bottom (shelf pieces), `t` = top (hanging pieces),
`y` = top (wall pieces), with ids like `trophy-gold-2016` / `medal-qb-2021` for won pieces. The site works out which shelf or
piece each one stands on. "Back to the original" on the site goes back to this file. No file = an empty case.
Files: schilling (Schilling Shelf.svg), gangus (Gangus Shelf.svg), graham (Graham Shelf.svg; same + 58.0, 108.37). A member file may be cropped differently: line it up on the
case (Gangus's is the artboard + 58.0, 108.37, matched on the light switch and the tower's sides), never on a shelf.
Wall pieces drawn on top in a file still go behind the shadows on the site (kind 'wall' is a layer under them).

## Size variants
Owner (Dec 2026): one size per piece, no large duplicates. A piece is drawn at its kit w/h whatever its file's size, so a smaller
version = smaller w/h/base/foot/top in kit.json (plant, cans-lite, helmet-bears, xbox, nerds were scaled that way). Retired ids go in
`alias` (old id -> kit id) so saved shelves keep them. The site still reads `of` + `scale` items if one is ever needed again.

## Shelves
The tray offers only `trayShelves` (Large = full, Small). Every shelf but full stretches: the site stores its width and draws the
shelf art nearest that width stretched sideways (all the shelf drawings are the same plank). short / mid stay for built files.

## Background spots (case.bg)
The side shelves, the upper cabinets (behind the glass) and the lower cabinet tops: {id, y, x0, x1, ceil, clip?, shade?}. Shown on
iPad/desktop only (the room view); pieces there are drawn darker, and `shade` = [dark x, light x, dark alpha, light alpha] lays a
shadow over the pieces only, darkest by the tower, so they sit back in the room.
`hang: true` (side shelves, lower cabinet tops) = medals, flags and towels can hang over that edge, drawn in front of what
stands there. Pieces in a cabinet's bottom compartment may rise past the divider (`ceil` 274 = the cabinet's top); pieces overlap there too.
`case.sideShelves` = the two floating side shelves, movable up and down in Edit: their bg spot, the back.svg part ids drawn with
them (shadow, light off, light on, shelf), the y range their top may take, and `cabBottom` (nothing on them may rise past the cabinets).
`case.switch.part` = the switch's id in back.svg; `walls` = the boxes it may be dragged around in (one per wall). Saved as layout `room`.

## Animated pieces
A piece may move on its own with SMIL inside its SVG (it plays through the site's <use>): `bobblehead-mahomes` wraps the head in
`g.bob` with an `animateTransform` rotate around the neck. Keep any such motion inside the piece's own file (the site draws a moving piece as a real copy, not a <use>, since Safari
freezes motion inside a <use>).
`newtons-cradle`: the end balls swing (rotate about the bar, 15 deg, 1.3 s). `spider` (a wall piece, file = its 132 x 44 patrol box):
`animateMotion` walks a loop (walk, stop, turn around, walk back), legs step while it walks.

## Case updates from Graham Shelf.svg (Dec 2026)
The upper cabinets' top shadows (glass.svg `ba` / `ay`) now come from his file and sit OVER the doors (they were under them), and
the light switch (back.svg `g#l`, kit `case.switch`) moved 42 units right so phones still show it.
The molding bars over the upper cabinets moved from back.svg to glass.svg (`g#mold`, after the doors), so they sit in front of them.

## Earned pieces besides trophies + medals
`rival-redhair` = the Cyber Trophy (the branding iron, a wall piece; Graham's file, was "mic stand"); a kit `rival-<key>` beats the
Rivalry page art. The Plate: `plate-<year>` (kind wall, cat trophy) = the license plate of that year's regular-season last place
(fewest wins, then points for). Only he gets it. A year with no plate drawing gives nothing: add `items/plate-<year>.svg` + a kit line.
Given out once every team has played its last regular-season game (the site works it out; no need to wait for the playoffs).
Drawn so far: 2020, 2022, 2024 (Graham), 2021 (Scarpitti), 2025 (Schilling), 2026 (Scotty). 2023 (Scarpitti) has no drawing yet.

## Inventory Items.svg (Dec 2026)
Frames (`frame-*`, the mat has a hole + `screen` so a photo shows), the Steelers banner, the Zeppelin poster and the megaphone are wall
pieces; card boxes, cups, Sparks, bottles, the saucer plant and the Newton's cradle are shelf pieces.

Flat tops (owner): anything boxy takes a `top` so pieces can stack on it: the Pokémon card boxes (card-box-1..4), the candy bars,
the terrarium, plus the books, board games, TV, tape rack, cube, Xbox, Crumbl and pizza boxes from before.

- `case.switch.cols` = the shiplap board centers; a moved switch snaps to the nearest one that fits its wall.
- An item with `"bgHang": false` never hangs on a background spot.
- A hanging item with `"shadow": "<group id>"` (the Masters flag, `hs`): that group is its drop shadow; the site cuts it off at the shelf's bottom edge so it seems to fall from behind the shelf (no lining it up). A rect `<id>x` in the group (opacity 0 in the file) runs the shadow up behind the shelf. Background spots give their front's depth as `edge` (side shelves 11.3, countertops 8.4).
- No `mix-blend-mode: multiply` inside a clipped group in an item: a clip makes its own blend group, so the multiply has nothing to darken and the shading comes out white. The Masters flag's fabric shadows were turned into black at alpha (1 - gray) for that reason.
- `built/greg.json` = Greg's shelf (his drawing on the kit case). New piece from it: `bottle-black-label`.
- `bobblehead-necklace` = the bobblehead and cross necklace as one hang piece (the chain wraps behind the base); a hang piece's `tuck` is how far above the shelf top its box starts (medals 1.4, towel 3.5, this one 43.73). The separate bobblehead and necklace were removed.
- `built/scarpitti.json` = Scarpitti's shelf. New pieces from it (src "scarpitti"): his 2018 Champion banner (`who: "scarpitti"` = only his), plate-2021, baseball-cube, plant-blue-pot, books-into-the-wild (flat top), can-american-light, cans-american-light, hat-boonie, five-hour-energy, jersey-pirates, bat, books-8.
- `built/scotty.json` = Scotty's shelf (Scotty Shelf.svg, + 244.15, 158.34). New pieces (src "scotty"): pennant-penn-state, hockey-sticks, banner-eagles, poster-doors (walls), foam-finger, cans-miller, bottle-scotch, glass-rocks, lava-lamp, tv-stand + tv-gray (both have a `top`; the gray TV takes a photo), vhs-blockbuster, vhs-blockbuster-2, dvds; plus `rival-dope` (the Dope Cup with all three steam lines; it beats rivalry/trophies/dope-cup.svg on the shelf). Small shelves keep their `w` from the built file.
- A built item can carry `photo` (a file in built/media/, e.g. Scotty's TV = media/scotty-tv.gif, Coyne's computer = media/coyne-computer.gif): the screen opens showing it; the member can change it.
- `built/coyne.json` = Coyne's shelf (Coyne Shelf.svg, + 244.2, 158.33). Every piece was in the kit already; his file updated two: `computer` (now with a reflection on the screen) and `plant-fern` (smaller, shadow moved). His smaller Eagles helmet and tilted football use the kit's helmet-eagles and football.
- `built/garrett.json` = Garrett's shelf (Garrett Shelf.svg, + 246.45, 158.31). 15 new pieces: banner-anderton + cert-onion (`who` garrett), wordle-board, sign-texas, frame-polo (wall); glass-ice, helmet-cowboys, bobblehead-spurs (head bobbles: SMIL rotate about the neck, like bobblehead-mahomes), blue cups (cup-tipped-blue, pom-pom-cup-blue, cup-balls-blue), cans-coors, hat-cowboy, cactus (replaced the old kit cactus; alias cactus-2), bottle-jack, books-9, books-stack (`top`, the football sits on it).
- `built/hayden.json` = Hayden's shelf (Hayden Shelf.svg, + 246.31, 158.18). 10 new pieces: banner-champ-2017-hayden + trophy-knot (`who` hayden), frame-orange (wall, takes a photo: its opening is dimmed with `opacity:var(--sk-glass,.3)`, which the builder sets to 0 over a photo), jersey-harrison, banner-west (wall); bonsai, lion-penn-state, books-stack-2 (`top`), books-10; rival-leftovers = the Doggy Bag at its real size (traveling: it sits on Garrett's built shelf, the 2026 holder). The Squid Game belt hangs in his orange frame (he won the 2026 Squid Game).
- `built/anthony.json` = Anthony's shelf (Anthony Shelf.svg + Anthony 2.svg, + 246.30, 157.95). 13 new pieces: banner-jolly-roger, jersey-cooley, pennant-wvu, frame-wood-mini (screen, dimmed glass `var(--sk-glass)`), sign-hot-dogs (wall; its neon is an animated GIF inside the SVG, `href` not `xlink:href` so the builder draws it as a moving piece, with the cord + outlet) (wall); cans-busch, hat-maga, helmet-washington, books-stack-3 (`top`), paper-ball, trash-can + trophy-jd-power (`who` anthony); rival-hate (the Hate Trophy, on Gangus's built shelf, the 2026 holder) and squid-belt redrawn at his size. A built item may carry `z` (drawn in front: the hat over the bottles). His file's third RB medal is left out (he has two).
- Moving pictures inside a piece: `items/lava-lamp.svg` carries the lava as an animated WebP (data URL, every other frame, 60 ms each, cut from the owner's GIF) in an `<image>` clipped to the glass and drawn under the lamp, so lamp and lava are one piece everywhere (tray, shelf, drag). The site draws any piece with an `<image>` as a real copy, like the SMIL pieces (Safari freezes them inside a `<use>`).

- Frames (Dec 2026): the matted frames' mat path no longer has the sub-path that filled the opening (it hid the photo); `screen` = the mat opening. Wall pieces can hang on the side walls (`case.sideWalls`, else `case.switch.walls`).
- Chair rail (Dec 2026): back.svg has ids `rail`, `panels`, `wsc` for the rail, wainscot panels and fill; kit `case.rail` (y, h, max, panels, bg, grab) lets it drag down in the lab.

## Fridge (fridge/)
`fridge-l.svg` / `fridge-r.svg` = the owner's Updated Fridge file (Dec 2026; left as drawn, right = its mirror; the open door from his first
file), in groups: floor (its own floor shade; the cabinet's cabXfloor hides while it shows), back, s1x + s2x (each movable shelf's shade and
light off/on, drawn under the glow and posts), glow, base, s1 + s2 (the movable shelves), floorshelf, drinks (empty, for the drinks library),
l0-off / l0-on (top light), top, shadow (tower shade), leg, closed, open. kit.json `case.fridge` places each side (x, y, door, hinge, shelf tops, light
boxes) and names the back.svg group it replaces (`cabL` / `cabR`, the lower cabinets, wrapped in case/back.svg #ab).
`case.fridge.cut` = the tower's outer x on each side (the fridge is drawn over glass.svg and cut there). The lower cabinets' outer
floor shade is its own group (`cabLfloor` / `cabRfloor`) so it stays when a fridge goes in. Items with `drink: true` can be placed
any number of times (fridge drinks).
