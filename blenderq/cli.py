# blenderq — interactive terminal render queue for Blender shot folders.
# Copyright (C) 2026 Miquel Rosell
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Command line interface: blenderq --help"""
import argparse
import json
import os
import shutil
import sys
import tempfile

from . import __version__
from .core import (
    Job, WORKER, discover, parse_frame_spec, resolve_out_dir,
    run_job, sequence_for_job,
)
from .tui import run_tui_or_plain

EPILOG = """examples:
  blenderq --folder "my_project" --dry-run                   list jobs, render nothing
  blenderq --folder . --scenes 010,030 --dry-run             only these scenes
  blenderq --folder . --engine cycles --plain --logdir /tmp/bq-logs
  blenderq --folder . --engine viewport --out-template "previews/{scene}" --viewport-shading solid-material

exit codes: 0 = all jobs done, 1 = some failed/skipped, 2 = usage error
"""


def build_parser():
    p = argparse.ArgumentParser(
        prog="blenderq",
        description="Interactive terminal render queue for Blender shot "
                    "folders: one job per scene, live progress, optional "
                    "in-memory overrides. Files on disk are never modified.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--folder", required=True,
                   help="project folder to scan for root *.blend and Studio "
                        "project_files/pro/shots/**/*.blend shot files")
    p.add_argument("--scenes", default="",
                   help="comma-separated scene filter (scene or file stem)")
    p.add_argument("--pattern", default="",
                   help="filename glob, e.g. '0*.blend'")
    p.add_argument("--samples", type=int, metavar="N",
                   help="Cycles samples for this run only")
    p.add_argument("--res", type=int, metavar="PCT",
                   help="resolution percentage for this run only")
    p.add_argument("--frames", default="", metavar="SPEC",
                   help="frame spec for this run only: '1-120', '1-10,20-30' or '5,10,20'")
    p.add_argument("--engine", default="",
                   choices=["cycles", "eevee", "workbench", "viewport"],
                   help="force a render mode for this run (in-memory override). "
                        "Omit to render each scene's own engine.")
    p.add_argument("--no-mb", action="store_true",
                   help="disable motion blur for this run only")
    p.add_argument("--format", choices=["PNG", "OPEN_EXR"], default=None,
                   help="image format override (default: scene's own format)")
    p.add_argument("--film-transparent", action=argparse.BooleanOptionalAction,
                   default=None,
                   help="override film transparency and matching RGBA/RGB color mode "
                        "(default: scene's setting, or mode default)")
    p.add_argument("--exposure", type=float, default=None,
                   help="view_settings.exposure override for this run only")
    p.add_argument("--out-template", default="",
                   help="output folder template per job: supports {scene}, "
                        "{scene_name}, {label}, {sequence}; relative paths resolve "
                        "against --folder (default: scene's own render.filepath)")
    p.add_argument("--sequence", default="",
                   help="sequence identifier for {sequence} in --out-template "
                        "(default: Studio sequence folder from path or folder slug)")
    p.add_argument("--viewport-shading", choices=["studio", "solid-material"],
                   default=None,
                   help="optional viewport shading override (default: scene's own "
                        "viewport shading). 'studio' = studio light + cavity + DOF; "
                        "'solid-material' = SOLID + MATERIAL diffuse_color, scene "
                        "lights/world off, overlays off, camera view")
    p.add_argument("--hide-shadow-catchers", action="store_true",
                   help="hide shadow-catcher objects in memory (hide_render, "
                        "hide_viewport, hide_set) for this run only")
    p.add_argument("--no-dof", action="store_true",
                   help="disable depth of field when overriding viewport shading")
    p.add_argument("--require-text-free", action="store_true",
                   help="preflight-fail any job whose scene has 3D FONT objects or "
                        "Geometry Nodes String-to-Curves text nodes")
    p.add_argument("--skip-existing", action="store_true",
                   help="skip frames whose target output file already exists and is "
                        "non-empty (>100 bytes); they still count toward total and "
                        "are verified on disk")
    p.add_argument("--timeout", type=int, default=None, metavar="SECONDS",
                   help="per-job timeout in seconds (kills whole process group, marks "
                        "job failed and continues queue; default: no timeout)")
    p.add_argument("--logdir", default="",
                   help="per-job log directory (default: <folder>/output/_render_logs); "
                        "also holds summary.json unless --summary is given")
    p.add_argument("--summary", default="",
                   help="JSON summary file path (default: <logdir>/summary.json)")
    p.add_argument("--dry-run", action="store_true",
                   help="print the job list and exit (renders nothing, writes nothing)")
    p.add_argument("--plain", action="store_true",
                   help="no interactive UI (logs, CI, detached runs)")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def summary_payload(jobs, complete, engine):
    done = [j for j in jobs if j.status == "done"]
    bad = [j for j in jobs if j.status in ("failed", "skipped")]
    return {
        "engine": engine or "scene-default",
        "complete": complete,
        "ok": complete and not bad and len(done) == len(jobs),
        "counts": {
            "total_jobs": len(jobs),
            "done": len(done),
            "failed_or_skipped": len(bad),
            "frames_done": sum(j.done for j in jobs),
            "frames_total": sum(j.total for j in jobs),
        },
        "jobs": [
            {
                "label": j.label, "scene": j.scene, "file": j.path,
                "status": j.status, "done": j.done, "total": j.total,
                "skipped_frames": j.skipped_frames, "seconds": j.elapsed,
                "error": j.error,
            }
            for j in jobs
        ],
    }


def write_summary(path, jobs, complete, engine):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".bq-summary-", suffix=".json",
                               dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(summary_payload(jobs, complete, engine), fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def main(argv=None):
    args = build_parser().parse_args(argv)
    folder = os.path.abspath(args.folder)
    if not os.path.isdir(folder):
        print(f"blenderq: no such folder: {folder}", file=sys.stderr)
        return 2
    if args.timeout is not None and args.timeout < 1:
        print("blenderq: --timeout must be >= 1 second", file=sys.stderr)
        return 2

    jobs = [Job(path, scene, label) for path, scene, label in discover(
        folder,
        scenes=[s.strip() for s in args.scenes.split(",") if s.strip()] or None,
        pattern=args.pattern or None)]
    if not jobs:
        print("blenderq: no .blend files matched", file=sys.stderr)
        return 2

    overrides = {}
    if args.samples:
        overrides["samples"] = args.samples
    if args.res:
        overrides["res"] = args.res
    if args.engine == "viewport":
        overrides["mode"] = "viewport"
    elif args.engine:
        overrides["mode"] = args.engine
    if args.viewport_shading:
        overrides["viewport_shading"] = args.viewport_shading
    if args.no_dof:
        overrides["use_dof"] = "0"
    if args.hide_shadow_catchers:
        overrides["hide_shadow_catchers"] = "1"
    if args.no_mb:
        overrides["no_mb"] = "1"
    if args.format:
        overrides["format"] = args.format
    if args.film_transparent is not None:
        overrides["film_transparent"] = "1" if args.film_transparent else "0"
    if args.exposure is not None:
        overrides["exposure"] = args.exposure
    if args.require_text_free:
        overrides["text_free"] = "1"
    if args.skip_existing:
        overrides["skip_existing"] = "1"
    if args.frames:
        try:
            frames = parse_frame_spec(args.frames)
        except ValueError as exc:
            print(f"blenderq: invalid --frames ({exc})", file=sys.stderr)
            return 2
        overrides["frames"] = ",".join(str(f) for f in frames)
        for j in jobs:
            j.total = len(frames)

    for j in jobs:
        j.timeout = args.timeout
        seq = args.sequence or sequence_for_job(folder, j.path)
        if args.out_template:
            try:
                j.out_dir = resolve_out_dir(folder, args.out_template, j.scene, j.label, seq)
            except KeyError as exc:
                print(f"blenderq: unsupported --out-template placeholder {{{exc.args[0]}}}",
                      file=sys.stderr)
                return 2

    for j in jobs:
        print(f"JOB {j.label:<18} scene={j.scene:<10} {j.path}")
    if args.dry_run:
        return 0

    logdir = (os.path.abspath(args.logdir) if args.logdir
              else os.path.join(folder, "output", "_render_logs"))
    summary_path = (os.path.abspath(args.summary) if args.summary
                    else os.path.join(logdir, "summary.json"))

    def run_and_record(job, *rest):
        run_job(job, *rest)
        write_summary(summary_path, jobs, False, args.engine)

    write_summary(summary_path, jobs, False, args.engine)
    cleanup_old_workers()
    fd, worker_path = tempfile.mkstemp(prefix=f"blenderq-worker-{os.getpid()}-", suffix=".py")
    os.close(fd)
    try:
        with open(worker_path, "w") as fh:
            fh.write(WORKER)
        run_tui_or_plain(jobs, overrides, logdir, args.plain,
                         worker_path, run_and_record)
    except KeyboardInterrupt:
        for j in jobs:
            if j.status == "running" and j.proc is not None and j.proc.poll() is None:
                try:
                    os.killpg(j.proc.pid, 9)
                except (ProcessLookupError, PermissionError):
                    pass
    finally:
        all_finished = all(j.status in ("done", "failed", "skipped") for j in jobs)
        write_summary(summary_path, jobs, all_finished, args.engine)
        if os.path.exists(worker_path):
            os.remove(worker_path)
    ok = [j for j in jobs if j.status == "done"]
    bad = [j for j in jobs if j.status in ("failed", "skipped")]
    print(f"SUMMARY done={len(ok)} failed/skipped={len(bad)} "
          f"frames={sum(j.done for j in jobs)}/{sum(j.total for j in jobs)} "
          f"json={summary_path}")
    for j in bad:
        extra = f" ({j.error})" if j.error else ""
        print(f"  {j.label} {j.status}{extra} "
              f"(log: {os.path.join(logdir, j.logname + '.log')})")
    return 0 if not bad else 1


def cleanup_old_workers(max_age=3600):
    """Remove leftover blenderq worker temp files from dead processes (e.g. SIGKILL)."""
    import glob
    import time
    now = time.time()
    for path in glob.glob(os.path.join(tempfile.gettempdir(), "blenderq-worker-*-*.py")):
        try:
            pid = int(os.path.basename(path).split("-")[2])
            if pid == os.getpid():
                continue
            os.kill(pid, 0)
            alive = True
        except (ValueError, IndexError):
            continue
        except ProcessLookupError:
            alive = False
        except PermissionError:
            alive = True
        if alive:
            continue
        try:
            if now - os.path.getmtime(path) >= max_age:
                os.remove(path)
        except OSError:
            pass
