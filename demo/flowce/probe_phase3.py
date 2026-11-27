"""Cross-compile pinned FlowCE/Giac units for the Evo ARM target.

This is a compile and ABI audit, not an executable CAS package. All logs and
objects go under .build/flowce/phase3, leaving the upstream pin untouched.
"""

from __future__ import annotations

import pathlib
import sys
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import concurrent.futures
import json
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
UPSTREAM = ROOT / ".build/flowce/release-src"
OUT = ROOT / ".build/flowce/phase3"
DEFINES = ["-DEVO_ARM", "-DTICE", "-DDOUBLEVAL", "-DFLOWCE", "-DHAVE_CONFIG_H", "-DXLIGHT",
           "-DCOMPILE_FOR_STABILITY", "-DMP_16BIT", "-DWITH_LAPLACE",
           "-DWITH_DESOLVE", "-DWITH_EQW", "-DFLOWCE_STEPS", "-DWITH_STATS"]
CXX = ["arm-none-eabi-g++", "-mcpu=cortex-m33", "-mthumb", "-std=c++14", "-Os",
       "-nostdinc++", "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics",
       "-fno-sized-deallocation", "-fno-use-cxa-atexit", "-fno-strict-aliasing",
       "-ffreestanding", "-fno-builtin", "-ffunction-sections", "-fdata-sections",
       "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", *DEFINES,
       "-iquote", str(OUT / "giac"), f"-I{OUT / 'ustl'}",
       f"-I{OUT / 'src'}",
       f"-I{UPSTREAM / 'src'}",
       f"-I{UPSTREAM / 'src/tommath'}",
       "-isystem", str(UPSTREAM / "tools/hostgiac/include")]
C = ["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
     "-ffreestanding", "-fno-builtin", "-ffunction-sections", "-fdata-sections",
     "-DMP_16BIT", f"-I{UPSTREAM / 'src/tommath'}"]


def compile_unit(source: pathlib.Path) -> dict[str, object]:
    name = source.stem
    kind = ("giac" if source.parent == OUT / "giac" else
            "tommath" if source.suffix == ".c" else "ustl")
    target = OUT / "obj" / kind / f"{name}.o"
    target.parent.mkdir(parents=True, exist_ok=True)
    command = (C if kind == "tommath" else CXX) + ["-c", str(source), "-o", str(target)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    log = OUT / "logs" / kind / f"{name}.txt"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(result.stdout + result.stderr, encoding="utf-8")
    return {"kind": kind, "unit": name, "ok": result.returncode == 0,
            "bytes": target.stat().st_size if target.exists() and result.returncode == 0 else 0,
            "first_error": next((line for line in result.stderr.splitlines()
                                 if "error:" in line or "fatal error:" in line), ""),
            "log": str(log.relative_to(ROOT))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--units", help="comma-separated Giac source stems; default: all")
    parser.add_argument("--scope", choices=("giac", "support", "all"), default="giac")
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    subprocess.run([sys.executable, str(DEMO / "prepare_phase3.py")], cwd=ROOT,
                   check=True, capture_output=True, text=True)
    sources = sorted((OUT / "giac").glob("*.cc")) if args.scope != "support" else []
    if args.units:
        selected = {part.strip() for part in args.units.split(",")}
        sources = [source for source in sources if source.stem in selected]
        if len(sources) != len(selected):
            parser.error(f"unknown Giac unit(s): {sorted(selected - {s.stem for s in sources})}")
    if args.scope != "giac":
        sources += sorted((UPSTREAM / "src/ustl").glob("*.cc"))
        sources += sorted((UPSTREAM / "src/tommath").glob("*.c"))
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for result in pool.map(compile_unit, sources):
            results.append(result)
            print(f"{'PASS' if result['ok'] else 'FAIL'} {result['kind']}/{result['unit']} "
                  f"{result['first_error']}", flush=True)
    report = {"flowce_commit": "e84a621858cbcefb2637d165f119f9157f02df24",
              "giac_commit": "054c86b4c7bd6b91993e096a57b17b389b50fcb5",
              "toolchain": subprocess.check_output(["arm-none-eabi-g++", "--version"],
                                                   text=True).splitlines()[0],
              "passed": sum(bool(item["ok"]) for item in results),
              "total": len(results), "units": results}
    path = OUT / "compile-report.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{report['passed']}/{report['total']} compiled; report: {path}")
    if report["passed"] != report["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
