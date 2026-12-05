# Intent: dusk on the water and on the grass

Author: Evan (2026-12-05: "go ahead with each of these", items 1 and 2 of Claude's list of 2026-12-04),
written up by Claude. Status: built on `look/light`; waits for Evan's go on the look test
(`out/look/dusk/`).

## Problem

- On 2026-12-04 at 15:30 the sky was pink cloud on blue and the bay under it grey. The sea mirrors the
  sky, but the mirror fades within a few degrees of the horizon (`sea.py`), so the colour stays in a
  strip along it.
- In the same frame, with the sun on the horizon, the grass was a dull olive. Level ground gets next to
  nothing from a sun that low, though standing grass does.

## Proposed outcome

- With the sun low, or just down, over quiet water the coloured sky lies across the bay.
- With the sun low the grass is gold where the light reaches it and the long shadows show against it.
- Nothing changes with the sun high, at night, or in a breeze (the water).

## Constraints

- The layout, the colour and the mood stay; restraint. A look test first.
- The reference frames do not change (one of them is a golden hour).

## Spec

1. `sea.sea_glass()`: 0 to 1, whole with the sun between 2 and -5 degrees and the wind under 2.5 m/s;
   none above 8 degrees, below -10, or from 7 m/s. It lengthens the mirror's reach from 5.5 degrees to
   up to 14.5 (`GLASS_REACH`) and lifts its floor from 0.10 to 0.22. Not in reference frames (they keep
   the old sea).
2. `land.grass_graze()`: the grass takes `GRAZE` (0.30) of the sun's direct light as if turned to it, times
   `sun_str`, fading out between a sun at 6 and at 22 degrees; more at the tufts' tips, 0.4 of it on the
   path, none on the shingle, on built things, under lying snow or in shadow. Not in reference frames.
3. The land's ambient at a low sun is part of `intent/night-light` (requirement 1).

Proof: `tests.test_light` (`Dusk`); the reference digest; `out/look/dusk/`.
