# Trophy shelves

One folder per manager (`docs/shelves/<key>/`), opened by SHELF on the league site's
profile pages. `shelf.json` lists the pieces bottom to top, all on one canvas
(`w` x `h`, the case's artboard):

- an SVG piece with no x/y/w/h covers the whole canvas (the case, then the items on it);
- a GIF (or any image) with x/y/w/h sits at that spot, e.g. a picture on a TV screen
  that has a see-through hole in the piece above it. `"pixel": true` keeps pixel art crisp.

The art is split into pieces only because one file got too big for Wix; the site just
stacks them. No folder = the shelf says "coming soon".
