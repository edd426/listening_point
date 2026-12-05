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
