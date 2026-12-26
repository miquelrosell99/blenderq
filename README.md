# blenderq — batch render queue for Blender, in your terminal

blenderq discovers the shot files of a Blender project folder (including Blender
Studio `project_files/pro/shots/` trees), queues one job per scene, renders each
in a crash-isolated subprocess and shows a live task list with progress bars,
per-frame ETA and job controls — without leaving the terminal.

It never rewrites the `.blend` on disk. Overrides (output folder, format,
exposure, samples, frame range, engine, transparency) are applied **in memory**
inside each job's subprocess.

## Install

```bash
pipx install blenderq          # from PyPI
pipx install --force .         # from a local clone (development)
```

Requirements: `python >= 3.9` and `blender` on `PATH` (any recent build; tested on 5.4).

## Quick start

```bash
blenderq --folder "my_project" --dry-run                 # list jobs, render nothing
blenderq --folder . --scenes 010,030 --dry-run            # only these scenes

# Force Cycles (or omit --engine to render each scene's own engine):
blenderq --folder "my_project" --engine cycles \
  --plain --logdir /tmp/bq-logs

# Viewport preview into a custom folder with Solid + material color shading:
blenderq --folder . --engine viewport --scenes 010,070 \
  --out-template "previews/{scene}" \
  --viewport-shading solid-material --logdir /tmp/bq-preview-logs
```

Interactive keys (TTY mode without `--plain`):

| Key | Action |
|---|---|
| `q` / `Esc` | finish current job, then quit |
| `s` | skip current job (kills its subprocess group) |
| `p` | pause / resume the queue |

## What it does

- **Discovery** — root `*.blend` plus Studio `project_files/pro/shots/**/*.blend`
  (`assets.blend`, `*_autosave.blend`, `_*.blend` and `.blend1` skipped). `NNN-anim.blend`
  maps to Blender scene `NNN` for `-S`. Labels are the scene names, disambiguated as
  `<sequence>/<scene>` if duplicate shot numbers appear across sequences; jobs run
  sorted by scene name then label. `--scenes` matches scene names or file stems.
- **Crash isolation** — each job runs in its own `blender` subprocess in a new session
  (`start_new_session=True`); a crash costs one job, not the queue. Failed jobs do
  **not** stop the queue: remaining jobs still run and the exit code reflects failures.
- **Engine per scene by default, free overrides** — omit `--engine` and each job renders
  with the scene's own `render.engine` unchanged. `--engine cycles|eevee|workbench|viewport`
  forces that engine/mode in memory only, with no tool-level engine gate. Any project policy
  (such as when Cycles deliverables may be ordered) belongs to the caller, not the renderer.
- **Language-neutral preflight (`--require-text-free`)** — fails a job before rendering
  if its scene contains `FONT` objects or Geometry Nodes `String to Curves` text nodes
  (recursive group-node walk included).
- **GPU user preferences** — `blender` is invoked **without `--factory-startup`** so
  Cycles keeps your configured compute device (OPTIX/CUDA). With `--factory-startup`,
  Cycles resets `compute_device_type` to `NONE` and silently falls back to CPU.
  Always pass `--python-exit-code 1` so worker exceptions abort the job with non-zero exit.
- **Frame control & resume** — `--frames` accepts ranges and lists (`1-10,20-30`,
  `5,10,20`); default is each scene's `frame_start..frame_end`. `--skip-existing`
  skips target frames that already exist and are non-empty (>100 bytes).
  `--timeout SECONDS` kills the whole process group of an overrunning job, marks it
  failed and continues the queue (default: no timeout).
