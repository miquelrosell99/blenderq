# blenderq — interactive terminal render queue for Blender shot folders.
# Copyright (C) 2026 Miquel Rosell
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Core: job model, discovery, worker subprocess, progress parsing."""
import fnmatch
import json
import os
import queue
import re
import signal
import subprocess
import threading
import time

# Rendered into a temp worker file and executed inside each Blender job
# subprocess before rendering. Applies overrides in memory and renders the
# requested frames itself (explicit per-frame file paths, no `-a`), so it can
# support non-contiguous frame lists, --skip-existing, preflight gates and
# exact output-file verification.
WORKER = r'''
import json, os, sys
import bpy

ov = dict(a.split("=", 1) for a in sys.argv[sys.argv.index("--") + 1:])
mode = ov.get("mode", "")

try:
    bpy.ops.preferences.addon_enable(module="cycles")
except Exception:
    pass


def count_text_3d(sc):
    font_objs = sorted(o.name for o in sc.objects if o.type == "FONT")
    gn_hits = []
    seen = set()

    def walk_tree(ng):
        if ng in seen:
            return
        seen.add(ng)
        for node in ng.nodes:
            if node.bl_idname in ("GeometryNodeStringToCurves", "FunctionNodeStringToCurves"):
                gn_hits.append(ng.name)
            if node.type == "GROUP" and node.node_tree:
                walk_tree(node.node_tree)

    for o in sc.objects:
        for m in o.modifiers:
            if m.type == "NODES" and m.node_group:
                walk_tree(m.node_group)
    return len(font_objs), font_objs[:10], len(gn_hits)


def assert_text_free(sc):
    nf, names, ngn = count_text_3d(sc)
    if nf or ngn:
        raise RuntimeError(
            "--require-text-free failed: scene has 3D text (FONT objects=%d (%s), "
            "GN String-to-Curves nodes=%d)" % (nf, ", ".join(names), ngn)
        )


def iter_view3d_shadings(scene):
    yield scene.display.shading
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type != "VIEW_3D":
                    continue
                if space.region_3d is not None:
                    space.region_3d.view_perspective = "CAMERA"
                if getattr(space, "overlay", None) is not None:
                    space.overlay.show_overlays = False
                yield space.shading


fmt = ov.get("format")
for sc in bpy.data.scenes:
    sc.render.use_sequencer = False
    if mode == "cycles":
        sc.render.engine = "CYCLES"
        if hasattr(sc, "cycles"):
            sc.cycles.device = "GPU"
    elif mode == "eevee":
        sc.render.engine = "BLENDER_EEVEE"
    elif mode == "workbench":
        sc.render.engine = "BLENDER_WORKBENCH"
    if "res" in ov:
        sc.render.resolution_percentage = int(ov["res"])
    if "samples" in ov and hasattr(sc, "cycles"):
        sc.cycles.samples = int(ov["samples"])
    if ov.get("no_mb") == "1":
        sc.render.use_motion_blur = False
    if "exposure" in ov:
        sc.view_settings.exposure = float(ov["exposure"])
    if fmt in ("PNG", "OPEN_EXR"):
        img = sc.render.image_settings
        if hasattr(img, "media_type"):
            img.media_type = "IMAGE"
        img.file_format = fmt
    if "film_transparent" in ov:
        ft = ov["film_transparent"] == "1"
        sc.render.film_transparent = ft
        sc.render.image_settings.color_mode = "RGBA" if ft else "RGB"
    if "out_dir" in ov:
        sc.render.filepath = os.path.join(os.path.abspath(ov["out_dir"]), "####")
        sc.render.use_file_extension = True

cur = bpy.context.scene
if bpy.context.window is not None:
    bpy.context.window.scene = cur

if "frames" in ov:
    frames_all = sorted(set(int(x) for x in ov["frames"].split(",") if x))
    if not frames_all:
        raise RuntimeError("empty frame list")
    cur.frame_start, cur.frame_end = frames_all[0], frames_all[-1]
else:
    frames_all = list(range(int(cur.frame_start), int(cur.frame_end) + 1))

paths = {f: os.path.abspath(bpy.path.abspath(cur.render.frame_path(frame=f)))
         for f in frames_all}
for p in paths.values():
    os.makedirs(os.path.dirname(p), exist_ok=True)

skip_existing = ov.get("skip_existing") == "1"
todo = [f for f in frames_all
        if not (skip_existing and os.path.isfile(paths[f]) and os.path.getsize(paths[f]) > 100)]
todo_set = set(todo)
skipped = [f for f in frames_all if f not in todo_set]

print("BLENDERQ_TOTAL %d %d" % (len(todo), len(frames_all)), flush=True)
print("BLENDERQ_MANIFEST " + json.dumps({
    "files": {str(f): paths[f] for f in todo},
    "skip_files": {str(f): paths[f] for f in skipped},
}), flush=True)

if ov.get("text_free") == "1":
    assert_text_free(cur)

if ov.get("hide_shadow_catchers") == "1":
    for sc in bpy.data.scenes:
        for o in sc.objects:
            if getattr(o, "is_shadow_catcher", False):
                o.hide_render = True
                o.hide_viewport = True
                try:
                    o.hide_set(True)
                except RuntimeError:
                    pass

if mode == "viewport" and "viewport_shading" in ov:
    vsh = ov["viewport_shading"]
    use_dof = ov.get("use_dof", "1") == "1"
    if bpy.context.window is None:
        raise RuntimeError("Viewport OpenGL render needs a GUI window (run under xvfb-run without -b)")
    if vsh == "solid-material":
        for sh in iter_view3d_shadings(cur):
            sh.type = "SOLID"
            sh.color_type = "MATERIAL"
            sh.use_scene_lights = False
            sh.use_scene_world = False
            sh.use_dof = use_dof
    elif vsh == "studio":
        for sh in iter_view3d_shadings(cur):
            if sh.type != "SOLID":
                continue
            sh.light = "STUDIO"
            try:
                sh.show_cavity = True
            except Exception:
                pass
            sh.use_dof = use_dof

done_now = 0
for f in todo:
    cur.frame_set(f)
    cur.render.filepath = paths[f]
    if mode == "viewport":
        bpy.ops.render.opengl(write_still=True, view_context=True)
    else:
        bpy.ops.render.render(write_still=True)
    if not (os.path.isfile(paths[f]) and os.path.getsize(paths[f]) > 100):
        raise RuntimeError("Expected output file missing or empty: " + paths[f])
    done_now += 1
    print("BLENDERQ_PROGRESS %d %d/%d" % (f, done_now, len(todo)), flush=True)

print("BLENDERQ_DONE %d" % done_now, flush=True)
sys.stdout.flush()
sys.stderr.flush()
if mode == "viewport":
    os._exit(0)
sys.exit(0)
'''

TOTAL_RE = re.compile(r"^BLENDERQ_TOTAL (\d+) (\d+)")
PROGRESS_RE = re.compile(r"^BLENDERQ_PROGRESS (\d+) (\d+)/(\d+)")
MANIFEST_PREFIX = "BLENDERQ_MANIFEST "
STUDIO_SHOT_RE = re.compile(r"^\d{3}(?:[_.].*)?$")


def parse_frame_spec(text):
    """Parse '1-3,5' or '10,20,30' into sorted unique positive frame ints."""
    if not text or not str(text).strip():
        raise ValueError("empty frame specification")
    out = set()
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"empty item in frame spec {text!r}")
        if "-" in part:
            a, b = part.split("-", 1)
            lo, hi = int(a.strip()), int(b.strip())
            if lo < 1 or hi < lo:
                raise ValueError(f"invalid range {part!r}")
            out.update(range(lo, hi + 1))
        else:
            f = int(part.strip())
            if f < 1:
                raise ValueError(f"frame must be >= 1: {f}")
            out.add(f)
    return sorted(out)


def default_sequence(folder):
    import unicodedata
    name = re.sub(r"^\d{8}\s*-\s*", "", os.path.basename(os.path.abspath(folder)))
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", name.lower())).strip("_")
    return "010_" + slug


def sequence_for_job(folder, path):
    rel = os.path.relpath(path, folder)
    parts = rel.split(os.sep)
    if len(parts) >= 4 and parts[:3] == ["project_files", "pro", "shots"]:
        return parts[3]
    return default_sequence(folder)


def resolve_out_dir(folder, template, scene_name, label, sequence=None):
    rendered = template.format(
        scene=scene_name, scene_name=scene_name, label=label,
        sequence=sequence or default_sequence(folder),
    )
    if not os.path.isabs(rendered):
        rendered = os.path.join(folder, rendered)
    return os.path.abspath(rendered)


class Job:
    def __init__(self, path, scene, label=None):
        self.path, self.scene = path, scene
        self.label = label or scene
        self.logname = self.label.replace("/", "__")
        self.total = 250          # refined live via BLENDERQ_TOTAL
        self.done = 0
        self.status = "queued"    # queued/running/done/failed/skipped
        self.proc = None
        self.spf = None           # rolling seconds-per-frame
        self.error = ""
        self.elapsed = None
        self.timeout = None
        self.out_dir = None
        self.skipped_frames = 0

    @property
    def eta(self):
        if self.spf and self.status == "running":
            return max(0, (self.total - self.done)) * self.spf
        return None


def discover(folder, scenes=None, pattern=None):
    """Discover root *.blend and Studio project_files/pro/shots/**/*.blend shots.

    Returns sorted [(path, scene_name, label)]. For NNN-anim.blend the Blender
    scene name is NNN; labels disambiguate duplicate shot numbers across
    sequences as <sequence>/<scene>. Sorted by scene name then label.
    """
    names = set(scenes) if scenes else None
    found = []

    def keep(fname):
        return (fname.endswith(".blend") and fname != "assets.blend"
                and not fname.endswith("_autosave.blend")
                and not fname.startswith("_"))

    for fname in sorted(os.listdir(folder)):
        fpath = os.path.join(folder, fname)
        if not os.path.isfile(fpath) or not keep(fname):
            continue
        stem = fname[:-6]
        scene = stem.removesuffix("-anim")
        if names and scene not in names and stem not in names:
            continue
        if pattern and not fnmatch.fnmatch(fname, pattern):
            continue
        found.append((fpath, scene, scene))

    studio_root = os.path.join(folder, "project_files", "pro", "shots")
    if os.path.isdir(studio_root):
        for dirpath, _dirnames, filenames in os.walk(studio_root):
            for fname in sorted(filenames):
                if not keep(fname):
                    continue
                stem = fname[:-6]
                scene = stem.removesuffix("-anim")
                if not STUDIO_SHOT_RE.match(scene):
                    continue
                if names and scene not in names and stem not in names:
                    continue
                if pattern and not fnmatch.fnmatch(fname, pattern):
                    continue
                found.append((os.path.join(dirpath, fname), scene, scene))

    counts = {}
    for _p, _s, label in found:
        counts[label] = counts.get(label, 0) + 1
    labelled = []
    for fpath, scene, label in found:
        if counts[label] > 1:
            seq = os.path.basename(os.path.dirname(os.path.dirname(fpath)))
            label = f"{seq}/{label}"
        labelled.append((fpath, scene, label))
    labelled.sort(key=lambda item: (item[1], item[2]))
    return labelled


def build_cmd(job, worker_path, overrides):
    ov = [f"{k}={v}" for k, v in sorted(overrides.items())]
    # No --factory-startup: render jobs need the user preferences (Cycles
    # compute device). With it, Cycles silently falls back to CPU.
    # --python-exit-code 1: worker preflight/runtime errors abort before rendering.
    # No -a: WORKER loops frames itself for explicit paths, skip and verification.
    if overrides.get("mode") == "viewport":
        return (["xvfb-run", "-a", "blender", "-noaudio", job.path,
                 "-S", job.scene, "--python-exit-code", "1",
                 "--python", worker_path, "--"] + ov)
    return (["blender", "-b", job.path,
             "-S", job.scene, "--python-exit-code", "1",
             "--python", worker_path, "--"] + ov)


def _kill_group(proc, sig):
    try:
        os.killpg(proc.pid, sig)
    except (ProcessLookupError, PermissionError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass


def run_job(job, overrides, logdir, stop_flag, skip_flag, worker_path):
    job.status = "running"
    job.error = ""
    os.makedirs(logdir, exist_ok=True)
    logpath = os.path.join(logdir, f"{job.logname}.log")
    job_overrides = dict(overrides)
    if job.out_dir:
        job_overrides["out_dir"] = job.out_dir

    cmd = build_cmd(job, worker_path, job_overrides)
    t0 = time.time()
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        cwd=os.path.dirname(job.path), start_new_session=True,
    )
    job.proc = proc
    q = queue.Queue()

    def reader():
        try:
            for line in proc.stdout:
                q.put(line)
        finally:
            q.put(None)

    th = threading.Thread(target=reader, daemon=True)
    th.start()

    manifest = None
    render_total = None
    all_total = None
    skipped_count = 0
    done_now = 0
    timed_out = False
    last_frame_t = None

    with open(logpath, "w", buffering=1) as log:
        while True:
            try:
                line = q.get(timeout=0.2)
            except queue.Empty:
                if job.timeout and time.time() - t0 > job.timeout:
                    timed_out = True
                    _kill_group(proc, signal.SIGKILL)
                    break
                if skip_flag.is_set():
                    _kill_group(proc, signal.SIGKILL)
                    break
                continue

            if line is None:
                break
            log.write(line)

            m = TOTAL_RE.match(line.strip())
            if m:
                render_total, all_total = int(m.group(1)), int(m.group(2))
                job.total = all_total
                skipped_count = all_total - render_total
                job.skipped_frames = skipped_count
                job.done = skipped_count
            elif line.startswith(MANIFEST_PREFIX):
                try:
                    manifest = json.loads(line[len(MANIFEST_PREFIX):])
                except ValueError:
                    manifest = None
            else:
                m = PROGRESS_RE.match(line.strip())
                if m:
                    done_now = int(m.group(2))
                    now = time.time()
                    if last_frame_t is not None:
                        dt = now - last_frame_t
                        job.spf = dt if job.spf is None else 0.8 * job.spf + 0.2 * dt
                    last_frame_t = now
                    job.done = skipped_count + done_now

    if proc.poll() is None:
        if skip_flag.is_set() or timed_out:
            _kill_group(proc, signal.SIGKILL)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            _kill_group(proc, signal.SIGKILL)
            proc.wait(timeout=15)
    job.elapsed = round(time.time() - t0, 1)
    th.join(timeout=2)

    if skip_flag.is_set():
        job.status = "skipped"
        job.error = "skipped by operator"
        return

    if timed_out:
        job.status = "failed"
        job.error = f"timeout after {job.timeout}s (process group killed)"
    elif proc.returncode != 0:
        job.status = "failed"
        job.error = f"blender exited with rc={proc.returncode}"
    elif manifest is None:
        job.status = "failed"
        job.error = "worker manifest not received (preflight failed or worker exited early)"
    else:
        files = manifest.get("files", {})
        skip_files = manifest.get("skip_files", {})
        expected_all = list(files.values()) + list(skip_files.values())
        missing = [p for p in expected_all
                   if not (os.path.isfile(p) and os.path.getsize(p) > 100)]
        stale = [p for p in files.values()
                 if os.path.isfile(p) and os.path.getmtime(p) < t0 - 2]
        expected_render = len(files)
        if render_total is not None and render_total != expected_render:
            job.status = "failed"
            job.error = f"manifest/render count mismatch ({expected_render} != {render_total})"
        elif missing:
            job.status = "failed"
            job.error = f"{len(missing)} output file(s) missing/empty (e.g. {os.path.basename(missing[0])})"
        elif stale:
            job.status = "failed"
            job.error = f"{len(stale)} output file(s) not freshly written (e.g. {os.path.basename(stale[0])})"
        elif done_now < expected_render:
            job.status = "failed"
            job.error = f"rendered {done_now}/{expected_render} frames"
        else:
            job.status = "done"
            job.done = job.total


def fmt_eta(seconds):
    if seconds is None:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"
