#!/usr/bin/env python3
"""Tests for tools/time_slice.py: a day in one picture.

usage: ./venv/bin/python -m unittest tests.test_time_slice      (from the repo root; a second)
"""
import os
import sys
import tempfile
import unittest

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import time_slice as ts  # noqa: E402


def day(tmp, mins, size=(48, 10)):
    """A day of flat frames: minute m is the grey m // 6 (0-239), saved without loss worth the name."""
    for m in mins:
        Image.new("RGB", size, (m // 6,) * 3).save(os.path.join(tmp, "%02d%02d.jpg" % divmod(m, 60)), quality=100)


class Plan(unittest.TestCase):
    def test_strips_tile_the_width_in_order(self):
        for width, n in ((2880, None), (2880, 24), (101, 7), (5, 40)):
            p = ts.plan(width, 0, 1440, n)
            self.assertEqual(p[0][0], 0)
            self.assertEqual(p[-1][1], width)
            for (a0, a1, am), (b0, b1, bm) in zip(p, p[1:]):
                self.assertEqual(a1, b0)
                self.assertLess(a0, a1)
                self.assertLessEqual(am, bm)
            self.assertLess(p[-1][2], 1440)

    def test_the_window_sets_the_first_and_last_minute(self):
        p = ts.plan(2880, 5 * 60, 19 * 60, 28)
        self.assertEqual(p[0][2], 5 * 60 + 15)
        self.assertEqual(p[-1][2], 18 * 60 + 45)

    def test_nearest(self):
        have = [10, 20, 40]
        self.assertEqual([ts.nearest(have, m) for m in (0, 10, 14, 15, 16, 31, 99)], [10, 10, 10, 10, 20, 40, 40])


class Picture(unittest.TestCase):
    def test_each_strip_comes_from_its_minute(self):
        with tempfile.TemporaryDirectory() as tmp:
            day(tmp, range(0, 1440, 30))
            im = ts.time_slice(tmp, 0, 1440, 48)
            self.assertEqual(im.size, (48, 10))
            for x in range(48):
                want = (x * 30) // 6                 # strip x is minute 30x + 15: the frame of minute 30x
                self.assertAlmostEqual(im.getpixel((x, 5))[0], want, delta=2, msg=x)

    def test_missing_minutes_take_the_nearest_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            day(tmp, [600, 660])
            im = ts.time_slice(tmp, 0, 1440, 4)
            self.assertAlmostEqual(im.getpixel((0, 0))[0], 100, delta=2)
            self.assertAlmostEqual(im.getpixel((47, 0))[0], 110, delta=2)

    def test_other_files_are_ignored_and_an_empty_day_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "sheet.jpg"), "w").close()
            open(os.path.join(tmp, "2460.jpg"), "w").close()
            with self.assertRaises(SystemExit):
                ts.time_slice(tmp)


if __name__ == "__main__":
    unittest.main()
