# Spec: a night you can see

## Concerns

- **This is a change of look**, the largest since v3: every dusk, night and dawn frame. It waits for Evan.
- **Less true to a camera, more to an eye.** A camera exposed for the day sees a black night. The land's
  light now falls far less than the real light does, as for an eye that adapts or a painter who keeps the
  land readable under a bright sky. The sky's own brightness still follows the sun, so stars come out as
  before.
- **The kit's preview and the Mac differ more at night.** A maker's object is previewed against the old
  night (reference r3, 22:30 under a full moon) and shown on the Mac in the lifted one: lighter, never
  darker. Nothing is judged at night (rule 7 looks at noon and golden hour).
- **Cast shadows from the moon are a little fainter**, since a shadow takes at most the direct light's
  share and the sky's share has grown (`shore.shore_direct`). The same holds for the walls' and the
  tower's moon shadows: softer contrast, lighter shade.
- **Fog at night is paler** (it takes the horizon's colour).

## Requirements

1. `core.AMB`, the sky's light on the land, is raised from a sun at 6 degrees down: by a twentieth
   at 6, to 2.5 times at -18 and below (green channel; bluer as it darkens). Level ground of a mid
   grey is shown at 38 to 40 of 255 from sunset through the night (it was 27 falling to 17), and
   never gets lighter again after the early afternoon by more than 0.6.
2. `SKY_MID` and `SKY_HOR` are raised at -12 and below (the horizon to about 1.5 times), `SKY_ZEN`
   barely: a paler band along the horizon that the far shore, the island and the hill stand against.
   `CLOUD_LIT` and `CLOUD_SHADE` are raised at -10 and below, so cloud reads against the sky.
3. Under a bright moon the lift gives way: the ambient is scaled by `1 - MOON_ADAPT * moon_str / 0.30`
   (0.35 for a full moon high in a clear sky). The moon's own light (`moon_str`, and so the shore's
   `MOON_FULL`) is unchanged.
4. At night cloud and rain no longer dim the ground's light (the `1 - 0.15 cover` and
   `1 - 0.25 rain` factors fade out with `night`); by day they do as before.
5. High cloud at night without a moon keeps 5% of its opacity (it was 20%).
6. The reference frames keep the tables they were made with (`core.REFERENCE_TABLES`, `FrameBase.tab`)
   and none of 3 to 4: reference set r3 keeps its digest.
7. With the sun above 15 degrees no table differs: such frames are byte-identical to `main` (unless
   another change on the branch touches them).

## Proof

- `./venv/bin/python -m unittest tests.test_light` (`Night`): the level of the land at night against noon;
  the steady fall through dusk; the blue and the horizon band; the moon's give-back; cloud at night; the
  reference tables at the reference minutes; the high sun.
- `./venv/bin/python -m unittest discover -s tests`; `tests/test_shore_reference.py` (r3's digest);
  `tests/test_shore_render.py`; `tests/sweep.py`.
- A summer noon frame equal to `main`'s byte for byte.
- The look test: `out/look/night/` (`render.sh`, `README.md`, `pair-*.jpg`).
