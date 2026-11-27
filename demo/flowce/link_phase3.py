"""Try linking the ARM cross-build with a four-case real Giac evaluator."""

from __future__ import annotations

import pathlib
import sys
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import subprocess

DEMO = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(DEMO))
from probe_phase3 import CXX, OUT, ROOT


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compile-all", action="store_true",
                        help="compile Giac and supporting units before linking")
    args = parser.parse_args()
    if args.compile_all:
        subprocess.run([sys.executable, str(DEMO / "probe_phase3.py"),
                        "--scope", "all", "--jobs", "4"], cwd=ROOT, check=True)
    extras = []
    for stem in ("phase3_eval", "phase3_link_stubs", "phase3_disabled_features"):
        obj = OUT / "obj" / f"{stem}.o"
        command = CXX + ["-c", str(DEMO / f"{stem}.cc"), "-o", str(obj)]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        (OUT / f"{stem}-compile.log").write_text(result.stdout + result.stderr)
        if result.returncode:
            print(f"{stem} did not compile:")
            print("\n".join(result.stderr.splitlines()[-25:]))
            raise SystemExit(result.returncode)
        extras.append(obj)
    objects = extras + sorted((OUT / "obj/giac").glob("*.o"))
    objects += sorted((OUT / "obj/ustl").glob("*.o"))
    objects += sorted((OUT / "obj/tommath").glob("*.o"))
    if len(objects) != 173:
        raise RuntimeError(f"incomplete object set: expected 173, found {len(objects)}")
    elf = OUT / "phase3_eval.elf"
    command = ["arm-none-eabi-g++", "-mcpu=cortex-m33", "-mthumb", "-nostartfiles",
               "-specs=nosys.specs", "-Wl,-e,main", "-Wl,--gc-sections",
               f"-Wl,-Map,{OUT / 'phase3_eval.map'}", "-o", str(elf),
               *map(str, objects), "-Wl,--start-group", "-lc", "-lm", "-lgcc",
               "-lnosys", "-Wl,--end-group"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    (OUT / "link.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        print("ARM link failed:")
        errors = [line for line in result.stderr.splitlines()
                  if "undefined reference" in line or "error:" in line]
        print("\n".join(errors[:30]))
        print(f"{len(errors)} linker errors; full log: {OUT / 'link.log'}")
        raise SystemExit(result.returncode)
    print(subprocess.check_output(["arm-none-eabi-size", "-A", str(elf)], text=True))
    print(f"linked {elf}")


if __name__ == "__main__":
    main()
