"""Compare an OS-transferred eight-letter Python record with the save format."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import zlib

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from probe_evop_archive_record import GC_DONE_PIXELS, GC_MENU_PIXELS, screen_pixels
from probe_evop_runner import boot
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
SAVES = (("SAVETSTA", 1, b"\x11"), ("SAVETSTB", 2, b"\x22"))


def expected_record(name: str, sequence: int, value: bytes) -> tuple[bytes, bytes, bytes]:
    line = (f"#EVS1:{sequence:08x}:{len(value):02x}:"
            f"{zlib.crc32(value):08x}:{value.hex()}\n").encode("ascii")
    while (26 + len(name) + len(line) + 1) & 3:
        line += b" "
    data, header = encode(name, line)
    return data, header, line.replace(b"\n", b"\r\n")


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="python-name8-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE_FLASH, flash)
    expected = {}
    for name, sequence, value in SAVES:
        data, header, source = expected_record(name, sequence, value)
        expected[name] = (data, header, source)
        script = output / f"{name}.py"
        script.write_bytes(source)
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(script), name, str(output / f"sent-{name}.state"), "--archive")
    transferred = flash.read_bytes()
    comparisons = {}
    for name, (data, header, source) in expected.items():
        matches = [entry for entry in entries(transferred) if entry.name == name]
        if len(matches) != 1:
            raise RuntimeError(f"OS did not store {name}")
        entry = matches[0]
        actual_data = transferred[16 + entry.data:16 + entry.header]
        actual_header = transferred[16 + entry.header:16 + entry.header + 44]
        comparisons[name] = {"source_bytes": len(source),
                             "os_record_length": entry.length,
                             "host_record_length": len(data),
                             "data_matches_host": actual_data == data,
                             "header_matches_host": actual_header == header}
    cold = boot(output, "home", cli, bundle, flash)
    menu = run(output / "menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(cold),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(output / "menu.state"),
               "--screenshot", str(output / "menu.png"))
    at_menu = "resets: 0 " in menu and screen_pixels(output / "menu.png") == GC_MENU_PIXELS
    completed = False
    if at_menu:
        done = run(output / "done.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(output / "menu.state"),
                   "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                   "--save-state", str(output / "done.state"),
                   "--screenshot", str(output / "done.png"))
        completed = "resets: 0 " in done and screen_pixels(output / "done.png") == GC_DONE_PIXELS
    summary = {"records": comparisons,
               "gc_menu_opened": at_menu,
               "gc_completed": completed,
               "scope": "disposable emulator; OS USB transfer control",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
