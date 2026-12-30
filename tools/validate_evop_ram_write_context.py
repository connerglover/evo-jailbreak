"""Compare stock list assignment and a direct EVOP call in disposable RAM.

This diagnostic deliberately repeats the rejected EVOP call only in a pinned
old-slot emulator fixture. It does not produce a calculator-side write API.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from analyze_ram_variable_table import analyze
from audit_launcher_registry import ROOT, audit
from probe_saved_registers import read_saved
from validate_archive_wrap import KEYS, run


STOCK_DIR = ROOT / ".build/ram-list-layout-xuzc_6o0"
OLD_RUNNER = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
REJECTED_CARRIER = ROOT / ".build/evop-ram-store-kv_h0rmd/STORTRY.py"
EXPECTED = {
    STOCK_DIR / "working.flash": "4dd99fc15339b510987b0bf95456a7f296d659f9e5af01cc95cf77fd0dcd97e6",
    OLD_RUNNER: "b990e043799e7b08467420147a5a7dcb1f6086bf378b904d22b7947c4de5ec55",
    REJECTED_CARRIER: "dc3b940d07da36a91c6550a9d719fe8eb40b66f6af7d02f88ce3d20bc668508e",
    STOCK_DIR / "EVLST.8xl2": "1ed446bbe23c5f6bb4d7258c5e924d99b995494b1c270812f3d74281ac796d75",
}


def checked(path: Path) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != EXPECTED[path]:
        raise RuntimeError(f"unmeasured write-context fixture: {path}")
    return data


def protected(flash: bytes) -> bytes:
    return flash[16 + 0x380000:16 + 0x1000000]


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    material = {path: checked(path) for path in EXPECTED}
    output = Path(tempfile.mkdtemp(prefix="evop-ram-write-context-", dir=ROOT / ".build"))
    stock = output / "stock.flash"
    stock.write_bytes(material[STOCK_DIR / "working.flash"])
    stock_before = protected(stock.read_bytes())
    stock_break = output / "stock-break.state"
    stock_report = run(output / "stock-break.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(stock), "--load-state",
                       str(STOCK_DIR / "program.state"), "--keys", KEYS,
                       "--break", "0x0044ba50", "--max-cycles", "800000000",
                       "--save-state", str(stock_break))
    stock_regs = read_saved(cli, bundle, stock, stock_break)["registers"]
    if ("stop: breakpoint pc=0x0044ba50" not in stock_report or
            stock_regs["lr"] != "0x0044c0ef" or
            stock_regs["r1"] != "0x2017d110"):
        raise RuntimeError("stock caller did not reach the measured assignment")
    stock_class = output / "stock-class.state"
    class_report = run(output / "stock-class.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(stock), "--load-state", str(stock_break),
                       "--break", "0x0038ce58", "--max-cycles", "500000",
                       "--save-state", str(stock_class))
    stock_type = read_saved(cli, bundle, stock, stock_class)["registers"]["r9"]
    if "stop: breakpoint pc=0x0038ce58" not in class_report or \
            stock_type != "0x00000006":
        raise RuntimeError("stock source did not classify as a list")
    completed = output / "stock-complete.state"
    stock_result = run(output / "stock-complete.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(stock), "--load-state", str(stock_break),
                       "--max-cycles", "300000", "--save-state", str(completed))
    table = analyze(stock, completed)
    if ("resets: 0 " not in stock_result or
            not any(row["name"] == "EVLST" and row["kind_word"] == "0x00000611"
                    for row in table["named_objects"]) or
            protected(stock.read_bytes()) != stock_before):
        raise RuntimeError("stock list assignment did not complete cleanly")

    evop = output / "evop.flash"
    evop.write_bytes(material[OLD_RUNNER])
    run(output / "send-program.txt", str(sender), str(bundle), str(evop),
        str(REJECTED_CARRIER), "STORTRY", str(output / "program.state"), "--archive")
    list_state = output / "list.state"
    run(output / "send-list.txt", str(sender), str(bundle), str(evop),
        str(STOCK_DIR / "EVLST.8xl2"), "EVLST", str(list_state), "--ram-list-file")
    evop_before = protected(evop.read_bytes())
    evop_break = output / "evop-break.state"
    evop_report = run(output / "evop-break.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(evop), "--load-state", str(list_state),
                      "--keys", "on wait=300 down down down down enter wait=300",
                      "--break", "0x0044ba50", "--max-cycles", "1200000000",
                      "--save-state", str(evop_break))
    evop_regs = read_saved(cli, bundle, evop, evop_break)["registers"]
    if ("stop: breakpoint pc=0x0044ba50" not in evop_report or
            evop_regs["lr"] != "0x2017016b" or
            evop_regs["r1"] != "0x2017d0ec"):
        raise RuntimeError("EVOP caller did not reach the measured assignment")
    evop_class = output / "evop-class.state"
    class_report = run(output / "evop-class.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(evop), "--load-state", str(evop_break),
                       "--break", "0x0038ce58", "--max-cycles", "500000",
                       "--save-state", str(evop_class))
    evop_type = read_saved(cli, bundle, evop, evop_class)["registers"]["r9"]
    if "stop: breakpoint pc=0x0038ce58" not in class_report or \
            evop_type != "0x00000063":
        raise RuntimeError("named metadata slot was not rejected by the OS classifier")
    fault = run(output / "evop-fault.txt", str(cli), "run", str(bundle),
                "--flash-file", str(evop), "--load-state", str(evop_break),
                "--trace-range", "0x0044ba50..0x0044ba70", "--uart",
                "--max-cycles", "300000", "--save-state",
                str(output / "evop-fault.state"))
    if ("0044ba5c: movs r2, #0" not in fault or "SecureFault" not in fault or
            "SFAR:" not in fault or "0x2345545A" not in fault or
            "PC:" not in fault or "0x00100E60" not in fault or
            "resets: 1 " not in fault or protected(evop.read_bytes()) != evop_before):
        raise RuntimeError("EVOP failure changed or did not match the measured fault")
    summary = {
        "stock": {"lr": stock_regs["lr"], "r0": stock_regs["r0"],
                  "r1": stock_regs["r1"], "r2": stock_regs["r2"],
                  "source_type_classifier": stock_type,
                  "reset": False, "live_list_created": True},
        "evop": {"lr": evop_regs["lr"], "r0": evop_regs["r0"],
                 "r1": evop_regs["r1"], "r2": evop_regs["r2"],
                 "source_type_classifier": evop_type,
                 "secure_fault_pc": "0x00100e60", "sfar": "0x2345545a",
                 "reset": True},
        "third_argument_overwritten_at_entry": True,
        "archive_and_signed_images_unchanged": True,
        "scope": "disposable emulator; direct EVOP write rejected, hardware untested",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
