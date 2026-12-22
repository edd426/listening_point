# Spec: catch renderer crashes before the render job does

## Concerns

- **The sweep finds a crash only by chance.** Ten random dates a night is about 3,650 a year out of
  a six-year window; the contrail crash needed one forecast and one minute. The live pass (today and
  tomorrow on the hour, with the forecast) is the part aimed at that case, and it sees 48 of 2,880
  minutes. This lowers the odds of a surprise; it does not remove them.
- **CI is not the Mac.** A crash that needs this Mac's shore cache or its memory pressure will not
  show.
- **macOS for the tests; Linux for the nightly sweep (2026-12-15).** The renderer loads the system's
  Georgia for the tower's clock and lintel, so on Linux it stops with "cannot open resource" (found
  by the first CI run). The tests and one sweep run on GitHub's macOS runners. GitHub often has none
  to give, so the nightly sweep runs on Linux, where the workflow links DejaVu Serif at Georgia's
  path. The renderer is unchanged and the wallpaper's pixels are too; only the sweep's small frames
  carry other letters on the tower. (Since 2026-12-22 the renderer brings its own font, Gelasio, for
  where Georgia is missing, and the workflow links nothing.)
- **The nightly sweep is not on the Mac's Python build.** It is CPython 3.9 from setup-python on
  x86-64 Linux with the same pinned numpy, scipy and Pillow, not the Command Line Tools' arm64
  Python. A crash that needs the Mac's build would show only in the macOS sweep, on a push.
- **Cross-machine pixels.** The tests that compare bytes compare two runs on one machine; nothing
  here claims a runner's frame has the same bytes as the Mac's.

## Requirements

1. `renderer.yml`, on push, pull request and by hand: `python -m unittest discover -s tests`, then
   the script tests (`test_astro.py`, `test_weather.py`, `test_shore_reference.py`,
   `test_shore_render.py`), on macOS with `/usr/bin/python3` (3.9, the Mac's).
2. `tests/sweep.py`: N random dates (seeded; the seed defaults to the date and is printed), made-up
   weather, per date four scattered minutes and a run of six across a keyframe, at a fifth of full
   size, one renderer process a command. `--live`: today and tomorrow on the hour with the live
   forecast. A failed command prints the renderer's last lines and a command that repeats it. Exit
   code: the number of failed commands.
3. `renderer.yml` runs both sweeps on push, pull request, by hand and every night (03:17 UTC). The
   nightly run skips the unit tests.
   **A sweep no runner took is tried once more (2026-12-04).** GitHub had no macOS runner on
   2026-11-30 and 2026-12-04: the job failed after 15 minutes without running a step. `sweep` now
   reports `started` and `passed`; `sweep-retry` runs only when `sweep` never started; `verdict`
   (Linux) makes the run red unless one of the two passed. A sweep that started and failed is not
   tried again, so a real crash is never retried away. `sweep` itself is `continue-on-error`, so
   it can show red in a green run: `verdict` is the job to read. Checked on a throwaway branch
   with stand-in steps: a first sweep that died before starting gave retry, green run; one that
   started and failed gave no retry, red run. Not checked: a real missing runner (it cannot be
   made to happen), so whether GitHub lets `continue-on-error` cover that failure is assumed.
   **The assumption was wrong (2026-12-15).** On 2026-12-10 no runner took `sweep`, `sweep-retry`
   passed, `verdict` was green and the run was still red: `continue-on-error` does not cover a job
   GitHub cancels for want of a runner. On 12-09 and 12-14 neither try got a runner. So a red run
   whose `verdict` is green means GitHub had no runner; run it again (`gh run rerun <id>`).
   **The nightly run is the Linux sweep alone (2026-12-15).** `sweep-linux` (Ubuntu 24.04, the last
   with Python 3.9 from setup-python) runs both
   sweeps on every event. On the nightly event the macOS jobs (`sweep`, `sweep-retry`, `verdict`)
   are skipped, so a night with no macOS runner cannot make the run red. Checked: the branch's
   push run, `sweep-linux` 20 of 20 and 2 of 2 on Python 3.9.25. Not checked until a night has
   passed: the nightly event itself (the skips are the same `if` the `tests` job has had since
   2026-11-15).
4. `requirements.txt` pins the versions both venvs on the Mac hold today: numpy 2.0.2, scipy 1.13.1,
   Pillow 11.3.0 (all have wheels for Python 3.9 to 3.12).

## Proof

- The workflow's run on GitHub is green (`gh run watch`).
- `tests/sweep.py --dates 3` passes locally; with a crash planted in the renderer it fails, prints
  the traceback and the command, and that command fails the same way.
