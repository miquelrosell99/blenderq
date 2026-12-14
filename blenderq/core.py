# blenderq — interactive terminal render queue for Blender shot folders.
# Copyright (C) 2026 Miquel Rosell
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Core: job model, discovery, worker subprocess, progress parsing."""
import fnmatch
import os
import re
import subprocess
import threading
import time

# Rendered into a temp worker file and executed inside each Blender job
# subprocess before rendering. Applies overrides to every scene, then
# prints BLENDERQ_RANGE so the queue learns the real frame count.
WORKER = r'''
import bpy, sys
argv = sys.argv[sys.argv.index("--") + 1:]
ov = dict(a.split("=", 1) for a in argv)
mode = ov.get("mode", "")
try:
    bpy.ops.preferences.addon_enable(module="cycles")
except Exception:
    pass
sh = bpy.context.scene.display.shading
if mode in ("viewport", "workbench"):
    sh.light = "STUDIO"
    try: sh.show_cavity = True
    except Exception: pass
    if mode == "viewport":
        sh.use_dof = True
        sh.background_type = "VIEWPORT"
        sh.background_color = (0.05, 0.05, 0.05)
for sc in bpy.data.scenes:
    if mode == "viewport":
        sc.render.film_transparent = False
    if "res" in ov:
        sc.render.resolution_percentage = int(ov["res"])
    if "start" in ov:
        sc.frame_start = int(ov["start"])
    if "end" in ov:
        sc.frame_end = int(ov["end"])
    if mode == "cycles":
        if ov.get("mark_engine") == "1":
            sc.render.engine = "CYCLES"
        if "samples" in ov and hasattr(sc, "cycles"):
            sc.cycles.samples = int(ov["samples"])
        if ov.get("no_mb") == "1":
            sc.render.use_motion_blur = False
    elif mode == "eevee":
        sc.render.engine = "BLENDER_EEVEE"
    elif mode == "workbench":
        sc.render.engine = "BLENDER_WORKBENCH"
print("BLENDERQ_RANGE %d %d" % (sc.frame_start, sc.frame_end))
if mode == "viewport":
    bpy.ops.render.opengl(animation=True, view_context=False)
    print("BLENDERQ_VIEWPORT_DONE")
    bpy.ops.wm.quit_blender()
'''

FRA_RE = re.compile(r"Fra:\s*(\d+)")
SAVED_RE = re.compile(r"Saved: '")
RANGE_RE = re.compile(r"BLENDERQ_RANGE (\d+) (\d+)")


class Job:
    def __init__(self, path, scene):
        self.path, self.scene = path, scene
        self.total = 250          # refined live via BLENDERQ_RANGE
        self.done = 0
        self.status = "queued"    # queued/running/done/failed/skipped
        self.proc = None
        self.spf = None           # rolling seconds-per-frame

    @property
    def eta(self):
        if self.spf and self.status == "running":
            return max(0, (self.total - self.done)) * self.spf
        return None


def discover(folder, scenes=None, pattern=None):
    """Project-root *.blend files -> [(path, stem)], filtered and sorted."""
    names = set(scenes) if scenes else None
    out = []
    skip = {"assets.blend"}
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".blend") or f.endswith(".blend1"):
            continue
        if f in skip or f.endswith("_autosave.blend"):
            continue
        if pattern and not fnmatch.fnmatch(f, pattern):
            continue
        stem = f[:-6]
        if names and stem not in names:
            continue
        out.append((os.path.join(folder, f), stem))
    return out


def build_cmd(job, worker_path, overrides):
    ov = [f"{k}={v}" for k, v in sorted(overrides.items())]
    # No --factory-startup: render jobs need the user preferences (Cycles
    # compute device). With it, Cycles silently falls back to CPU.
    if overrides.get("mode") == "viewport":
        # Viewport Render needs a real UI GL context: full Blender on a
        # virtual display (no -b); the worker renders and quits.
        return (["xvfb-run", "-a", "blender", "-noaudio", job.path,
                 "-S", job.scene, "--python", worker_path, "--"] + ov)
    return (["blender", "-b", job.path,
             "-S", job.scene, "--python", worker_path, "-a", "--"] + ov)


def run_job(job, overrides, logdir, stop_flag, skip_flag, worker_path):
    job.status = "running"
    os.makedirs(logdir, exist_ok=True)
    logpath = os.path.join(logdir, f"{job.scene}.log")
    proc = subprocess.Popen(build_cmd(job, worker_path, overrides),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, cwd=os.path.dirname(job.path))
    job.proc = proc
    t_frame = None          # time the current frame started rendering
    last_fra = None         # last frame number seen (5.x logs repeat it per line)
    with open(logpath, "w") as log:
        for line in proc.stdout:
            log.write(line)
            m = RANGE_RE.search(line)
            if m:
                start, end = int(m.group(1)), int(m.group(2))
                if "start" not in overrides:
                    job.total = max(1, end - start + 1)
            m = FRA_RE.search(line)
            if m:
                fra = int(m.group(1))
                if fra >= job.total:
                    job.total = fra
                if fra != last_fra:
                    # frame transition: time the previous frame
                    if t_frame is not None:
                        dt = time.time() - t_frame
                        job.spf = dt if job.spf is None \
                            else 0.8 * job.spf + 0.2 * dt
                    t_frame = time.time()
                    last_fra = fra
            if SAVED_RE.search(line):
                job.done += 1
            if skip_flag.is_set():
                proc.terminate()
        proc.wait()
    if skip_flag.is_set():
        job.status = "skipped"
    else:
        # stop_flag (quit) means "finish the current job, then quit" —
        # the caller's loop stops starting new ones; don't kill the job.
        job.status = "done" if proc.returncode == 0 and job.done > 0 \
            else "failed"


def fmt_eta(seconds):
    if seconds is None:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"
