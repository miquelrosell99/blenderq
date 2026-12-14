# blenderq — batch render queue for Blender, in your terminal

blenderq discovers the shot files of a Blender project folder, queues one job
per scene, renders each in a crash-isolated subprocess and shows a live task
list with progress bars, per-frame ETA and job controls — without leaving
the terminal.

It renders with **your files' own settings** (engine, output path, GPU
device): it never rewrites the `.blend` on disk. Optional overrides are
applied in-memory for that run only.

## Install

```bash
pipx install blenderq          # recommended
# or
pip install blenderq
# or from a clone
pipx install .
```

Requirements: `python >= 3.9` and `blender` on `PATH` (any recent build).

## Quick start

```bash
blenderq --folder "26112400 - Slim PME Video"          # every shot in the folder
blenderq --folder . --scenes 010,030                   # only these scenes
blenderq --folder . --frames 1-10 --samples 16 --res 25   # quick burst
blenderq --folder . --pattern '0*.blend' --plain       # CI-friendly output
blenderq --folder . --dry-run                          # list jobs, render nothing
```

Interactive keys (TTY mode):

| Key | Action |
|---|---|
| `q` / `Esc` | finish current job, then quit |
| `s` | skip current job |
| `p` | pause / resume the queue |

## What it does

- **Discovery** — every `*.blend` at the project root is one job
  (`assets.blend` and `*_autosave.blend` are skipped), named by
  its file stem (the `NNN.blend` shot convention). Multi-scene files render
  their active scene per job.
- **Crash isolation** — each job runs in its own `blender -b` subprocess;
  a crash costs one job, not the queue.
- **Progress** — parses the worker's render log line by line (`Fra:` /
  `Saved:` markers), so the bar, the frame count and the ETA are real.
- **Render modes** (`--engine cycles|eevee|workbench|viewport`) force the
  mode for this run only. `viewport` is the OpenGL *View → Viewport Render
  Animation* (solid shading, studio light, cavity, **DOF on**, flat 0.05 grey
  background — the house carbón) running on a
  virtual display (`xvfb-run`, full GUI session headless) — the fastest
  preview path; `workbench` is the Workbench render engine with the same
  clay shading. Omit `--engine` to keep each file's own engine.
- **Overrides** (`--samples N`, `--res PCT`, `--frames A-B`, `--no-mb`)
  are passed to an in-subprocess worker that patches the scene after load
  and before rendering. The file on disk is untouched.
- **Logs** — per-job logs at `<folder>/output/_render_logs/<scene>.log`.
- **Exit codes** — `0` all jobs done, `1` one or more failed/skipped,
  `2` usage error.

Output goes wherever the scene's own output path points
(`//output/{scene_name}/####` by default); blenderq never redirects it.

## Flags

Run `blenderq --help` for the full list. Highlights:

```
--folder PATH     project folder to scan (required)
--scenes LIST     comma-separated job filter
--pattern GLOB    filename filter, e.g. '0*.blend'
--samples N       Cycles samples for this run
--res PCT         resolution percentage for this run
--frames A-B      frame range for this run
--engine NAME     render engine for this run
--no-mb           disable motion blur for this run
--dry-run         print the job list and exit
--plain           no curses UI (logs/CI)
--version         print version
```

## How a job runs

```
blender -b <shot>.blend -S <scene> \
      --python <worker.py> -a -- samples=64 res=50 ...
```

The worker enables the Cycles add-on, applies the overrides to every scene,
prints `BLENDERQ_RANGE <start> <end>` so the UI learns the real frame count,
and returns; Blender then renders the animation exactly as configured in the
file — including your user preferences (Cycles compute device/GPU).

## License

AGPL-3.0-or-later. See [LICENSE](LICENSE).

blenderq only spawns Blender as a subprocess; it contains no Blender code
and is not affiliated with the Blender Foundation.
