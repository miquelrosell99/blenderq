# Changelog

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

## 1.1.1 — 2026-12-14

- Viewport mode: flat 0.05 grey background (shading background_type VIEWPORT)
  — previews render against the house carbón instead of the theme/world.

## 1.1.0 — 2026-12-14

- `--engine cycles|eevee|workbench|viewport`: force a render mode per run.
  `viewport` runs the OpenGL Viewport Render (View menu) headless via
  xvfb-run with DOF enabled — the preferred fast-preview path; `workbench`
  uses the Workbench render engine with clay shading (studio light +
  cavity). GPU rendering preserved (no `--factory-startup`; user prefs
  supply the compute device).
