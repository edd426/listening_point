#!/usr/bin/env python3
"""Draw The Listening Point's next day in a container and leave it in storage, an hour to a pack.

The scheduled run (16:00 UTC) draws the whole of tomorrow, and one an hour later finishes whatever it could
not (usually nothing: it ends within a minute). A run the Mac starts, after the shore changed,
draws again only the hours the change shows in. Both do the same thing: look at what is in storage, work
out what is missing or stale, and draw that.

It must cost nothing: Azure gives a subscription 180,000 vCPU-seconds and 360,000 GiB-seconds of Container
Apps a month, which is 45,000 seconds of this 4-core, 8 GiB container. So a run stops drawing after
DRAW_MAX seconds (the job's own timeout is the hard stop), and a month's runs stop at MONTH_MAX seconds,
counted in state/usage-YYYY-MM.json. A run is charged in full before it starts and corrected at its end,
so a crash counts too.

Storage (containers and blobs):
  days/YYYY-MM-DD/HH.tar         the hour's frames, HHMM.jpg
  days/YYYY-MM-DD/manifest.json  {"packs": {"HH": {sha256, bytes, frames, record}}}, written after each pack
  days/YYYY-MM-DD/log.txt        what the renderer said
  state/log.txt                  what the last run said (nothing else keeps it)
  shore/cache.tar                the shore the Mac checked (ledger.json, objects/, reference/<id>/)
  state/weather.tar              the forecasts so far: the story reads the weather of the days before
  state/usage-YYYY-MM.json       {"seconds": n}
  app/app.tar.gz                 this program and its libraries (cloud/deploy.sh; bootstrap.py loads it)

environment: BLOBS (the account's blob URL); optional DAYS=2026-12-23,2026-12-24 (draw these if they are
not there yet), and JOBS (4).
"""
import datetime as dt
import glob
import hashlib
import io
import json
import os
import signal
import subprocess
import sys
import tarfile
import time

T0 = time.monotonic() - max(0.0, time.time() - float(os.environ.get("STARTED", time.time())))    # bootstrap.py's start
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import azblob  # noqa: E402
import shore_sync  # noqa: E402

RENDERER = os.path.join(ROOT, "renderers", "procedural", "listening_point.py")
TZ = "Europe/Budapest"
EVERY = 2                                               # as tools/nightly.py
FRAME = ["--scale", "0.6666667", "--quality", "85"]     # as tools/nightly.py
RUN_MAX = 22 * 60           # the job's replicaTimeout (main.bicep)
DRAW_MAX = 20 * 60 + 30     # stop drawing here, and send what there is
MONTH_MAX = 43000           # of the 45,000 free seconds
SCHEDULED = 16              # the UTC hour of the daily run: from then on, tomorrow is due (and again an hour later)
WORK = os.environ.get("WORK", "/tmp/listening-point")


SAID = []


