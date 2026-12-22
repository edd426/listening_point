#!/usr/bin/env python3
"""Fetch the frames the cloud has drawn (cloud/render_day.py), and send it the shore they are drawn with.

tools/nightly.py uses this instead of rendering once `cloud.json` says so. Standard library only.

- Frames. Each day has a manifest naming its packs, an hour of frames each. A pack is fetched when its
  sha256 is not the one the day's folder already holds, so a pack drawn again is fetched again and an
  interrupted fetch goes on where it stopped. The hours still to come go first, then tomorrow, then the
  hours gone by (the hourly wallpaper wants them, and a missed day falls back on them).
- The shore. This Mac checks it (shore_sync.py); when it has changed, the checked copy is sent and one run
  of the job is started, which draws again what the change shows in. The cloud holds no key to anything.
- A day the cloud missed is not drawn here: the helper goes on showing the newest earlier day, and one
  notification says so.

usage: cloud.py [--root DIR] [--home DIR] fetch | send-shore [--force] | status

cloud.json, in ~/Library/Application Support/The Listening Point (not in git):
  {"blobs": "https://….blob.core.windows.net", "job": "/subscriptions/…/jobs/…", "tenant": "…",
   "client": "…", "mode": "on"}          mode "beside": fetch into ROOT/cloud-days and go on rendering here
The app registration's secret is in the login Keychain (service listening-point-azure, account = client).
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azblob  # noqa: E402
import listener  # noqa: E402  (atomic writes, the notification)
import shore_sync  # noqa: E402

SERVICE = "listening-point-azure"
FRAME = re.compile(r"([01][0-9]|2[0-3])[0-5][0-9]\.jpg")
HOUR = re.compile(r"[01][0-9]|2[0-3]")
PACK_MAX = 100e6
DUE = 18        # tomorrow is drawn at 16:00 UTC; by this UTC hour it should be there


def config(home=shore_sync.HOME):
    """cloud.json, or None where the cloud is not set up."""
    try:
        with open(os.path.join(home, "cloud.json")) as f:
            c = json.load(f)
    except FileNotFoundError:
        return None
    missing = {"blobs", "job", "tenant", "client"} - set(c)
    if missing or c.get("mode", "on") not in ("on", "beside"):
        raise ValueError(f"cloud.json: missing {sorted(missing)} or a mode that is not on or beside")
    return dict(c, mode=c.get("mode", "on"))


def secret(client):
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-a", client, "-w"],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
    if r.returncode or not r.stdout.strip():
        raise azblob.AzureError(0, "no key for the cloud in the Keychain")
    return r.stdout.strip()


class Cloud:
    def __init__(self, home=shore_sync.HOME, log=print, cfg=None, tokens=None):
        self.home, self.log = home, log
        self.cfg = cfg or config(home)
        self.tokens = tokens or azblob.client_secret(self.cfg["tenant"], self.cfg["client"], lambda: secret(self.cfg["client"]))
        self.blobs = azblob.Blobs(self.cfg["blobs"], self.tokens)
        self.state_path = os.path.join(home, "cloud-state.json")

    def state(self):
        return listener.read_json(self.state_path, {}) or {}

    def note(self, **changes):
        listener.write_json(self.state_path, dict(self.state(), **changes))

    # ------------------------------------------------------------- frames --
    def fetch(self, days, now):
        """Bring the frames of today and tomorrow into DAYS/YYYY-MM-DD. now: the local time."""
        today, tomorrow = now.date(), now.date() + dt.timedelta(days=1)
        found = {d: self.blobs.get_json(f"days/{d.isoformat()}/manifest.json") for d in (today, tomorrow)}
        jobs = [(d, h) for d in (today, tomorrow) for h in range(24)]
        jobs.sort(key=lambda j: (j[0] == today and j[1] < now.hour, j))     # what is over comes last
        got = 0
        for d, h in jobs:
            p = ((found[d] or {}).get("packs") or {}).get(f"{h:02d}")
            if p and self.fetch_pack(days, d, h, p):
                got += 1
        if got:
            self.log(f"cloud: {got} hours of frames fetched")
        return found

    def fetch_pack(self, days, d, h, p):
        folder = os.path.join(days, d.isoformat())
        path = os.path.join(folder, "cloud.json")
        have = listener.read_json(path, {}) or {}
        if have.get(f"{h:02d}") == p["sha256"]:
            return False
        if not 0 < p["bytes"] <= PACK_MAX:
            raise ValueError(f"cloud: {d} {h:02d} says it is {p['bytes']} bytes")
        data = self.blobs.get(f"days/{d.isoformat()}/{h:02d}.tar")
        if data is None or hashlib.sha256(data).hexdigest() != p["sha256"]:
            return False        # drawn again between the manifest and the pack: the next run sees both
        os.makedirs(folder, exist_ok=True)
        names = set()
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            for m in t.getmembers():
                if not (m.isfile() and FRAME.fullmatch(m.name) and m.name[:2] == f"{h:02d}"):
                    raise ValueError(f"cloud: {d} {h:02d} holds {m.name!r}")
                body = t.extractfile(m).read()
                if body[:2] != b"\xff\xd8" or body[-2:] != b"\xff\xd9":
                    raise ValueError(f"cloud: {d} {m.name} is not a whole JPEG")
                tmp = os.path.join(folder, "." + m.name + ".part")
                with open(tmp, "wb") as f:
                    f.write(body)
                os.replace(tmp, os.path.join(folder, m.name))
                names.add(m.name)
        if len(names) != p["frames"]:
            raise ValueError(f"cloud: {d} {h:02d} holds {len(names)} frames, not {p['frames']}")
        listener.write_json(path, dict(have, **{f"{h:02d}": p["sha256"]}))
        return True

    def missed(self, now_utc, tomorrow, manifest):
        """Say once that tomorrow is not there, when it should be. tomorrow: the Mac's own date."""
        due = dt.datetime.combine(tomorrow - dt.timedelta(days=1), dt.time(DUE), dt.timezone.utc)
        if manifest is not None or now_utc < due or self.state().get("missed") == tomorrow.isoformat():
            return False
        self.log(f"cloud: {tomorrow} has not been drawn")
        listener.notify("The cloud has not drawn tomorrow. The wallpaper will show an earlier day until it does.")
        self.note(missed=tomorrow.isoformat())
        return True

    def broken(self, now, showing_old):
        """The fetch failed (no network, or a key that has run out). When it has for an hour, and none of
        today's frames are here, say so, once a day."""
        st, today = self.state(), now.date()
        if not st.get("failing"):
            self.note(failing=now.isoformat())
            return False
        since = dt.datetime.fromisoformat(st["failing"])
        if not showing_old or now - since < dt.timedelta(hours=1) or st.get("broken") == today.isoformat():
            return False
        listener.notify("The wallpaper could not fetch today's pictures and is showing an earlier day. "
                        "If this Mac is online, its cloud key may need renewing: see STATUS.md.")
        self.note(broken=today.isoformat())
        return True

    # ---------------------------------------------------------- the shore --
    def send_shore(self, force=False):
        """Send the checked shore when it has changed, and start a run to draw what the change shows in."""
        cache = shore_sync.cache_dir(self.home)
        if not shore_sync.ready(cache):
            return False
        events = shore_sync.cache_events(cache)
        ref = shore_sync.reference_dir(cache)
        now = f"{shore_sync.ledger_sha256(events)} {os.path.basename(ref)}"
        if self.state().get("shore") == now and not force:
            return False
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w:gz") as t:
            t.add(os.path.join(cache, "ledger.json"), "ledger.json")
            for ev in events:
                if ev["event"] == "add":
                    t.add(os.path.join(cache, "objects", ev["id"] + ".json"), f"objects/{ev['id']}.json")
            t.add(ref, "reference/" + os.path.basename(ref))
        self.blobs.put("shore/cache.tar", b.getvalue())
        self.log(f"cloud: sent the shore ({len(events)} events)")
        azblob.start_job(self.cfg["job"], self.tokens)
        self.log("cloud: started a run to draw what changed")
        self.note(shore=now)
        return True


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cloud.py")
    ap.add_argument("--root", default=os.path.expanduser("~/Pictures/Wallpapers/The Listening Point"))
    ap.add_argument("--home", default=shore_sync.HOME)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("cmd", choices=("fetch", "send-shore", "status"))
    a = ap.parse_args(argv)
    c = Cloud(a.home)
    if a.cmd == "send-shore":
        print("sent" if c.send_shore(a.force) else "nothing new")
    elif a.cmd == "fetch":
        c.fetch(os.path.join(a.root, "days" if c.cfg["mode"] == "on" else "cloud-days"), dt.datetime.now())
    else:
        for d in (dt.date.today(), dt.date.today() + dt.timedelta(days=1)):
            m = c.blobs.get_json(f"days/{d}/manifest.json")
            packs = (m or {}).get("packs", {})
            print(f"{d}: {len(packs)} hours, {sum(p['frames'] for p in packs.values())} frames, "
                  f"{sum(p['bytes'] for p in packs.values()) / 1e6:.0f} MB")
        print(json.dumps(c.state(), sort_keys=True))


if __name__ == "__main__":
    main()
