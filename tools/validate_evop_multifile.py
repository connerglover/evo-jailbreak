"""Build a two-source EVOP program and exercise its callbacks in guest flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT
from evo_sdk import build, emulate, package
from probe_evop_runner import launch
from validate_archive_wrap import HOME_SHA256


EXAMPLE = ROOT / "sdk/examples/multi_file"
INSTALLED_FLASH = ROOT / ".build/guest-resident-bundle-vrekj17a/working.flash"


def expect_rejected(project: Path, settings: dict, linked: bool, phrase: str) -> None:
    (project / "evo_project.json").write_text(json.dumps(settings), encoding="utf-8")
    try:
        build(project, linked=linked)
    except ValueError as exc:
        if phrase not in str(exc):
            raise RuntimeError(f"wrong rejection: {exc}") from exc
    else:
        raise RuntimeError(f"unsafe project accepted: {settings}")


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="evop-multifile-", dir=ROOT / ".build"))
    project = output / "MULTIAPP"
    shutil.copytree(EXAMPLE, project)
    settings = json.loads((project / "evo_project.json").read_text(encoding="utf-8"))
    expect_rejected(project, settings, False, "require --linked")
    expect_rejected(project, {**settings, "sources": ["src/main.c", "src/main.c"]},
                    True, "distinct")
    expect_rejected(project, {**settings, "sources": ["src/main.c", "../outside.c"]},
                    True, "within the project")
    expect_rejected(project, {**settings, "sources": ["src/main.c", "src/missing.c"]},
                    True, "within the project")
    (project / "evo_project.json").write_text(json.dumps(settings), encoding="utf-8")
    built = build(project, linked=True)
    packaged = package(project)
    launched = emulate(project, installed_flash=INSTALLED_FLASH)
    evidence = Path(launched["evidence_dir"])
    initial = Image.open(launched["program_screenshot"]).convert("RGB")
    if initial.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("second module did not draw cyan at launch")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    flash = evidence / "working.flash"
    red = launch(output, "first-up", cli, bundle, flash,
                 Path(launched["program_state"]), "up wait=300")
    green = launch(output, "second-up", cli, bundle, flash,
                   output / "first-up.state", "up wait=300")
    if red.getpixel((150, 80)) != (255, 0, 0) or \
            green.getpixel((150, 80)) != (0, 255, 0):
        raise RuntimeError("cross-module mutable state did not survive callbacks")
    launch(output, "exit", cli, bundle, flash,
           output / "second-up.state", "yequ wait=300")
    if hashlib.sha256((output / "exit.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("multi-file example did not return Home")
    reopened = launch(output, "reopen", cli, bundle, flash,
                      output / "exit.state", "down down down down enter wait=300")
    if reopened.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("multi-file state did not reset on relaunch")
    result = {"source_files": built["source_files"],
              "wrapper_sha256": packaged["sha256"],
              "colors": ["cyan", "red", "green", "cyan after relaunch"],
              "exit_home": True, "scope": "disposable guest emulator only",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
