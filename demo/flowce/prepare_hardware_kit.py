"""Build and checksum the FlowCE hardware test candidates for OS 7.1.0.4421."""

from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
OUT = ROOT / ".build/flowce/hardware-kit"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"
PHASES = (("02-runtime", "phase2"), ("04-services", "phase4"),
          ("05-workflow", "phase5"), ("06-themes", "phase6"))


def run(*args: object) -> None:
    command = [str(arg) for arg in args]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command)}\n{result.stdout}\n{result.stderr}")


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if not MPY.is_file():
        raise RuntimeError(f"MPY v5 compiler missing: {MPY}")
    OUT.mkdir(parents=True, exist_ok=True)
    kit: dict[str, object] = {"os": "7.1.0.4421", "sets": {}}

    # The graph demo is the older 4 KiB SmartPad candidate and uses EVAPP1..4.
    run(sys.executable, DEMO / "build_graph_demo.py")
    graph = OUT / "00-graph"
    graph.mkdir(exist_ok=True)
    graph_names = ["FLOWDEMO.py"] + [f"EVAPP{i}.8mp2" for i in range(1, 5)]
    for name in graph_names:
        shutil.copy2(ROOT / "deliver" / name, graph / name)
    kit["sets"][graph.name] = {name: digest(graph / name) for name in graph_names}

    for folder, phase in PHASES:
        run(sys.executable, DEMO / f"build_{phase}.py")
        source = ROOT / ".build/flowce" / phase
        target = OUT / folder
        target.mkdir(exist_ok=True)
        names = ("EV2DATA.8mp2", "EV2CODE.8mp2", "EV2LOAD.py")
        for name in names:
            shutil.copy2(source / name, target / name)
        manifest = json.loads((source / "manifest.json").read_text())
        if manifest["os_build"] != 4421:
            raise RuntimeError(f"unexpected OS requirement in {phase}")
        for name in names:
            if digest(target / name) != manifest["files"][name]:
                raise RuntimeError(f"staged {folder}/{name} differs from its build manifest")
        kit["sets"][folder] = {"files": {name: digest(target / name) for name in names},
                               "code_sha256": manifest["code_sha256"],
                               "data_bytes": manifest["data_bytes"]}

    # Match the Phase 2 emulator rejection test: change the claimed code hash
    # in every staggered copy, while keeping the MPY package syntactically valid.
    source = ROOT / ".build/flowce/phase2"
    manifest = json.loads((source / "manifest.json").read_text())
    data = bytearray(ast.literal_eval((source / "EV2DATA.py").read_text(
        encoding="ascii").split("=", 1)[1]))
    part_length = 64 + manifest["data_bytes"]
    for offset in (0, part_length + 1, 2 * part_length + 3, 3 * part_length + 6):
        data[offset + 12] ^= 1
    invalid = OUT / "07-invalid-image"
    invalid.mkdir(exist_ok=True)
    (invalid / "EV2DATA.py").write_text(f"PART={bytes(data)!r}\n", encoding="ascii")
    run(sys.executable, ROOT / "tools/pack_module.py", invalid / "EV2DATA.py",
        "--name", "EV2DATA", "--mpy-cross", MPY,
        "--output", invalid / "EV2DATA.8mp2")
    for name in ("EV2CODE.8mp2", "EV2LOAD.py"):
        shutil.copy2(OUT / "02-runtime" / name, invalid / name)
    kit["sets"][invalid.name] = {"files": {name: digest(invalid / name) for name in
                                               ("EV2DATA.8mp2", "EV2CODE.8mp2", "EV2LOAD.py")},
                                "expected": "NATIVE 0; SmartPad stays normal"}

    guide = ROOT / "docs/flowce/hardware-test-guide.md"
    shutil.copy2(guide, OUT / "README.md")
    results = ROOT / "docs/flowce/hardware-results-2026-11-26.md"
    shutil.copy2(results, OUT / results.name)
    (OUT / "MANIFEST.json").write_text(json.dumps(kit, indent=2) + "\n")
    print(json.dumps({"kit": str(OUT), "sets": list(kit["sets"]),
                      "manifest": str(OUT / "MANIFEST.json")}, indent=2))


if __name__ == "__main__":
    main()
