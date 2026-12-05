# Intent: a day in one picture

Author: Evan (2026-12-05: "go ahead with each of these", item 5), written up by Claude. Status: the tool
is built on `look/light`; a picture for the README waits for the looks above to be settled.

## Problem

The README shows two stills and a sheet of 24 thumbnails. None of them shows at a glance what the
project is: one place through a whole real day.

## Proposed outcome

One still in which time runs from left to right across the scene: night, dawn, the day, dusk, night. For
showing the project (the README, a release); not shown on the desktop.

## Spec

`tools/time_slice.py DAY_DIR OUT.jpg [--from HH:MM] [--to HH:MM] [--strips N]`: cuts the frame into N
upright strips (default one per pixel column pair) and takes each from the frame of its minute, from
`--from` at the left edge to `--to` at the right. Missing minutes take the nearest frame. With `--strips`
small (24 or so) the strips show as panels with hard joins. Reads frames only; writes one JPEG; nothing in
git.

Proof: `tests.test_time_slice`; a picture of an installed day in `out/look/time-slice/`.
