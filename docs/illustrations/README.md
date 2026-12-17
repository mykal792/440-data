# Illustrations

Every drawing of every member, for the site's Illustrations page (anyone can download one to use as a
profile picture anywhere). Moved over from the Wix Illustrations gallery in Dec 2026.

- `<style>/<key>.jpg` = the full-size picture (1800 x 1800, white background). This is what downloads.
- `thumbs/<style>/<key>.jpg` = a 420px copy the page shows (keeps the page light).
- `illustrations.json` = the styles in page order (newest first) with their names and who has one.

Styles: `2024-jersey`, `2024-head`, `2020`, `doodle`, `2017`. Cam and Chipper's 2024 pictures were made from
their site SVGs (`avatars-profile/`, `avatars-head/`) at the same size and spot as everyone else's.

Add a drawing: drop `<key>.jpg` (square, 1800px) in the style's folder, a 420px copy in `thumbs/<style>/`,
and add the key to that style's `members` in `illustrations.json`. A new style = a new folder pair + a new
entry in `styles` (put it first to show it first).
