"""Small edition of the template updater used by AeroQuadrat.

The update check is intentionally conservative: if this checkout has no git
remote or no version file, startup continues without interrupting the user.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox
from tkinter import ttk


CONDA_ENV_NAME = "AeroQuadrat"
REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
VERSION_FILE = os.path.join(REPO_ROOT, "version.txt")
ENV_YML = os.path.join(REPO_ROOT, "environment.yml")


def _read_local_version() -> str:
    try:
        with open(VERSION_FILE, "r", encoding="utf-8") as handle:
            return handle.read().strip().lstrip("vV")
    except OSError:
        return "0.0.0"


def _version_tuple(version: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in str(version).strip().lstrip("vV").split("."))
    except Exception:
        return (0,)


def _run_capture(args, timeout=20) -> str:
    result = subprocess.run(args, cwd=REPO_ROOT, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "Command failed.")
    return result.stdout.strip()


def _remote_default_branch() -> str:
    output = _run_capture(["git", "symbolic-ref", "refs/remotes/origin/HEAD"])
    return output.rsplit("/", 1)[-1]


def _fetch_remote_version() -> str | None:
    try:
        branch = _remote_default_branch()
        return _run_capture(["git", "show", f"origin/{branch}:version.txt"]).strip().lstrip("vV")
    except Exception:
        return None


def _find_conda() -> str | None:
    for name in ("conda", "conda.bat", "conda.exe"):
        path = shutil_which(name)
        if path:
            return path
    return None


def shutil_which(name: str) -> str | None:
    from shutil import which

    return which(name)


def _conda_uses_shell(conda_executable: str) -> bool:
    return str(conda_executable).lower().endswith((".bat", ".cmd"))


def _run_update_thread(log_cb, done_cb) -> None:
    def _cmd(args):
        log_cb("$ " + " ".join(args))
        result = subprocess.run(args, cwd=REPO_ROOT, capture_output=True, text=True, shell=_conda_uses_shell(args[0]))
        if result.stdout.strip():
            log_cb(result.stdout.strip())
        if result.stderr.strip():
            log_cb(result.stderr.strip())
        if result.returncode != 0:
            raise RuntimeError("Command failed.")

    def _work():
        try:
            _cmd(["git", "pull", "--ff-only"])
            conda = _find_conda()
            if conda and os.path.exists(ENV_YML):
                _cmd([conda, "env", "update", "-n", CONDA_ENV_NAME, "-f", ENV_YML, "--prune"])
            log_cb("Update complete. Restart AeroQuadrat to use the new version.")
            done_cb(True)
        except Exception as exc:
            log_cb(f"ERROR: {exc}")
            done_cb(False)

    threading.Thread(target=_work, daemon=True).start()


def _show_progress_window() -> bool:
    root = tk.Tk()
    root.title("AeroQuadrat - Updating")
    ttk.Label(root, text="Updating AeroQuadrat...").pack(padx=16, pady=(12, 4))
    log_box = tk.Text(root, height=14, width=72, bg="#1e1e1e", fg="#d4d4d4", font=("Courier", 9))
    log_box.pack(padx=10, pady=6, fill="both", expand=True)
    bar = ttk.Progressbar(root, mode="indeterminate")
    bar.pack(padx=10, pady=(0, 10), fill="x")
    bar.start(12)
    state = {"success": False}

    def log(message: str) -> None:
        root.after(0, lambda: (log_box.insert("end", message + "\n"), log_box.see("end")))

    def done(success: bool) -> None:
        def finish():
            state["success"] = success
            bar.stop()
            ttk.Button(root, text="Close", command=root.destroy).pack(pady=(0, 10))

        root.after(0, finish)

    _run_update_thread(log, done)
    root.mainloop()
    return state["success"]


def check_and_prompt(*, relaunch_args=None) -> bool:
    local_version = _read_local_version()
    remote_version = _fetch_remote_version()
    if remote_version is None or _version_tuple(remote_version) <= _version_tuple(local_version):
        return True

    root = tk.Tk()
    root.withdraw()
    wants_update = messagebox.askyesno(
        "AeroQuadrat update available",
        f"A new version is available.\n\nInstalled: v{local_version}\nAvailable: v{remote_version}\n\nUpdate now?",
        parent=root,
    )
    root.destroy()
    if not wants_update:
        return True
    _show_progress_window()
    return True
