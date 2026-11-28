"""Replay multi-line FlowCE scripts and a syntax-error recovery control."""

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
from demo.flowce.validate_flowevo_hardware_launcher import SMARTPAD_SHA256
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"
SCRIPT = b"a:=2;\nb:=3;\na+b"
RESULT_SCREEN_SHA256 = "19dc31b36f9f9570d7fdfe96f313fd44e8251248469ec398a51aa9ceb0b13ecc"
CASES = (("lf", SCRIPT, "2, 3, 5"),
         ("crlf", SCRIPT.replace(b"\n", b"\r\n"), "2, 3, 5"),
         ("missing-separators", b"a:=2\nb:=3\na+b", "Bad Argument Type"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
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
                                         run / f"multiline-{label}.bin"), "little")

    def descriptor(state: pathlib.Path, flash: pathlib.Path,
                   label: str) -> tuple[int, int]:
        raw = dump_state(state, flash, 0x2009b214, 0x2009b250,
                         run / f"multiline-{label}-descriptor.bin")
        return (int.from_bytes(raw[8:12], "little"),
                int.from_bytes(raw[56:60], "little"))

    result = {}
    for label, script, expected in CASES:
        source = run / f"multiline-{label}-source.py"
        source.write_bytes(script)
        carrier = run / f"multiline-{label}.8mp2"
        checked([sys.executable, str(ROOT / "tools/pack_flowevo_script.py"),
                 str(source), "--filename", "MULTI.py", "--output", str(carrier)],
                run / f"multiline-{label}-pack.log")
        flash = run / f"multiline-{label}.flash"
        shutil.copyfile(run / "main-direct-third.flash", flash)
        sent = run / f"multiline-{label}-sent.state"
        checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier),
                 str(sent)], run / f"multiline-{label}-send.log")
        records = [item for item in named_records(flash.read_bytes())
                   if item["id"] == 900]
        if (len(records) != 1 or records[0]["filename"] != "MULTI.py" or
                records[0]["generation"] != 1 or records[0]["data"] != script):
            raise RuntimeError(f"{label}: guest USB changed script bytes")
        scan_sent = run / f"multiline-{label}-scanner-sent.state"
        checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
                 "XIPSCAN", str(scan_sent)], run / f"multiline-{label}-scanner-send.log")
        installed = guest(run, f"multiline-{label}-installed", flash, scan_sent,
                          "on wait=300 right right right down down enter wait=300 "
                          "enter wait=500", 800_000_000)
        launched = guest(run, f"multiline-{label}-smartpad", flash, installed,
                         "on wait=300 enter wait=300 down down down right right "
                         "enter wait=500", 900_000_000)
        menu = guest(run, f"multiline-{label}-menu", flash, launched,
                     "graph wait=300 down down down down down down enter wait=300",
                     700_000_000)
        browser = guest(run, f"multiline-{label}-browser", flash, menu,
                        "down down down down down enter wait=500", 900_000_000)
        browser_flash = run / f"multiline-{label}-browser.flash"
        shutil.copyfile(flash, browser_flash)
        reads_before = word(browser, browser_flash,
                            data("evo_named_read_calls"), f"{label}-reads-before")
        ran = guest(run, f"multiline-{label}-ran", flash, browser,
                    "enter wait=500", 900_000_000)
        lines = last_lines(run, ran, flash, data, f"multiline-{label}")
        if not lines or expected not in lines[-1]:
            raise RuntimeError(f"{label}: script result differs: {lines}")
        reads_after = word(ran, flash, data("evo_named_read_calls"),
                           f"{label}-reads-after")
        if reads_after - reads_before < 1:
            raise RuntimeError(f"{label}: File menu did not read the script")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: script changed the XIP image")
        if label == "lf":
            trace_flash = run / "multiline-lf-trace.flash"
            shutil.copyfile(browser_flash, trace_flash)
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(browser),
                             "--keys", "enter wait=500", "--max-cycles", "900000000",
                             "--trace-range", f"{native_run:08x}..{native_run + 4:08x}"],
                            run / "multiline-lf-native-trace.log")
            if f"N {native_run:08x}:" not in trace:
                raise RuntimeError("multi-line script missed native do_run")
        if label == "missing-separators":
            recovered = guest(run, "multiline-error-recovered", flash, ran,
                              "1 add 1 enter wait=300", 600_000_000)
            recovery_lines = last_lines(run, recovered, flash, data,
                                        "multiline-error-recovered")
            if recovery_lines != ["1+1", "2"]:
                raise RuntimeError(f"calculator did not recover: {recovery_lines}")
            ran = recovered
        else:
            recovery_lines = None
        screenshot = run / f"archive-xip-multiline-{label}-ran.png"
        screen_hash = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        if label != "missing-separators" and screen_hash != RESULT_SCREEN_SHA256:
            raise RuntimeError(f"{label}: multi-line answer screen changed")
        active = descriptor(ran, flash, f"{label}-active")
        quit_state = guest(run, f"multiline-{label}-quit", flash, ran,
                           "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
        released = descriptor(quit_state, flash, f"{label}-released")
        marker = word(quit_state, flash, 0x2009c7bc, f"{label}-quit-marker")
        if active[0] == 0 or released != (0, active[1] - 1) or marker != 0x52535452:
            raise RuntimeError(f"{label}: native Quit did not release OS RAM")
        home = guest(run, f"multiline-{label}-home", flash, quit_state,
                     "r1c4", 200_000_000)
        reopened = guest(run, f"multiline-{label}-reopen", flash, home,
                         "down down down right right enter wait=300", 350_000_000)
        slot = word(reopened, flash, 0x200a75e0, f"{label}-reopened-slot")
        with Image.open(run / f"archive-xip-multiline-{label}-reopen.png") as screen:
            pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
        if slot != 0x00674390 or pixels != SMARTPAD_SHA256:
            raise RuntimeError(f"{label}: usual SmartPad did not reopen")
        result[label] = {"script_hex": script.hex(), "console": lines,
                         "read_calls": reads_after - reads_before,
                         "carrier_sha256": hashlib.sha256(carrier.read_bytes()).hexdigest(),
                         "screen_sha256": screen_hash,
                         "recovery_console": recovery_lines,
                         "os_allocation_active": list(active),
                         "os_allocation_released": list(released),
                         "usual_smartpad_restored": True, "guest_reset_count": 0}
    report = {"firmware_version": "7.1.0.4421", "diagnostic_only": True,
              "physical_hardware_tested": False,
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "native_do_run_address": f"0x{native_run:08x}",
              "native_do_run_traced": True, "cases": result}
    (run / "multiline-script-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
