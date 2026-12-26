# blenderq

## Architecture and technology stack

Python >= 3.9, stdlib only (`curses` TUI, `argparse`, `subprocess`). Package
`blenderq` with console script `blenderq = blenderq.cli:main`. One job per
`.blend` file rendered in a crash-isolated `blender -b <file> -S <scene>
--python-exit-code 1 --python <worker> -- k=v...` subprocess (no `-a`; no
`--factory-startup` so Cycles keeps OPTIX/CUDA user prefs). `WORKER` loops
frames itself via `render.render(write_still=True)` (or `render.opengl` in
xvfb GUI for viewport) with explicit per-frame paths, in-memory overrides only
— `.blend` files on disk are never modified. `run_job` reads stdout via a
queue+reader thread for `--timeout`/skip responsiveness and verifies
manifest files on disk (existence, size >100B, fresh mtime) before `done`.

## Project structure

- `blenderq/core.py` — `Job`, `discover()` (root `*.blend` plus Blender Studio
  `project_files/pro/shots/**/*.blend`, mapping `NNN-anim` -> scene `NNN`,
  sorted by scene/label), `parse_frame_spec`, `resolve_out_dir`, `WORKER`
  (optional preflight, viewport shading overrides, per-frame loop, progress
  JSON), `build_cmd`, `run_job` verification and process-group timeout handling.
- `blenderq/cli.py` — argparse CLI, `--timeout` validation, per-job
  `out_dir`/`timeout` assembly, `--logdir`, atomic `summary.json`.
- `blenderq/tui.py` — curses task list and `--plain` serial fallback (prints
  per-job errors). Keep `run_job(job, overrides, logdir, stop, skip, worker_path)`
  signature compatible with `tui.py` callers.

## Build and verification commands

- Local install (user): `pipx install --force /home/miquelrosell/Proyectos/blenderq`
- Dry-run on a shot folder:
  `blenderq --folder "<project>" --dry-run`
- Real 1-frame smoke test (writes to the scene's own render output or `--out-template`):
  `blenderq --folder "<project>" --scenes 010 --frames 1-1 --plain --logdir /tmp/blenderq-smoke`

<!-- fleet-workflow:start -->
## Fleet application workflow

- Start by invoking `using-superpowers`; use relevant installed process skills, including Superpowers when available. For any coding, app, CI, release, refactor, or repo-work request also invoke `app-development`, which owns app-specific orchestration.
- Build from a lightweight outcome/assumptions/acceptance/slice contract and proceed through routine choices without approval gates. Use `prd-writer` only when a PRD itself is requested.
- For an existing-project audit or realignment, follow `app-development/references/realignment.md`: assess actual code, live UI, this file, architecture, component reuse, tests, docs, and operations before making incremental changes.
- For any UI work invoke `design-system`. Before creating a component, search `design-system/components/catalog.md` plus this project's primitive and feature inventories; reuse, compose, or extend a canonical component and register every genuinely new primitive. Keep UI style, accent, and light/dark/OLED mode independent.
- Preserve concurrent working-tree changes, use the project's real verification gates, and exercise the original scenario before claiming completion.
- After verified non-trivial debugging or discovery, invoke `self-learning`. Store project-only knowledge in this file or project skills and reusable knowledge in the owning user skill; include the passing check, failure pattern, and ruled-out dead end. Never store secrets or transient task logs.
- Learning updates to `AGENTS.md` and skill files may be committed and pushed automatically with a Conventional Commit after validation, using explicit paths only. Do not include any pre-existing or unrelated change; if the target is dirty, has no upstream, or validation fails, leave it local and report why.
- Keep this root file current with project architecture, structure, commands, required skills, component inventories, docs/changelog, Git safety, and operations. Run `app-development/scripts/audit_project_agents.py --write` after relevant structural changes and initialize new projects with `--init-missing`.
<!-- fleet-workflow:end -->

## Documentation and changelog

Keep user docs and the project's changelog current with delivered behavior. Record verification evidence and avoid transient task logs in durable documentation.

## Git and concurrent work

Preserve pre-existing modified and untracked files. Stage explicit paths only. Commit, push, rebase, deploy, or publish only under the authorization rules in this file and the fleet workflow block.

## Skills

- `app-development` — implementation, review, realignment, and app operations.
- `design-system` — UI identity and reusable component sourcing for UI work.
- `systematic-debugging` and `code-review` — evidence-led diagnosis and assessment.
- `self-learning` — verified reusable knowledge capture.
