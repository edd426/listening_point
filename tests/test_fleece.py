#!/usr/bin/env python3
"""Tests for the sheep's fleece (intent/sheep-backs): fauna.sheep_bands.

usage: ./venv/bin/python -m unittest tests.test_fleece      (from the repo root; a few seconds)

Offline: fair weather and a small frame.
"""
import datetime as dt
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "renderers", "procedural"))
import listening_point as lp  # noqa: E402
from day import Day  # noqa: E402

SCALE = 0.1
D = dt.date


def frame(day, hhmm):
    return lp.Frame(day, int(hhmm[:2]) * 60 + int(hhmm[3:]), SCALE)


class Fleece(unittest.TestCase):
    def test_the_tones_lie_in_level_bands(self):
        """Each tone of the fleece fills the body above a level line that hangs a little in locks: no tone is an
        ellipse inside the outline (which drew the sheep as tables under a low sun behind them)."""
        import fauna

        fr = frame(Day(D(2026, 12, 5), weather="fair"), "12:00")
        sp = fauna.Sprite(0.0, 0.0, 100.0, 1)
        rx, ry, cy = 0.6, 0.31, 0.56
        fr.sheep_bands(sp, np.random.default_rng(1), 0.0, cy, rx, ry, 2.2, np.full(3, 100.0), np.full(3, 200.0))
        self.assertEqual(len(sp.ops), 4)
        tops, floors = [], []
        for kind, pts, w, col, edge in sp.ops:
            self.assertEqual(kind, "p")
            self.assertIs(edge, False)
            P = np.array(pts) / 100.0 * np.array([1, -1])         # back to metres, up positive
            self.assertLessEqual(np.abs(P[:, 0]).max(), rx)       # inside the outline
            self.assertLessEqual(P[:, 1].max(), cy + ry)
            self.assertAlmostEqual(P[:, 1].max(), cy + 0.975 * ry, delta=0.01)   # every tone reaches the back
            arc, locks = P[:18], P[18:]                           # the outline's arc, then the edge the tone ends at
            self.assertAlmostEqual(arc[0, 1], arc[-1, 1], places=6)   # that edge runs between two points at one
            self.assertLessEqual(locks[:, 1].max(), arc[0, 1] + 1e-9)     # height, and the locks hang only a
            self.assertGreater(locks[:, 1].min(), arc[0, 1] - 0.13 * ry)  # little below it: a level line
            self.assertGreater(locks[:, 0].min(), arc[-1, 0])
            self.assertLess(locks[:, 0].max(), arc[0, 0])
            tops.append(float(col.mean()))
            floors.append(float(arc[0, 1]))
        self.assertEqual(tops, sorted(tops))                      # lighter toward the back
        self.assertEqual(floors, sorted(floors))                  # each band starts higher than the last


if __name__ == "__main__":
    unittest.main()