def log(*a):
    SAID.append(" ".join([dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S")] + [str(x) for x in a]))
    print(SAID[-1], flush=True)


def elapsed():
    return time.monotonic() - T0


def pack(folder, names):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for n in names:
            t.add(os.path.join(folder, n), n)
    return b.getvalue()


def unpack(data, folder):
    """Our own archives, but a tar can name any path: plain files inside the folder only."""
    os.makedirs(folder, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for m in t.getmembers():
            path = os.path.normpath(os.path.join(folder, m.name))
            if m.isfile() and path.startswith(os.path.abspath(folder) + os.sep):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(t.extractfile(m).read())


def hour_frames(h):
    return [f"{h:02d}{m:02d}.jpg" for m in range(0, 60, EVERY)]


def todo(now, manifests, events, asked=()):
    """[(date, [hours])] to draw. manifests: {date: manifest or None}. A day with no manifest is drawn when
    it was asked for, or when it is tomorrow and the daily run's hour has come; so are the hours such a day
    still lacks, or has only in part. Any day's hours that the shore has changed since they were drawn are drawn again."""
    out = []
    tomorrow = now.date() + dt.timedelta(days=1)
    for d in sorted(manifests):
        packs = (manifests[d] or {}).get("packs", {})
        due = d in asked or (d == tomorrow and now.hour >= SCHEDULED)
        hours = []
        for h in range(24):
            p = packs.get(f"{h:02d}")
            if p is None or p["frames"] < 60 // EVERY:
                if due:
                    hours.append(h)
                    continue
            if p is None:
                continue
            first = shore_sync.stale_from(d, TZ, p["record"], events)
            if first is not None and h >= first // 60:
                hours.append(h)
        if hours:
            out.append((d, hours))
    return out


def spans(hours):
    runs = []
    for h in hours:
        if runs and h == runs[-1][1] + 1:
            runs[-1][1] = h
        else:
            runs.append([h, h])
    return runs


def workers():
    """The memory each of the renderer's processes holds, in MB, largest first (Linux)."""
    out = []
    for p in glob.glob("/proc/[0-9]*"):
        try:
            with open(p + "/cmdline") as f:
                if "listening_point.py" not in f.read():
                    continue
            with open(p + "/status") as f:
                out += [int(ln.split()[1]) // 1024 for ln in f if ln.startswith("VmRSS")]
        except OSError:
            pass
    return sorted(out, reverse=True)


def draw(blobs, d, hours, manifest, record, shore, deadline):
    """Draw these hours of d, sending each as soon as it is whole. True when all of them were sent whole."""
    folder, day = os.path.join(WORK, "days", d.isoformat()), f"days/{d.isoformat()}"
    os.makedirs(folder, exist_ok=True)
    said = os.path.join(WORK, f"{d.isoformat()}.log")
    waiting = list(hours)

    def send(h, names):
        data = pack(folder, names)
        blobs.put(f"{day}/{h:02d}.tar", data)
        manifest["packs"][f"{h:02d}"] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                                        "frames": len(names), "record": record}
        blobs.put_json(f"{day}/manifest.json", manifest)

    def whole():
        for h in list(waiting):
            if all(os.path.exists(os.path.join(folder, n)) for n in hour_frames(h)):
                send(h, hour_frames(h))
                waiting.remove(h)

    t, jobs, tries, peak, runs = elapsed(), int(os.environ.get("JOBS", "4")), 2, [], spans(hours)
    env = dict(os.environ, PYTHONFAULTHANDLER="1")
    while runs:
        a, b = runs.pop(0)
        cmd = [sys.executable, RENDERER, folder, "--date", d.isoformat(), "--minutes", f"{a * 60}-{b * 60 + 59}",
               "--every", str(EVERY), "--jobs", str(jobs), "--skip-existing",
               "--cache", os.path.join(WORK, "weather")] + FRAME + (["--shore", shore] if shore else [])
        with open(said, "a") as f:
            start = f.tell()
            p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, start_new_session=True, env=env)
        while p.poll() is None and elapsed() < deadline:
            time.sleep(1)
            whole()
            peak = max(peak, workers(), key=sum)
        if p.poll() is None:
            log(f"{d}: out of time at {elapsed():.0f} s")
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        elif p.returncode:
            log(f"{d} {a:02d}-{b:02d}: the renderer ended with {p.returncode} at {elapsed():.0f} s; see log.txt. Memory: {memory()}")
            with open(said, errors="replace") as f:
                f.seek(start)
                died = "BrokenProcessPool" in f.read()
            if died and tries:          # one of its processes was killed: draw the rest with one fewer at a time
                tries, jobs = tries - 1, max(1, jobs - 1)
                runs.insert(0, [a, b])
        whole()
        if elapsed() >= deadline:
            break
    short = []
    for h in waiting:       # cut off, or with a frame that could not be drawn: what there is
        names = [n for n in hour_frames(h) if os.path.exists(os.path.join(folder, n))]
        if names:
            send(h, names)
        short.append(f"{h:02d} ({len(names)}/{60 // EVERY})")
    with open(said, "rb") as f:
        blobs.put(f"{day}/log.txt", f.read()[-200000:], "text/plain")
    log(f"{d}: {len(hours) - len(waiting)} of {len(hours)} hours whole in {elapsed() - t:.0f} s" + (f"; short: {', '.join(short)}" if short else "")
        + f"; the renderer's processes held up to {sum(peak)} MB {peak}")
    return not waiting


def memory():
    """The container's own count: its peak, now, and how often it ran out."""
    out = []
    for name in ("memory.peak", "memory.current", "memory.events"):
        try:
            with open("/sys/fs/cgroup/" + name) as f:
                s = f.read().split()
            out.append(f"{name[7:]} {int(s[0]) / 2**30:.1f} GiB" if len(s) == 1 else " ".join(s))
        except (OSError, ValueError):
            continue
    return ", ".join(out) or "unknown"


def main(blobs=None, now=None):
    blobs = blobs or azblob.Blobs(os.environ["BLOBS"], azblob.managed_identity())
    now = now or dt.datetime.now(dt.timezone.utc)
    usage = f"state/usage-{now:%Y-%m}.json"
    used = blobs.get_json(usage, {"seconds": 0})["seconds"]
    left = MONTH_MAX - used
    if left < 180:
        log(f"this month's free time is used up ({used:.0f} s of {MONTH_MAX}); nothing is drawn")
        return 3
    blobs.put_json(usage, {"seconds": used + min(RUN_MAX, left)})
    ok = True
    try:
        deadline = min(DRAW_MAX, left - 90)
        shore, events = os.path.join(WORK, "shore"), []
        data = blobs.get("shore/cache.tar")
        if data:
            unpack(data, shore)
        if data and shore_sync.ready(shore):
            events = shore_sync.cache_events(shore)
        else:
            shore = None
        weather = os.path.join(WORK, "weather")
        os.makedirs(weather, exist_ok=True)
        data = blobs.get("state/weather.tar")
        if data:
            unpack(data, weather)
        before = set(os.listdir(weather))
        asked = [dt.date.fromisoformat(s) for s in os.environ.get("DAYS", "").split(",") if s]
        near = {now.date() + dt.timedelta(days=n) for n in (-1, 0, 1)}      # the Mac's clock may be behind UTC
        manifests = {d: blobs.get_json(f"days/{d.isoformat()}/manifest.json") for d in near | set(asked)}
        work = todo(now, manifests, events, asked)
        record = shore_sync.day_record(events, None)
        log(f"to draw: {', '.join(f'{d} ({len(h)} h)' for d, h in work) or 'nothing'}; {len(events)} shore events; "
            f"{used:.0f} s used this month")
        for d, hours in work:
            if elapsed() >= deadline:
                log(f"{d}: no time left for it")
                ok = False
                break
            ok = draw(blobs, d, hours, manifests[d] or {"packs": {}}, record, shore, deadline) and ok
        names = sorted(os.listdir(weather))
        if set(names) != before:
            blobs.put("state/weather.tar", pack(weather, names))
    finally:
        blobs.put_json(usage, {"seconds": round(used + elapsed() + 20)})     # and the container's start and end
    log(f"done in {elapsed():.0f} s; memory: {memory()}")
    blobs.put("state/log.txt", "\n".join(SAID).encode(), "text/plain")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
