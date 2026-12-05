#!/usr/bin/env python3
"""Tests for dusk on the water and on the grass (intent/dusk-light): sea.sea_glass, land.grass_graze.

usage: ./venv/bin/python -m unittest tests.test_dusk      (from the repo root; a few seconds)

Offline: fair weather and small frames.
"""
import datetime as dt
import os
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "renderers", "procedural"))
import listening_point as lp  # noqa: E402
from day import Day  # noqa: E402

SCALE = 0.1
D = dt.date


def frame(day, hhmm):
    return lp.Frame(day, int(hhmm[:2]) * 60 + int(hhmm[3:]), SCALE)


class Dusk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.day = Day(D(2026, 12, 5), weather="fair")

    def test_the_mirror_is_for_a_low_sun_on_quiet_water(self):
        noon, set_, night = (frame(self.day, t) for t in ("12:00", "15:50", "21:00"))
        self.assertEqual(noon.sea_glass(), 0.0)
        self.assertEqual(night.sea_glass(), 0.0)
        self.assertGreater(set_.sea_glass(), 0.5)                # fair weather's light breeze
        set_.wx.wind_ms = 2.0                                    # light airs: whole
        self.assertGreater(set_.sea_glass(), 0.9)
        set_.wx.wind_ms = 9.0                                    # a breeze breaks it
        self.assertEqual(set_.sea_glass(), 0.0)

    def test_the_grass_takes_a_low_sun(self):
        """None of it with the sun high or down; most in its last degrees; none when cloud hides the sun."""
        self.assertEqual(frame(self.day, "21:00").grass_graze(), 0.0)
        low = lp.Frame(self.day, 15 * 60 + 20, SCALE, sun="on")
        self.assertGreater(low.grass_graze(), 0.5 * 0.30 * low.sun_str)
        self.assertEqual(lp.Frame(self.day, 15 * 60 + 20, SCALE, sun="off").grass_graze(), 0.0)
        high = lp.Frame(Day(D(2027, 6, 21), weather="fair"), 13 * 60, SCALE, sun="on")
        self.assertEqual(high.grass_graze(), 0.0)


if __name__ == "__main__":
    unittest.main()
