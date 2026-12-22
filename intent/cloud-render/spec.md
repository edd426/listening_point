# Spec: the render in the cloud

1. **A job** (`cloud/`, Azure Container Apps, North Europe, `rg-listening-point`) draws tomorrow at 16:00 UTC
   on 4 cores and 8 GiB, and sends each hour as a pack as soon as it is whole. "Tomorrow" is the UTC date's; it
   is there before midnight in any time zone from UTC-12 to UTC+7.
   A second start at 17:00 finishes what the first could not, and ends in seconds when nothing is missing.
   A renderer process that dies is not the end of the day: the missing frames are drawn with one process fewer.
   (The first two full runs lost one when finished frames, kept alive by reference cycles, filled the 8 GiB;
   `listening_point.let_go` frees them at once.) The run's log, with the memory it held, is in `state/log.txt`.
2. **It stays inside the free grant** (180,000 vCPU-seconds, 360,000 GiB-seconds a month per subscription).
   Three stops: it stops drawing at 20.5 minutes and sends what it has; Azure kills it at 22; and a month's
   runs stop at 43,000 seconds (172,000 vCPU-seconds), counted in storage. Nothing else in the subscription
   uses Container Apps; if something ever does, lower `MONTH_MAX`.
3. **No key in the cloud.** The job reads and writes storage with its own identity. The storage account refuses
   keys. The container is a stock Python image; our program is loaded into it from the same private storage.
4. **The Mac** (`tools/cloud.py`, run by `nightly.py` every 15 minutes) fetches packs it does not hold, the hours
   to come first, and checks each against its sha256 before a frame is replaced. It signs in as an app
   registration that may read `days`, write `shore` and start the job; its secret is in the login Keychain.
5. **The shore** is still checked on the Mac (`shore_sync.py`). When it changes, the checked copy is sent and one
   run started, which draws again the hours from the change's first moment.
6. **The story's memory.** `story.py` reads the forecasts of the days before from the weather cache, so the cache
   lives in storage (`state/weather.tar`), seeded once from the Mac's.
7. **A missed day** is not drawn on the Mac. The helper shows the newest earlier day, with one notification.
8. **Without `cloud.json`** everything is as before: the Mac renders. That is what anyone else who installs this gets,
   and the way back: `"mode": "beside"` or no file.
9. **The hillside's brushwork is drawn once** in each process and lit afresh at every keyframe (`land.hill_strokes`):
   it was three quarters of a keyframe's time in the cloud. Not a pixel differs (`tests/test_hillside.py`).
10. **One font everywhere.** The tower's clock and lintel are drawn in Gelasio (SIL OFL, bundled), not the system's
   Georgia, so a frame is the same wherever it is drawn. A change of look: Evan's go first.

Not chosen: GitHub Actions (its schedule starts hours late, the repository is public and the shore is not, and its
terms are for building the software, not for running it).
