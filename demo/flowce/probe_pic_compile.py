"""Compile pinned FlowCE/Giac units with an r9-relative GOT for a relocation audit.

The objects are separate from the running fixed-RAM diagnostic. Compilation
does not establish that a complete PIC image links or executes.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import concurrent.futures
import json
import subprocess

from demo.flowce.probe_phase3 import C, CXX, OUT, ROOT, UPSTREAM

PIC_FLAGS = ("-fPIC", "-msingle-pic-base", "-mpic-register=r9")
BUILD = ROOT / ".build/flowce/pic-objects"


def compile_one(item: tuple[str, pathlib.Path], build: pathlib.Path,
                pic_flags: tuple[str, ...]) -> dict:
    group, source = item
    output = build / group / f"{source.stem}.o"
    output.parent.mkdir(parents=True, exist_ok=True)
    flags = C if group == "tommath" else CXX
    ui_flags = (["-I", str(OUT), "-I", str(ROOT / "demo/flowce"),
                 "-D_POSIX_C_SOURCE=200809L", "-DM_PI=3.14159265358979323846",
                 "-DFLOWCE_PYTHON=0"] if group == "ui" else [])
    command = [flags[0], *ui_flags, *flags[1:], *pic_flags, "-c",
               str(source), "-o", str(output)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode and output.exists():
        output.unlink()
    return {"group": group, "unit": source.stem, "ok": result.returncode == 0,
            "bytes": output.stat().st_size if result.returncode == 0 else 0,
            "error": next((line.strip() for line in result.stderr.splitlines()
                           if "error:" in line or "fatal error:" in line), ""),
            "stderr_tail": result.stderr[-500:] if result.returncode else ""}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--scope", choices=("core", "ui", "all"), default="all")
    parser.add_argument("--nontext-data", action="store_true",
                        help="keep local data references off PC-relative text addressing")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    items: list[tuple[str, pathlib.Path]] = []
    if args.scope in ("core", "all"):
        items += [("giac", path) for path in sorted((OUT / "giac").glob("*.cc"))]
        items += [("ustl", path) for path in sorted((UPSTREAM / "src/ustl").glob("*.cc"))]
        items += [("tommath", path) for path in sorted((UPSTREAM / "src/tommath").glob("*.c"))]
    if args.scope in ("ui", "all"):
        items += [("ui", path) for path in sorted((OUT / "src").glob("*.cc"))]
    expected = {"core": 170, "ui": 22, "all": 192}[args.scope]
    if len(items) != expected:
        raise RuntimeError(f"expected {expected} prepared sources, found {len(items)}")
    build = ROOT / ".build/flowce/pic-objects-nontext" if args.nontext_data else BUILD
    pic_flags = PIC_FLAGS + (("-mno-pic-data-is-text-relative",)
                             if args.nontext_data else ())
    build.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        units = list(pool.map(lambda item: compile_one(item, build, pic_flags), items))
    report = {"scope": args.scope, "pic_flags": list(pic_flags),
              "source_count": len(units), "passed": sum(item["ok"] for item in units),
              "compiler": subprocess.check_output(["arm-none-eabi-g++", "--version"],
                                                  text=True).splitlines()[0],
              "units": units, "linked": False, "guest_executed": False}
    output = build / f"{args.scope}-report.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{report['passed']}/{len(units)} PIC units compiled; report: {output}")
    for item in units:
        if not item["ok"]:
            print(f"FAIL {item['group']}/{item['unit']}: {item['error']}")
    if report["passed"] != len(units):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
