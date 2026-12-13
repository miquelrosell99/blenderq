# blenderq — interactive terminal render queue for Blender shot folders.
# Copyright (C) 2026 Miquel Rosell
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Command line interface: blenderq --help"""
import argparse
import os
import shutil
import sys
import tempfile

from . import __version__
from .core import Job, WORKER, discover
from .tui import run_tui_or_plain
from .core import run_job

EPILOG = """examples:
  blenderq --folder "my_project"                    every shot in the folder
  blenderq --folder . --scenes 010,030              only these scenes
  blenderq --folder . --frames 1-10 --samples 16    quick low-sample burst
  blenderq --folder . --res 25 --dry-run            list jobs, render nothing
  blenderq --folder . --pattern '0*.blend' --plain  CI-friendly output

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
                   help="project folder to scan for *.blend shot files")
    p.add_argument("--scenes", default="",
                   help="comma-separated scene filter (file stems)")
    p.add_argument("--pattern", default="",
                   help="filename glob, e.g. '0*.blend'")
    p.add_argument("--samples", type=int, metavar="N",
                   help="Cycles samples for this run only")
    p.add_argument("--res", type=int, metavar="PCT",
                   help="resolution percentage for this run only")
    p.add_argument("--frames", default="", metavar="A-B",
                   help="frame range for this run only, e.g. 1-120")
    p.add_argument("--engine", default="",
                   choices=["cycles", "eevee", "workbench", "viewport"],
                   help="force a render mode for this run: 'cycles' (mark the "
                        "engine Cycles), 'eevee', 'workbench' (clay: studio light "
                        "+ cavity), or 'viewport' (OpenGL Viewport Render via "
                        "xvfb — DOF on; needs xvfb-run). Omit to keep the "
                        "file's own engine.")
    p.add_argument("--no-mb", action="store_true",
                   help="disable motion blur for this run only")
    p.add_argument("--dry-run", action="store_true",
                   help="print the job list and exit")
    p.add_argument("--plain", action="store_true",
                   help="no interactive UI (logs, CI)")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    folder = os.path.abspath(args.folder)
    if not os.path.isdir(folder):
        print(f"blenderq: no such folder: {folder}", file=sys.stderr)
        return 2

    jobs = [Job(path, scene) for path, scene in discover(
        folder,
        scenes=[s for s in args.scenes.split(",") if s] or None,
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
    elif args.engine == "cycles":
        overrides["mode"] = "cycles"
        overrides["mark_engine"] = "1"
    elif args.engine in ("eevee", "workbench"):
        overrides["mode"] = args.engine
    if args.no_mb:
        overrides["no_mb"] = "1"
    if args.frames:
        try:
            s, e = args.frames.split("-")
            overrides["start"], overrides["end"] = int(s), int(e)
        except ValueError:
            print("blenderq: --frames expects A-B", file=sys.stderr)
            return 2
        if overrides["start"] > overrides["end"]:
            print("blenderq: --frames start must be <= end", file=sys.stderr)
            return 2
    if "start" in overrides and "end" in overrides:
        for j in jobs:
            j.total = overrides["end"] - overrides["start"] + 1

    for j in jobs:
        print(f"JOB {j.scene:<12} {os.path.basename(j.path)}")
    if args.dry_run:
        return 0

    logdir = os.path.join(folder, "output", "_render_logs")
    tmpdir = tempfile.mkdtemp(prefix="blenderq-")
    worker_path = os.path.join(tmpdir, "worker.py")
    try:
        with open(worker_path, "w") as fh:
            fh.write(WORKER)
        run_tui_or_plain(jobs, overrides, logdir, args.plain,
                         worker_path, run_job)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    ok = [j for j in jobs if j.status == "done"]
    bad = [j for j in jobs if j.status in ("failed", "skipped")]
    print(f"SUMMARY done={len(ok)} failed/skipped={len(bad)} "
          f"frames={sum(j.done for j in jobs)}/{sum(j.total for j in jobs)}")
    for j in bad:
        print(f"  {j.scene} {j.status} (log: {os.path.join(logdir, j.scene + '.log')})")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
