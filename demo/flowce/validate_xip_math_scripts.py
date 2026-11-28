"""Compare pinned FlowCE CAS expressions through guest USB and File → Run Script."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol
from demo.flowce.validate_flowevo_hardware_launcher import SMARTPAD_SHA256

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"
STANDARD_CASES = (
    ("factor4", "factor(X^4-1)", "(x-1)*(x+1)*(x^2+1)"),
    ("diffsin", "diff(sin(X),X)", "cos(x)"),
    ("intsin", "integrate(sin(X),X)", "-cos(x)"),
    ("sum10", "sum(k,k,1,10)", "55"),
    ("limit0", "limit(sin(X)/X,X,0)", "1"),
    ("det2", "det([[1,2],[3,4]])", "-2"),
    ("complexabs", "abs(3+4*i)", "5"),
    ("expand3", "expand((X+1)^3)", "x^3+3*x^2+3*x+1"),
)
INTEGER_CASES = (
    ("int23minus1", "2^23-1", "8388607"),
    ("int23", "2^23", "8388608"),
    ("int24", "2^24", "16777216"),
    ("int31", "2^31", "2147483648"),
    ("int32", "2^32", "4294967296"),
    ("int64", "2^64", "18446744073709551616"),
)
ADVANCED_CASES = (
    ("system2", "solve([X+y=3,X-y=1],[X,y])", "x=2, y=1"),
    ("series5", "series(sin(X),X,0,5)", "x-x^3/6+x^5/120+O(x^6)"),
    ("cross3", "cross([1,0,0],[0,1,0])", "[0, 0, 1]"),
    ("inequality", "solve(X^2<4,X)", "-2<x<2"),
    ("evalfpi", "evalf(pi,10)", "3.14159"),
)
APPLICATION_CASES = (
    ("area", "area(x,0,1)", "1/2  ~ 0.5"),
    ("volume", "volume(x,0,1,y=0)", "pi/3  ~ 1.0472"),
    ("arclength", "arclength(x,0,1)", "sqrt(2)  ~ 1.41421"),
    ("surfacearea", "surfacearea(x,0,1,y=0)", "pi*sqrt(2)  ~ 4.44288"),
    ("average", "average(x^2,0,3)", "3"),
    ("uppercase_control", "area(X,0,1)", "abs(X)"),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--group", choices=("standard", "integer", "advanced",
                                             "applications"),
                        default="standard")
    parser.add_argument("--only", help="run one named case from the selected group")
    args = parser.parse_args()
    cases = {"standard": STANDARD_CASES, "integer": INTEGER_CASES,
             "advanced": ADVANCED_CASES,
             "applications": APPLICATION_CASES}[args.group]
    if args.only:
        cases = tuple(case for case in cases if case[0] == args.only)
        if not cases:
            parser.error(f"unknown case {args.only!r} in {args.group} group")
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("xip_reloc_trial") and startup.get("direct_poll") and
            startup["heap_bytes"] >= 200000):
        raise RuntimeError("requires the validated owned XIP FlowEVO run")
    elf = run / "attempt-0.elf"
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    native_run = (symbol(elf, "_Z6do_runPKc") + archive -
                  int(startup["linked_address"], 16))

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    def word(state: pathlib.Path, flash: pathlib.Path, address: int,
             label: str) -> int:
        return int.from_bytes(dump_state(state, flash, address, address + 4,
                                         run / f"math-scripts-{label}.bin"), "little")

    results = {}
    for label, expression, reference in cases:
        source = run / f"math-scripts-{label}.py"
        source.write_bytes(expression.encode("ascii"))
        carrier = run / f"math-scripts-{label}.8mp2"
        checked([sys.executable, str(ROOT / "tools/pack_flowevo_script.py"),
                 str(source), "--filename", "MATH.py", "--output", str(carrier)],
                run / f"math-scripts-{label}-pack.log")
        flash = run / f"math-scripts-{label}.flash"
        shutil.copyfile(run / "main-direct-third.flash", flash)
        sent = run / f"math-scripts-{label}-sent.state"
        checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier), str(sent)],
                run / f"math-scripts-{label}-send.log")
        records = [item for item in named_records(flash.read_bytes())
                   if item["id"] == 900]
        if (len(records) != 1 or records[0]["filename"] != "MATH.py" or
                records[0]["generation"] != 1 or
                records[0]["data"] != expression.encode("ascii")):
            raise RuntimeError(f"{label}: guest USB changed source bytes")
        scan_sent = run / f"math-scripts-{label}-scanner-sent.state"
        checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
                 "XIPSCAN", str(scan_sent)],
                run / f"math-scripts-{label}-scanner-send.log")
        installed = guest(run, f"math-scripts-{label}-installed", flash, scan_sent,
                          "on wait=300 right right right down down enter wait=300 "
                          "enter wait=500", 800_000_000)
        launched = guest(run, f"math-scripts-{label}-smartpad", flash, installed,
                         "on wait=300 enter wait=300 down down down right right "
                         "enter wait=500", 900_000_000)
        menu = guest(run, f"math-scripts-{label}-menu", flash, launched,
                     "graph wait=300 down down down down down down enter wait=300",
                     700_000_000)
        browser = guest(run, f"math-scripts-{label}-browser", flash, menu,
                        "down down down down down enter wait=500", 900_000_000)
        browser_flash = run / f"math-scripts-{label}-browser.flash"
        shutil.copyfile(flash, browser_flash)
        before = word(browser, browser_flash, data("evo_named_read_calls"),
                      f"{label}-before")
        ran = guest(run, f"math-scripts-{label}-ran", flash, browser,
                    "enter wait=500", 900_000_000)
        shutil.copyfile(flash, run / f"math-scripts-{label}-ran.flash")
        lines = last_lines(run, ran, flash, data, f"math-scripts-{label}")
        exact, separator, approximate = reference.partition("  ~ ")
        if not lines or lines[-1].lower() != exact.lower():
            raise RuntimeError(f"{label}: expected {exact!r}, got {lines!r}")
        guest_approximate = None
        approximate_screen_sha = None
        if separator:
            form_flash = run / f"math-scripts-{label}-form.flash"
            shutil.copyfile(run / f"math-scripts-{label}-ran.flash", form_flash)
            form_state = guest(run, f"math-scripts-{label}-form", form_flash, ran,
                               "up wait=200 trace wait=300", 500_000_000)
            form_lines = last_lines(run, form_state, form_flash, data,
                                    f"math-scripts-{label}-form")
            if not form_lines or form_lines[-1] != approximate:
                raise RuntimeError(f"{label}: expected decimal {approximate!r}, "
                                   f"got {form_lines!r}")
            guest_approximate = form_lines[-1]
            approximate_screen_sha = hashlib.sha256(
                (run / f"archive-xip-math-scripts-{label}-form.png").read_bytes()
            ).hexdigest()
        after = word(ran, flash, data("evo_named_read_calls"), f"{label}-after")
        if after <= before:
            raise RuntimeError(f"{label}: original File menu did not read script")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: native XIP image changed")
        if label == cases[0][0]:
            trace_flash = run / f"math-scripts-{label}-trace.flash"
            shutil.copyfile(browser_flash, trace_flash)
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(browser),
                             "--keys", "enter wait=500", "--max-cycles", "900000000",
                             "--trace-range", f"{native_run:08x}..{native_run + 4:08x}"],
                            run / f"math-scripts-{label}-native-trace.log")
            if f"N {native_run:08x}:" not in trace:
                raise RuntimeError("native FlowCE do_run was not traced")
            active = (word(ran, flash, 0x2009b21c, f"{label}-active-pointer"),
                      word(ran, flash, 0x2009b24c, f"{label}-active-refcount"))
            quit_state = guest(run, f"math-scripts-{label}-quit", flash, ran,
                               "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
            released = (word(quit_state, flash, 0x2009b21c,
                             f"{label}-released-pointer"),
                        word(quit_state, flash, 0x2009b24c,
                             f"{label}-released-refcount"))
            marker = word(quit_state, flash, 0x2009c7bc, f"{label}-quit-marker")
            if active[0] == 0 or released != (0, active[1] - 1) or marker != 0x52535452:
                raise RuntimeError(f"normal Quit failed: {active} -> {released}, {marker:#x}")
            home = guest(run, f"math-scripts-{label}-home", flash, quit_state,
                         "r1c4", 200_000_000)
            reopened = guest(run, f"math-scripts-{label}-reopen", flash, home,
                             "down down down right right enter wait=300", 350_000_000)
            slot = word(reopened, flash, 0x200a75e0, f"{label}-reopened-slot")
            with Image.open(run / f"archive-xip-math-scripts-{label}-reopen.png") as screen:
                pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
            if slot != 0x00674390 or pixels != SMARTPAD_SHA256:
                raise RuntimeError("usual SmartPad did not reopen")
        results[label] = {
            "source": expression, "pinned_host_result": reference,
            "pinned_host_approximate": approximate if separator else None,
            "guest_approximate": guest_approximate,
            "guest_approximate_screen_sha256": approximate_screen_sha,
            "guest_console": lines, "file_reads": after - before,
            "carrier_sha256": hashlib.sha256(carrier.read_bytes()).hexdigest(),
            "screen_sha256": hashlib.sha256(
                (run / f"archive-xip-math-scripts-{label}-ran.png").read_bytes()).hexdigest(),
            "guest_reset_count": 0,
        }
    report = {
        "firmware_version": "7.1.0.4421", "diagnostic_only": True,
        "physical_hardware_tested": False,
        "case_group": args.group,
        "case_subset": args.only,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "guest_delivery": "USB native module -> Archive -> File -> Run Script",
        "native_do_run_address": f"0x{native_run:08x}",
        "native_do_run_traced": True,
        "normal_quit_released_os_allocation": True,
        "usual_smartpad_restored": True,
        "cases": results,
    }
    summary_name = ("math-scripts-summary.json" if args.group == "standard"
                    else f"math-scripts-{args.group}-summary.json")
    if args.only:
        summary_name = f"math-scripts-{args.group}-{args.only}-summary.json"
    (run / summary_name).write_text(
        json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
