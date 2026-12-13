# Trophy shelf kit

Pieces for the trophy shelf builder (the site's /shelf-lab/ test page). `kit.json` lists them all.
Every piece is its own SVG, cut from the owner's master file at the same coordinates, so
`x / y / w / h` in kit.json are where it sits on the case artboard (`case.box`).

- `case/back.svg` - the room, cabinets, decorative side shelves (not editable) and the tower's wood back.
  The side shelves' lights are the groups listed in `case.lightIds` (hidden / dimmed when lights are off).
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
