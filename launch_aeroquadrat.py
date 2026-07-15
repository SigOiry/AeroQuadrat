"""AeroQuadrat entry point."""

from __future__ import annotations

import os
import runpy
import sys

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(REPO_ROOT, "app")

for path in (REPO_ROOT, APP_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)


def main() -> int:
    os.chdir(REPO_ROOT)
    try:
        import updater

        if not updater.check_and_prompt():
            return 0
    except Exception as exc:
        print(f"[WARN] Update check skipped: {exc}", file=sys.stderr)

    runpy.run_path(os.path.join(APP_DIR, "gui_aeroquadrat.py"), run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
