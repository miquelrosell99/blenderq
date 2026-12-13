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
