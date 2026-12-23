# blenderq

## Architecture and technology stack

Detected from project manifests: Python. Record the app's purpose, primary user flows, domain invariants, and deliberate architecture decisions here as they are established.

## Project structure

Top-level implementation directories currently present: `blenderq/`, `blenderq.egg-info/`. Keep this map focused on ownership and update it when boundaries change.

## Build and verification commands

- No verification command was detected from the manifest; record the real command before implementation.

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
