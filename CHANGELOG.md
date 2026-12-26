# Changelog

## 1.3.0 — 2026-12-25

- Blender Studio layout discovery: also scans `project_files/pro/shots/**/*.blend`
  and maps `NNN-anim.blend` to Blender scene `NNN` for `-S`. Duplicate shot numbers
  across sequences are labelled `<sequence>/<scene>` (log file
  `<sequence>__<scene>.log`). Jobs sort by scene name then label; job logs flush
  every line so they can be tailed live. `--scenes` matches scene names or stems
  and trims whitespace.
- `--logdir PATH` chooses the per-job log directory (default remains
  `<folder>/output/_render_logs`); `--summary PATH` chooses the JSON summary file.
- Output overrides in memory only: `--out-template` (`{scene}`, `{scene_name}`,
  `{label}`, `{sequence}`) with `--sequence`, `--format PNG|OPEN_EXR`, `--exposure`
  and `--film-transparent` / `--no-film-transparent`. Defaults remain each scene's
  own engine, output path, format and transparency.
- Optional viewport shading overrides (`--viewport-shading studio|solid-material`,
  `--no-dof`): omitted means the scene's own viewport shading is left untouched.
  `--hide-shadow-catchers` independently hides shadow-catcher objects in memory
  (`hide_render`, `hide_viewport`, `hide_set`) in any render mode.
- Job verification: `done` requires all expected files on disk (>100 bytes), fresh
  `mtime` on frames rendered in this run, and matching rendered frame count.
  Failures carry a human-readable `job.error` shown in `--plain` output and summary.
- Optional `--require-text-free` preflight fails jobs with 3D `FONT` objects or
  Geometry Nodes String-to-Curves nodes before rendering (matches Blender 5.4
  `GeometryNodeStringToCurves` and legacy `FunctionNodeStringToCurves`).
- Frame specs & resume: `--frames` accepts mixed specs (`1-10,20-30`, `5,10`);
  `--skip-existing` skips existing non-empty target frames and still verifies them.
- Per-job `--timeout SECONDS` kills the whole process group on timeout, marks the
  job failed and continues the queue. Subprocess stdout read via queue+reader thread
  so silent hangs still trigger timeout and skip checks.
- Atomic JSON summary written before start, after every job and at exit with
  per-job status/timing/error and aggregate counts (`complete` and `ok` flags).
- Worker invocation uses `--python-exit-code 1` and renders frames in the worker
  loop (no `-a`) for explicit per-frame paths and non-contiguous frame support.
  Temp worker files named `blenderq-worker-<pid>-*.py` with stale cleanup from dead
  PIDs; Ctrl+C kills active job process groups.

## 1.1.0 — 2026-12-14

- `--engine cycles|eevee|workbench|viewport`: force a render mode per run.
  `viewport` runs the OpenGL Viewport Render (View menu) headless via
  xvfb-run with DOF enabled — the preferred fast-preview path; `workbench`
  uses the Workbench render engine with clay shading (studio light +
  cavity). GPU rendering preserved (no `--factory-startup`; user prefs
  supply the compute device).

## 1.0.0 — 2026-12-13

First public release.

- Discovery of project-root `*.blend` shots (one job per file/scene),
  with `assets.blend` / `*_autosave.blend` exclusions.
- Interactive curses task list: per-frame progress bars, ETA, keys
  `q` (finish current, then quit) / `s` (skip) / `p` (pause).
- `--plain` mode for logs and CI; `--dry-run` job listing.
- In-memory overrides for the run only: `--samples`, `--res`,
  `--frames A-B`, `--engine`, `--no-mb`. Files on disk untouched.
- Per-job logs at `<folder>/output/_render_logs/<scene>.log`.
- Exit codes: 0 all done, 1 some failed/skipped, 2 usage error.
