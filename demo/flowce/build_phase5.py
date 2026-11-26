"""Build the native Phase 5 expression/history scaffold with FlowCE assets."""

from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent


def main() -> None:
    subprocess.run([sys.executable, str(DEMO / "build_phase4.py"),
                    "--output", str(ROOT / ".build/flowce/phase5"),
                    "--no-sample-jump-tables",
                    "--sample-template", str(DEMO / "phase5_workflow.cc.in")],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
