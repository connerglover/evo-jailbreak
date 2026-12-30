"""Pin the App key path after OS allocation without name assignment."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_saved_registers import read_saved
import probe_evop_ram_temp_create as base
from validate_archive_wrap import HOME_SHA256, run


def main() -> None:
    fixture = base.SOURCE_FLASH.read_bytes()
    if hashlib.sha256(fixture).hexdigest() != base.SOURCE_SHA256:
        raise RuntimeError("pinned v5 fixture changed")
    source = base.PROBE
    call = "(void)assign(target + 1, slot, 0u);"
    if source.count(call) != 1:
        raise RuntimeError("assignment call changed")
    source = source.replace(call, "(void)assign; (void)target; (void)slot; return 1;")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-allocate-key-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(fixture)
    c_file = output / "allocate.c"
    c_file.write_text(source, encoding="ascii")
    carrier = output / "LALLOC.py"
    build(c_file, output / "LALLOC.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash), str(carrier),
        "LALLOC", str(output / "sent.state"), "--archive")
    protected = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    active = output / "active.state"
    opened = run(output / "launch.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(output / "sent.state"),
                 "--keys", base.LAUNCH_KEYS, "--max-cycles", "1200000000",
                 "--save-state", str(active))
    key = output / "key.state"
    pressed = run(output / "key.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state", str(active),
                  "--keys", "yequ wait=300", "--break", "0x20173000",
                  "--max-cycles", "400000000", "--save-state", str(key))
    token = None
    home = False
    if "stop: breakpoint pc=0x20173000" in pressed:
        token = read_saved(cli, bundle, flash, key)["registers"]["r9"]
        screen = output / "after.png"
        continued = run(output / "after.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(flash), "--load-state", str(key),
                        "--max-cycles", "400000000", "--screenshot", str(screen))
        home = ("resets: 0 " in continued and
                hashlib.sha256(screen.read_bytes()).hexdigest() == HOME_SHA256)
    result = {
        "launch_no_reset": "resets: 0 " in opened,
        "key_no_reset": "resets: 0 " in pressed,
        "key_reached_evop_entry": token is not None,
        "key_token": token,
        "home_after_key": home,
        "protected_flash_unchanged": flash.read_bytes()[16 + 0x380000:16 + 0x1000000] == protected,
        "scope": "disposable emulator only; OS-owned allocation without assignment",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not all((result["launch_no_reset"], result["key_no_reset"],
                result["key_reached_evop_entry"], token == "0x0000e0c8",
                home, result["protected_flash_unchanged"])):
        raise RuntimeError("OS allocation changed App key path")


if __name__ == "__main__":
    main()