- **Render modes & viewport shading** — `--engine cycles|eevee|workbench|viewport`
  forces the mode in memory (omit to use the scene's own engine and settings).
  `viewport` runs `bpy.ops.render.opengl` in a GUI Blender under `xvfb-run -a`.
  Viewport shading and transparency are left as saved in the scene unless you pass
  `--viewport-shading`, `--film-transparent` / `--no-film-transparent` or `--no-dof`:
  - `--viewport-shading studio`: sets studio light, cavity and DOF on Solid shading
    (only affects Solid shading blocks; other shading types untouched).
  - `--viewport-shading solid-material`: `SOLID` + `color_type='MATERIAL'` reading
    material `diffuse_color` with scene lights/world off, overlays hidden, camera view.
  `--hide-shadow-catchers` (any mode) hides objects with `is_shadow_catcher` in memory
  (`hide_render`, `hide_viewport`, `hide_set`). `blenderq` never uses EEVEE implicitly;
  `--engine eevee` runs only when you explicitly pass it. Keep Viewport OpenGL serial
  on hosts that cannot tolerate concurrent OpenGL contexts (`blenderq` runs jobs one at a time).
- **Output paths & format** — by default each frame renders to the scene's own
  `render.filepath` / `image_settings` (`cur.render.frame_path(frame=f)`). With
  `--out-template` you redirect output per job (`{scene}`, `{scene_name}`, `{label}`,
  `{sequence}` supported; relative paths resolve against `--folder`). `--format PNG|OPEN_EXR`,
  `--film-transparent` / `--no-film-transparent`, `--exposure`, `--samples`, `--res` and
  `--no-mb` override scene settings in memory only.
- **Verification of completed jobs** — a job is `done` only when Blender exits `0`, all
  expected target files exist and are >100 bytes, every file rendered in this run has a
  fresh `mtime` (>= job start − 2s), and the worker's rendered-frame count matches the
  expected non-skipped frame count. Otherwise the job is marked `failed` with a concrete
  `job.error` string.
- **Logs & JSON summary** — per-job logs at `<logdir>/<logname>.log` (line-buffered and
  flushed every line so they are tail-able live). Machine-readable `summary.json` is
  written atomically to `<logdir>/summary.json` (override with `--summary PATH`) before
  rendering starts, after every job, and at the end, containing per-job status, frame
  counts, seconds, `error` and aggregate `counts` / `complete` / `ok`. `--logdir` should
  be placed outside the project in workflows where `output/` is retired (blenderq's
  default logdir remains `<folder>/output/_render_logs`).
- **Exit codes** — `0` all jobs done, `1` one or more failed/skipped (or interrupted),
  `2` usage error (bad folder, invalid `--frames`/`--timeout`).

## Flags

Run `blenderq --help` for the full list:

```
--folder PATH              project folder to scan (required)
--scenes LIST              comma-separated scene or file-stem filter
--pattern GLOB             filename glob filter, e.g. '0*.blend'
--engine NAME              cycles | eevee | workbench | viewport (default: scene's own)
--samples N                Cycles samples override
--res PCT                  resolution percentage override
--frames SPEC              frame spec, e.g. '1-120', '1-10,20-30' or '5,10'
--format {PNG,OPEN_EXR}    image format override
--film-transparent / --no-film-transparent
                           override film transparency + RGBA/RGB mode
--exposure FLOAT           view_settings.exposure override
--out-template TPL         per-job output folder template ({scene}, {label}, {sequence}, ...)
--sequence SEQ             value for {sequence} in --out-template
--viewport-shading MODE    studio | solid-material (default: scene's own shading)
--hide-shadow-catchers     hide shadow-catcher objects in memory
--no-dof                   disable viewport DOF (with --viewport-shading)
--no-mb                    disable motion blur
--require-text-free        preflight-fail scenes with 3D FONT or GN text
--skip-existing            skip already-existing non-empty target frames
--timeout SECONDS          per-job timeout (process group killed; queue continues)
--logdir PATH              per-job log dir (also default summary.json location)
--summary PATH             JSON summary output path
--dry-run                  print job list and exit (renders/writes nothing)
--plain                    no curses UI (logs/CI/detached runs)
--version                  print version
```

## How a job runs

Non-viewport (`<folder>` and per-job overrides computed in Python, serialized as `k=v` args):

```
blender -b <shot>.blend -S <scene> --python-exit-code 1 \
  --python <worker.py> -- mode=cycles samples=64 ...
```

Viewport replaces `blender -b` with `xvfb-run -a blender -noaudio` (no `-b`, no `-a`).
The embedded `WORKER` script applies in-memory overrides, runs gates/preflight,
computes target paths, skips already-existing frames when `--skip-existing` is set,
then loops frames itself calling `render.opengl(write_still=True)` (viewport) or
`render.render(write_still=True)`. It prints `BLENDERQ_TOTAL`, `BLENDERQ_MANIFEST`
(JSON of expected file paths for rendered and skipped frames) and `BLENDERQ_PROGRESS`
per completed frame, which `core.run_job` parses for exact progress and ETA.
`summary.json` and per-job logs are sufficient to monitor detached runs started with
`setsid nohup ... --plain ... < /dev/null &`.

## License

AGPL-3.0-or-later. See [LICENSE](LICENSE).

blenderq only spawns Blender as a subprocess; it contains no Blender code
and is not affiliated with the Blender Foundation.
