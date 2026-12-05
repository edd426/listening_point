# Intent: sheep that are not tables

Author: Evan (2026-12-05: "go ahead with each of these", item 4), written up by Claude. Status: built on
`look/light`; waits for Evan's go on the look test (`out/look/sheep/`).

## Problem

Under a low sun behind the flock (a winter noon, an evening) each sheep reads as a round table: a flat
grey top inside a white scalloped rim, on four thin straight legs. The fleece's tones were drawn as
ellipses nested inside its outline, which is how a disc seen from above is drawn; in summer the tones are
nearly equal and it does not show.

## Proposed outcome

A woolly body with a lit back and a shaded flank and belly, in every light; legs that taper to a hoof.
The outline, the size, the head and the rim of light stay as they are (Evan liked phase 3's animals).

## Spec

1. `fauna.sheep_bands`: each tone fills the body above a level line (the belly's tone below -0.5 of the
   half height, then the flank, two steps, and the back's tone above 0.6), its lower edge hanging in locks
   of at most 0.11 of the half height. Used for ewes side on, lying, from the front and from behind, and
   for lambs.
2. Ewes' legs taper from 0.09 m at the body to 0.04 at the foot, with a darker hoof.
3. Nothing else of the animals changes; frames without sheep in them are unchanged by this.

Proof: `tests.test_light` (`Fleece`), `tests.test_fauna`; `out/look/sheep/` (a sheet of large sheep in six
lights, and real-size crops).
