#!/usr/bin/env python3
"""The cloud render, both ends: what the job draws and sends (cloud/render_day.py, with a stub renderer) and
what the Mac fetches (tools/cloud.py), over a blob store on 127.0.0.1. Nothing leaves this machine.

usage: ./venv/bin/python -m unittest tests.test_cloud
"""
import datetime as dt
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in ("tools", "cloud"):
    sys.path.insert(0, os.path.join(ROOT, p))
import azblob  # noqa: E402
import cloud  # noqa: E402
import nightly  # noqa: E402
import render_day  # noqa: E402
import shore_sync  # noqa: E402

UTC = dt.timezone.utc
D = dt.date(2026, 12, 23)
JPEG = b"\xff\xd8 a frame \xff\xd9"
STUB = """import sys, time, os
out, a = sys.argv[1], sys.argv
lo, hi = map(int, a[a.index("--minutes") + 1].split("-"))
for m in range(lo, hi + 1, int(a[a.index("--every") + 1])):
    if os.environ.get("SKIP") == "%02d%02d" % (m // 60, m % 60): continue
    if os.environ.get("HANG") and m >= int(os.environ["HANG"]): time.sleep(60)
    if os.environ.get("DIE") and m >= int(os.environ["DIE"]) and int(a[a.index("--jobs") + 1]) > 3:
        sys.exit("concurrent.futures.process.BrokenProcessPool: A process in the process pool was terminated abruptly")
    open(os.path.join(out, "%02d%02d.jpg" % (m // 60, m % 60)), "wb").write(b"\\xff\\xd8 a frame \\xff\\xd9")
open(os.path.join(a[a.index("--cache") + 1], "open-meteo-new.json"), "w").write("{}")
"""


class Store(http.server.BaseHTTPRequestHandler):
    blobs, seen, fail = {}, [], 0

    def do_GET(self):
        cls = type(self)
        cls.seen.append(("GET", self.path))
        if cls.fail:
            cls.fail -= 1
            return self.answer(503)
        body = cls.blobs.get(self.path.lstrip("/"))
        self.answer(200 if body is not None else 404, body or b"")

    def do_PUT(self):
        type(self).blobs[self.path.lstrip("/")] = self.rfile.read(int(self.headers["Content-Length"]))
        assert self.headers["Authorization"] == "Bearer t" and self.headers["x-ms-blob-type"] == "BlockBlob"
        self.answer(201)

    def do_POST(self):
        type(self).seen.append(("POST", self.path))
        self.answer(202)

    def answer(self, status, body=b""):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lp-cloud-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        Store.blobs, Store.seen, Store.fail = {}, [], 0
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Store)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.url = "http://127.0.0.1:%d" % srv.server_port
        self.blobs = azblob.Blobs(self.url, lambda r: "t")
        sleep = mock.patch.object(azblob.time, "sleep", lambda s: None)
        sleep.start()
        self.addCleanup(sleep.stop)

    def json(self, name):
        return json.loads(Store.blobs[name])


