#!/usr/bin/env python3
"""Tests for the light from a low sun into the night (intent/night-light): core.py's tables and ambient light.

usage: ./venv/bin/python -m unittest tests.test_light      (from the repo root; a few seconds)

Offline: fair or fixed weather and small frames.
"""
import datetime as dt
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "renderers", "procedural"))
import listening_point as lp  # noqa: E402
import core  # noqa: E402
from day import Day  # noqa: E402

SCALE = 0.1
D = dt.date
UP = np.array([0.0, 0.0, 1.0], np.float32)


def frame(day, hhmm):
    return lp.Frame(day, int(hhmm[:2]) * 60 + int(hhmm[3:]), SCALE)


def shown(fr, albedo=100.0):
    """Level ground of a grey albedo as the finished frame shows it (the tone curve included), 0-255."""
    c = (albedo * fr.light(UP)).reshape(1, 1, 3).astype(np.float32)
    lp.tone(c, fr.night)
    return float(c.mean())


class Night(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dark = Day(D(2026, 12, 5), weather="fair")          # no moon in the evening
        cls.moon = Day(D(2026, 12, 24), weather="fair")         # a full moon, high by 21:00
        cls.cloud = Day(D(2026, 12, 3), weather="synthetic")    # overcast at 21:00

    def test_the_land_stays_readable(self):
        """Level ground on a moonless night is shown at a third of its noon level or more, and at least at
        30 of 255 for a mid grey: it was 17."""
        noon, night = shown(frame(self.dark, "12:00")), shown(frame(self.dark, "21:00"))
        self.assertGreater(night, 30.0)
        self.assertGreater(night, noon / 3)
        self.assertLess(night, noon * 0.6)                       # and it is still night

    def test_dusk_darkens_steadily(self):
        """From the afternoon into the night the land never gets lighter again, and never drops below the
        night's level on the way (it used to dip at the end of twilight)."""
        fr = [lp.Frame(self.dark, m, SCALE, sun="on") for m in range(14 * 60, 19 * 60 + 1, 10)]   # no cloud's flicker
        v = [shown(f) for f in fr]
        for a, b, f in zip(v, v[1:], fr[1:]):
            self.assertLess(b, a + 0.6, "at sun %.1f" % f.sun_alt)
        self.assertGreater(min(v), v[-1] - 0.6)

    def test_night_is_blue_and_the_sky_is_lighter_at_the_horizon(self):
        fr = frame(self.dark, "21:00")
        self.assertGreater(fr.amb[2], 1.4 * fr.amb[0])
        self.assertGreater(fr.tab("SKY_HOR").mean(), 2.5 * fr.tab("SKY_ZEN").mean())

    def test_a_bright_moon_takes_back_some_of_the_lift(self):
        dark, moon = frame(self.dark, "21:00"), frame(self.moon, "21:00")
        self.assertGreater(moon.moon_str, 0.15)
        self.assertLess(moon.amb.mean(), dark.amb.mean() * 0.9)
        self.assertGreater(shown(moon), shown(dark))             # the moonlit night is still the lighter one

    def test_cloud_does_not_darken_the_night(self):
        """Under an overcast the night's ground light is within a tenth of a clear night's (by day cloud
        still takes its share)."""
        fr = frame(self.cloud, "21:00")
        self.assertGreater(fr.overcast, 0.8)
        self.assertGreater(fr.amb.mean(), 0.9 * frame(self.dark, "21:00").amb.mean())

    def test_reference_frames_keep_their_tables(self):
        """The shore kit's reference frames are lit by the tables they were made with, at all four minutes."""
        day = Day(D(2027, 3, 21), weather="clear", reference=True)
        for hhmm in ("11:50", "17:20", "22:30"):
            fr = frame(day, hhmm)
            for name, table in core.REFERENCE_TABLES.items():
                np.testing.assert_array_equal(fr.tab(name), core.keys(table, fr.sun_alt), name + " " + hhmm)
            self.assertEqual(fr.grass_graze(), 0.0)
        fr = frame(day, "22:30")
        np.testing.assert_allclose(fr.amb, core.keys(core.REFERENCE_TABLES["AMB"], fr.sun_alt), rtol=1e-6)

    def test_the_high_sun_is_as_it_was(self):
        """With the sun above 15 degrees no table differs from the reference's."""
        for name, table in core.REFERENCE_TABLES.items():
            for alt in (15.0, 22.0, 40.0, 65.0):
                np.testing.assert_array_equal(core.keys(getattr(core, name), alt), core.keys(table, alt), name)


if __name__ == "__main__":
    unittest.main()
