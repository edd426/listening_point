# Intent: a night you can see

Author: Evan (2026-12-05: "go ahead with each of these. 3 has especially been an issue. I usually can't
make anything out at night."), written up by Claude. Status: built on `look/light`; waits for Evan's go on
the look test (`out/look/night/`).

## Problem

- At night the frame is close to black below the horizon. Measured on the installed frames of
  2026-12-04 at 19:00, of 255: the sky 20, the grass 17, the field 14, the sea 19. Nothing separates.
  Three pools of lamplight are all that shows of the land.
- In December that is the picture for 15 hours of the day, and for every evening Evan sees it.
- It starts before night: level ground is drawn at 89 under a high sun, 27 at sunset and 17 at night.
  The land goes dark while the sky is still bright, then dips and lifts a little through twilight.
- Thin high cloud on a moonless night draws as even dark ripples across the whole sky (the same frame).
  It reads as a rendering fault.

## Proposed outcome

- At any hour of the night the path, the walls, the shed, the garden, the flock, the shore and the pier
  can be made out at a glance, with no moon and under cloud.
- It is still night: blue, flat-lit, the sky dark overhead with all its stars, the lamps and windows the
  brightest things, a moonlit night still lighter than a dark one.
- The land darkens steadily from the afternoon into the night and then holds.
- No ripples in a moonless sky.

## Affected users and systems

- `renderers/procedural/core.py` (the light tables, the ambient light), `sky.py` (cirrus at night), and
  through the tables `cumulus.py`, `air.py`, `hillside.py`.
- Every frame with the sun under about 15 degrees changes. Frames with the sun higher do not.
- The shore: the kit's reference frames must not change (reference set r3 keeps its digest). The objects
  on the shore are lit by the same light as the ground, so they lift with it.

## Constraints

- The layout, the colour and the mood stay (`intent.md`). Restraint: a night, not a dim day.
- The real-world ties stay: the moon's phase still decides how light the night is; cloud still hides stars.
- A look test first; Evan says go.
- No added render time.

## Open questions

- How light. The look test shows the proposed level and one brighter, on a moonless and on an overcast
  night. One table (`core.AMB`) sets it.
