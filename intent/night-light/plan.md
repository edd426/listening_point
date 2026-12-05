# Plan: a night you can see

1. `core.py`: the new tables, `REFERENCE_TABLES`, `FrameBase.tab`, `MOON_ADAPT`, the night's ambient under
   cloud. `sky.py`, `cumulus.py`, `air.py`, `hillside.py`: read the tables through `tab`. `sky.py`: cirrus
   at night.
2. `tests/test_light.py`.
3. Look test, half size, before (`main`) over after: a moonless night, a half moon, a full moon, a full
   moon on snow, the real night of 2026-12-04 (thin high cloud), an overcast, fog, a summer night, and
   five minutes through dusk. A brighter variant of two of them.
4. Probes: unit tests, the reference digest, the shore render test, the sweep, a summer noon.
5. On Evan's go: merge, `tools/install.sh`, delete today's and tomorrow's frames from the first minute
   the sun is under 15 degrees so they render again (about 2.5 hours of rendering a day's worth; the
   helper falls back to the old frames meanwhile), `STATUS.md`. The README's 19:00 picture is from v3.0
   and would want making again with the release after.

Risk: he finds it too light or too dark. `core.AMB` below -4 is the one dial; a second look costs minutes.

## Results (2026-12-05, branch `look/light`, commits abc5448 to 38796b6)

- `./venv/bin/python -m unittest discover -s tests`: 188 OK (16 of them new: `test_light` 7, `test_dusk` 2,
  `test_fleece` 1, `test_time_slice` 6).
- `tests/test_shore_reference.py`: 4/4 (the existing set's digest holds; a scratch build is deterministic).
- `tests/test_shore_render.py`: 7/7 with `LP_BASELINE=look/light`. With the default baseline (`main`) its
  first test fails, as it must until this is merged: it holds no-shore frames to `main`'s bytes, and a
  dawn frame is a changed frame. Expect the same on a push of this branch to CI.
- `tests/sweep.py --dates 10`: 20 of 20 commands.
- A summer noon (2027-06-21 13:00, half size): the same bytes as `main`'s with this change and
  `dusk-light`; with `sheep-backs` it differs in the flock's corner of the field only (6,077 pixels).
- Measured on the look test's frames (mean of the region, of 255), before to after: a moonless night's
  grass 17 to 35, the field 13 to 27; an overcast night's grass 13 to 29; through dusk (16:00 to 17:30)
  the grass went 27, 20, 23, 22, 19 and now goes 41, 37, 36, 36, 36.
- Cost: not measured over a day. The look test's single half-size night frames took 7 s each before and
  after.
- Look test: `out/look/night/` (pairs, `levels-*`, `full/`, a README).