class Job(Case):
    def run_job(self, now, env=None, **consts):
        stub = os.path.join(self.tmp, "stub.py")
        with open(stub, "w") as f:
            f.write(STUB)
        work = tempfile.mkdtemp(dir=self.tmp)
        with mock.patch.multiple(render_day, RENDERER=stub, WORK=work, T0=render_day.time.monotonic(), log=lambda *a: None, **consts), \
                mock.patch.object(render_day.time, "sleep", lambda s, w=threading.Event(): w.wait(0.02)), \
                mock.patch.dict(os.environ, env or {}):
            return render_day.main(self.blobs, now)

    def test_the_daily_run_draws_tomorrow_whole(self):
        self.assertEqual(self.run_job(dt.datetime(2026, 12, 22, 16, 1, tzinfo=UTC)), 0)
        packs = self.json("days/2026-12-23/manifest.json")["packs"]
        self.assertEqual(sorted(packs), ["%02d" % h for h in range(24)])
        self.assertTrue(all(p["frames"] == 30 for p in packs.values()))
        data = Store.blobs["days/2026-12-23/07.tar"]
        self.assertEqual(packs["07"]["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(tarfile.open(fileobj=io.BytesIO(data)).getnames(), ["07%02d.jpg" % m for m in range(0, 60, 2)])
        self.assertIn("state/weather.tar", Store.blobs, "the forecast is kept for the story")
        self.assertLess(self.json("state/usage-2026-12.json")["seconds"], 60)
        # again, with nothing changed: nothing is drawn
        before = dict(Store.blobs)
        self.assertEqual(self.run_job(dt.datetime(2026, 12, 22, 17, 0, tzinfo=UTC)), 0)
        self.assertEqual({k for k in before if before[k] != Store.blobs[k]} - {"state/usage-2026-12.json"}, set())

    def test_out_of_time_sends_what_there_is(self):
        rc = self.run_job(dt.datetime(2026, 12, 22, 16, 1, tzinfo=UTC), {"HANG": "130"}, DRAW_MAX=2)
        self.assertEqual(rc, 1)
        packs = self.json("days/2026-12-23/manifest.json")["packs"]
        self.assertEqual({h: p["frames"] for h, p in packs.items()}, {"00": 30, "01": 30, "02": 5})
        # and the run an hour later finishes the day, leaving what was whole alone
        first = Store.blobs["days/2026-12-23/00.tar"]
        self.assertEqual(self.run_job(dt.datetime(2026, 12, 22, 17, 1, tzinfo=UTC)), 0)
        packs = self.json("days/2026-12-23/manifest.json")["packs"]
        self.assertEqual([p["frames"] for p in packs.values()], [30] * 24)
        self.assertIs(Store.blobs["days/2026-12-23/00.tar"], first)

    def test_a_skipped_frame_does_not_hold_back_its_hour(self):
        self.assertEqual(self.run_job(dt.datetime(2026, 12, 22, 16, 1, tzinfo=UTC), {"SKIP": "0510"}), 1)
        packs = self.json("days/2026-12-23/manifest.json")["packs"]
        self.assertEqual((packs["05"]["frames"], packs["06"]["frames"], len(packs)), (29, 30, 24))

    def test_a_dead_worker_is_not_the_end_of_the_day(self):
        self.assertEqual(self.run_job(dt.datetime(2026, 12, 22, 16, 1, tzinfo=UTC), {"DIE": "510"}), 0)
        packs = self.json("days/2026-12-23/manifest.json")["packs"]
        self.assertEqual([p["frames"] for p in packs.values()], [30] * 24)
        self.assertIn(b"BrokenProcessPool", Store.blobs["days/2026-12-23/log.txt"])

    def test_the_free_time_is_never_passed(self):
        self.blobs.put_json("state/usage-2026-12.json", {"seconds": render_day.MONTH_MAX - 100})
        self.assertEqual(self.run_job(dt.datetime(2026, 12, 22, 16, 1, tzinfo=UTC)), 3)
        self.assertNotIn("days/2026-12-23/manifest.json", Store.blobs)
        self.assertEqual(self.json("state/usage-2026-12.json")["seconds"], render_day.MONTH_MAX - 100)
        # 4 vCPU and 8 GiB, against 180,000 vCPU-seconds and 360,000 GiB-seconds; and the template agrees
        self.assertLess(render_day.MONTH_MAX * 4, 180000)
        self.assertLess(render_day.MONTH_MAX * 8, 360000)
        self.assertLess(render_day.RUN_MAX * 31, render_day.MONTH_MAX)
        self.assertLess(render_day.DRAW_MAX, render_day.RUN_MAX - 60)
        with open(os.path.join(ROOT, "cloud", "main.bicep")) as f:
            src = f.read()
        self.assertIn("replicaTimeout: %d " % render_day.RUN_MAX, src)
        self.assertIn("cronExpression: '0 %d,%d * * *'" % (render_day.SCHEDULED, render_day.SCHEDULED + 1), src)
        self.assertIn("json('4.0')", src)
        self.assertIn("memory: '8Gi'", src)
        self.assertIn("parallelism: 1\n", src)
        self.assertIn("replicaRetryLimit: 0\n", src)

    def test_what_is_due(self):
        rec = shore_sync.EMPTY
        whole = {"packs": {"%02d" % h: {"record": rec, "frames": 30} for h in range(24)}}
        part = {"packs": {**whole["packs"], "08": {"record": rec, "frames": 11}}}
        today = D - dt.timedelta(days=1)
        at = lambda h: dt.datetime(2026, 12, 22, h, 5, tzinfo=UTC)
        self.assertEqual(render_day.todo(at(16), {today: None, D: None}, []), [(D, list(range(24)))])
        self.assertEqual(render_day.todo(at(9), {today: None, D: None}, []), [], "a shore run in the morning leaves tomorrow alone")
        self.assertEqual(render_day.todo(at(9), {today: None, D: None}, [], [today]), [(today, list(range(24)))])
        self.assertEqual(render_day.todo(at(17), {today: whole, D: whole}, []), [])
        self.assertEqual(render_day.todo(at(17), {today: part, D: part}, []), [(D, [8])], "an hour cut short is drawn whole")
        # something lands at 13:20 in Budapest today: today from 13:00 on, and all of tomorrow
        ev = [{"event": "add", "lands": "2026-12-22T12:20:00Z"}]
        with mock.patch.object(shore_sync, "ledger_sha256", lambda e: rec["sha256"]):
            self.assertEqual(render_day.todo(at(9), {today: whole, D: whole}, ev), [(today, list(range(13, 24))), (D, list(range(24)))])

    def test_both_ends_and_the_laptop_draw_the_same_frames(self):
        self.assertEqual((render_day.EVERY, render_day.FRAME), (nightly.EVERY, nightly.FRAME))


class Mac(Case):
    CFG = {"blobs": "", "job": "/subscriptions/s/jobs/j", "tenant": "t", "client": "c", "mode": "on"}

    def setUp(self):
        super().setUp()
        self.days = os.path.join(self.tmp, "days")
        self.lines = []
        self.mac = cloud.Cloud(self.tmp, lambda *a: self.lines.append(" ".join(map(str, a))), dict(self.CFG, blobs=self.url), lambda r: "t")

    def put(self, d, hours, names=None, body=JPEG):
        man = self.blobs.get_json(f"days/{d}/manifest.json", {"packs": {}})
        for h in hours:
            b = io.BytesIO()
            files = names or [f"{h:02d}{m:02d}.jpg" for m in range(0, 60, 2)]
            with tarfile.open(fileobj=b, mode="w") as t:
                for n in files:
                    i = tarfile.TarInfo(n)
                    i.size = len(body)
                    t.addfile(i, io.BytesIO(body))
            data = b.getvalue()
            self.blobs.put(f"days/{d}/{h:02d}.tar", data)
            man["packs"][f"{h:02d}"] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "frames": len(files), "record": {}}
        self.blobs.put_json(f"days/{d}/manifest.json", man)

    def test_fetches_once_nearest_first_and_again_when_drawn_again(self):
        today = D - dt.timedelta(days=1)
        self.put(today, range(24))
        self.put(D, range(24))
        now = dt.datetime(2026, 12, 22, 14, 30)
        self.mac.fetch(self.days, now)
        tars = [p for _, p in Store.seen if p.endswith(".tar")]
        self.assertEqual((tars[0], tars[10], tars[34], len(tars)),
                         ("/days/2026-12-22/14.tar", "/days/2026-12-23/00.tar", "/days/2026-12-22/00.tar", 48))
        self.assertEqual(len([f for f in os.listdir(os.path.join(self.days, "2026-12-23")) if f.endswith(".jpg")]), 720)
        Store.seen.clear()
        self.mac.fetch(self.days, now)
        self.assertEqual(len(Store.seen), 2, "only the manifests")
        self.put(D, [18], body=b"\xff\xd8 with a flag \xff\xd9")
        self.mac.fetch(self.days, now)
        with open(os.path.join(self.days, "2026-12-23", "1802.jpg"), "rb") as f:
            self.assertIn(b"flag", f.read())

    def test_refuses_what_is_not_a_frame(self):
        now = dt.datetime(2026, 12, 22, 14, 30)
        for names, body in ((["../../evil.jpg"], JPEG), (["1900.jpg"], JPEG), (["1800.jpg"], b"\xff\xd8 cut off")):
            Store.blobs.clear()
            self.put(D, [18], names, body)
            with self.assertRaises(ValueError):
                self.mac.fetch(self.days, now)
        self.assertEqual([f for _, _, fs in os.walk(self.tmp) for f in fs if f.endswith(".jpg")], [])
        # a pack that is not the one the manifest names is left for the next run
        Store.blobs.clear()
        self.put(D, [18])
        Store.blobs["days/2026-12-23/18.tar"] += b"x"
        self.mac.fetch(self.days, now)
        self.assertFalse(os.path.exists(os.path.join(self.days, "2026-12-23", "1800.jpg")))

    def test_a_busy_server_is_tried_again_and_no_network_is_an_error(self):
        self.put(D, [0])
        Store.fail = 2
        self.assertIsNotNone(self.blobs.get("days/2026-12-23/00.tar"))
        with self.assertRaises(azblob.AzureError) as e:
            azblob.Blobs("http://127.0.0.1:9", lambda r: "t").get("days/x")
        self.assertEqual(e.exception.status, 0)

    def test_a_missed_day_is_said_once_and_only_when_due(self):
        with mock.patch.object(cloud.listener, "notify") as n:
            self.assertFalse(self.mac.missed(dt.datetime(2026, 12, 22, 17, 59, tzinfo=UTC), D, None))
            self.assertFalse(self.mac.missed(dt.datetime(2026, 12, 22, 18, 1, tzinfo=UTC), D, {"packs": {}}))
            self.assertTrue(self.mac.missed(dt.datetime(2026, 12, 22, 18, 1, tzinfo=UTC), D, None))
            self.assertFalse(self.mac.missed(dt.datetime(2026, 12, 22, 18, 16, tzinfo=UTC), D, None))
            self.assertEqual(n.call_count, 1)

    def test_a_fetch_that_keeps_failing_is_said_once_a_day(self):
        """A key that has run out must not just leave an old day on the screen; a Mac that has only just
        woken without its network says nothing."""
        days, at = os.path.join(self.tmp, "days"), lambda h, m: dt.datetime(2026, 12, 23, h, m)
        failing = lambda now: nightly.from_cloud(days, now)
        with mock.patch.object(cloud.listener, "notify") as n, mock.patch.object(nightly.shore_sync, "HOME", self.tmp), \
                mock.patch.object(nightly.cloud, "Cloud", lambda home, log: self.mac), mock.patch.object(nightly, "shore_on", lambda: False), \
                mock.patch.object(nightly, "room", lambda d: True), mock.patch.object(nightly, "log", lambda *a: None):
            with mock.patch.object(self.mac, "fetch", side_effect=OSError("AADSTS7000222: the secret has expired")):
                for h, m in ((9, 0), (9, 15), (9, 59)):
                    failing(at(h, m))
                self.assertEqual(n.call_count, 0)
                failing(at(10, 0))
                failing(at(10, 15))
                self.assertEqual(n.call_count, 1)
                os.makedirs(os.path.join(days, "2026-12-23"), exist_ok=True)
            with mock.patch.object(self.mac, "fetch", return_value={D + dt.timedelta(days=1): {"packs": {}}}):
                failing(at(11, 0))
            self.assertIsNone(self.mac.state()["failing"])

    def test_the_shore_is_sent_when_it_changes_and_starts_a_run(self):
        cache = shore_sync.cache_dir(self.tmp)
        ref = os.path.join(cache, "reference", "r3")
        os.makedirs(os.path.join(cache, "objects"))
        os.makedirs(ref)
        for p in ("ledger.json", "objects/a.json", "objects/unknown.json", "reference/r3/palette.json"):
            with open(os.path.join(cache, p), "w") as f:
                f.write("{}")
        events = [{"event": "add", "id": "a"}]
        with mock.patch.multiple(cloud.shore_sync, ready=lambda c: True, cache_events=lambda c: list(events), reference_dir=lambda c: ref), \
                mock.patch.object(azblob, "ARM", self.url), mock.patch.object(azblob.start_job, "__defaults__", (self.url,)):
            self.assertTrue(self.mac.send_shore())
            self.assertFalse(self.mac.send_shore(), "unchanged")
            events.append({"event": "sea", "at": "2026-12-22T00:00:00Z"})
            self.assertTrue(self.mac.send_shore())
        self.assertEqual([p for m, p in Store.seen if m == "POST"], ["/subscriptions/s/jobs/j/start?api-version=2024-03-01"] * 2)
        out = os.path.join(self.tmp, "there")
        render_day.unpack(Store.blobs["shore/cache.tar"], out)
        self.assertEqual(sorted(os.path.relpath(os.path.join(b, f), out) for b, _, fs in os.walk(out) for f in fs),
                         ["ledger.json", "objects/a.json", "reference/r3/palette.json"])

    def test_not_set_up_means_no_cloud(self):
        self.assertIsNone(cloud.config(self.tmp))
        with open(os.path.join(self.tmp, "cloud.json"), "w") as f:
            json.dump({"blobs": "x"}, f)
        with self.assertRaises(ValueError):
            cloud.config(self.tmp)

    def test_no_secret_is_ever_printed(self):
        for name in ("azblob.py", "cloud.py"):
            with open(os.path.join(ROOT, "tools", name)) as f:
                src = f.read()
            self.assertIsNone(re.search(r"(print|log)\([^)]*(secret|token|stdout)", src), name)


if __name__ == "__main__":
    unittest.main()
