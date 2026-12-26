# blenderq — interactive terminal render queue for Blender shot folders.
# Copyright (C) 2026 Miquel Rosell
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Curses task-list UI (with graceful degradation to plain output)."""
import curses
import threading
import time

from .core import fmt_eta

HELP = "[q]uit after job  [s]kip  [p]ause/resume"


def run_plain(jobs, overrides, logdir, stop, skip, worker_path, run_job):
    for job in jobs:
        if stop.is_set():
            break
        print(f"--- {job.label} started", flush=True)
        run_job(job, overrides, logdir, stop, skip, worker_path)
        extra = f" ({job.error})" if job.error else ""
        print(f"--- {job.label} {job.status} ({job.done}/{job.total} frames){extra}",
              flush=True)
        skip.clear()


def _curses_loop(stdscr, jobs, overrides, logdir, worker_path, run_job):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stop, skip, pause = (threading.Event() for _ in range(3))

    def worker():
        for job in jobs:
            while pause.is_set() and not stop.is_set():
                time.sleep(0.2)
            if stop.is_set():
                break
            skip.clear()
            run_job(job, overrides, logdir, stop, skip, worker_path)

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    while th.is_alive():
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        total_done = sum(j.done for j in jobs)
        total_all = sum(j.total for j in jobs)
        stdscr.addnstr(0, 0, f"blenderq  {total_done}/{total_all} frames  {HELP}",
                       w - 1, curses.A_BOLD)
        y = 2
        for i, j in enumerate(jobs):
            if y >= h - 1:
                break
            width = max(10, w - 48)
            fill = int(width * min(1.0, j.done / max(1, j.total)))
            bar = "#" * fill + "-" * (width - fill)
            line = (f"{i+1:>3} {j.label:<18} {j.status:<8} "
                    f"{j.done:>5}/{j.total:<5} [{bar}] {fmt_eta(j.eta)}")
            attr = curses.A_BOLD if j.status == "running" else curses.A_NORMAL
            if j.status == "failed":
                attr |= curses.A_REVERSE
            stdscr.addnstr(y, 0, line, w - 1, attr)
            y += 1
        stdscr.refresh()
        try:
            key = stdscr.getch()
        except curses.error:
            key = -1
        if key in (ord("q"), 27):
            stop.set()
        elif key == ord("s"):
            skip.set()
        elif key == ord("p"):
            pause.set() if not pause.is_set() else pause.clear()
        time.sleep(0.25)
    th.join(timeout=5)


def run_tui_or_plain(jobs, overrides, logdir, plain, worker_path, run_job):
    stop, skip = threading.Event(), threading.Event()
    if plain:
        run_plain(jobs, overrides, logdir, stop, skip, worker_path, run_job)
        return
    try:
        curses.wrapper(_curses_loop, jobs, overrides, logdir, worker_path, run_job)
    except curses.error:
        run_plain(jobs, overrides, logdir, stop, skip, worker_path, run_job)
