#!/usr/bin/env python3
"""A day in one picture: time runs from left to right across the scene.

usage: time_slice.py DAY_DIR OUT.jpg [--from HH:MM] [--to HH:MM] [--strips N] [--quality Q]

DAY_DIR holds a day's frames as HHMM.jpg (any renderer's; the installed ones are in
~/Pictures/Wallpapers/The Listening Point/days/YYYY-MM-DD). The picture is cut into upright strips, and
each strip is taken from the frame of its own minute: --from (default 00:00) at the left edge, --to
(default 24:00) at the right. Without --strips there is one strip for every two pixel columns, so the
day passes smoothly; with a small number (24, say) the strips show as panels. A minute with no frame
takes the nearest one that has.

Reads the frames and writes one JPEG. One frame is open at a time, so it is light on memory.
"""
import argparse
import bisect
import os
import re
import sys

from PIL import Image


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def frames(day_dir):
    """The minutes that have a frame in day_dir, sorted, and the path of each."""
    got = {}
    for name in os.listdir(day_dir):
        m = re.fullmatch(r"(\d\d)(\d\d)\.jpg", name)
        if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
            got[int(m.group(1)) * 60 + int(m.group(2))] = os.path.join(day_dir, name)
    return sorted(got), got


def nearest(have, m):
    """The member of the sorted list `have` nearest to m (the earlier of two equally near)."""
    i = bisect.bisect_left(have, m)
    near = have[max(0, i - 1):i + 1]
    return min(near, key=lambda h: (abs(h - m), h))


def plan(width, t0, t1, strips=None):
    """The strips as (x0, x1, minute): the columns x0..x1 of the picture come from that minute's frame.
    The minute is the one at the strip's middle; --to itself is never reached."""
    n = strips or max(1, width // 2)
    n = min(n, width)
    out = []
    for i in range(n):
        x0, x1 = width * i // n, width * (i + 1) // n
        m = int(t0 + (t1 - t0) * (i + 0.5) / n)
        out.append((x0, x1, min(m, 1439)))
    return out


def time_slice(day_dir, t0=0, t1=1440, strips=None):
    have, path = frames(day_dir)
    if not have:
        raise SystemExit("no HHMM.jpg frames in " + day_dir)
    with Image.open(path[have[0]]) as first:
        size = first.size
    out = Image.new("RGB", size)
    opened, im = None, None
    for x0, x1, m in plan(size[0], t0, t1, strips):
        src = nearest(have, m)
        if src != opened:
            if im is not None:
                im.close()
            im, opened = Image.open(path[src]), src
            if im.size != size:
                raise SystemExit("frames of two sizes: %s is %dx%d, not %dx%d" % ((path[src],) + im.size + size))
        out.paste(im.crop((x0, 0, x1, size[1])), (x0, 0))
    if im is not None:
        im.close()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("day_dir")
    ap.add_argument("out")
    ap.add_argument("--from", dest="t0", default="00:00")
    ap.add_argument("--to", dest="t1", default="24:00")
    ap.add_argument("--strips", type=int, default=None)
    ap.add_argument("--quality", type=int, default=92)
    a = ap.parse_args(argv)
    t0, t1 = minutes(a.t0), minutes(a.t1)
    if not 0 <= t0 < t1 <= 1440:
        ap.error("--from must be before --to, within the day")
    time_slice(a.day_dir, t0, t1, a.strips).save(a.out, quality=a.quality)
    print("wrote", a.out)


if __name__ == "__main__":
    sys.exit(main())
