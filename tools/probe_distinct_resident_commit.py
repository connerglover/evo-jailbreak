"""Emulator-only control for a distinct-name two-active-record commit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, run


SOURCE = ROOT / ".build/guest-resident-upgrade-x3l2ikok/working.flash"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="distinct-resident-commit-",
                                   dir=ROOT / ".build"))
    original = SOURCE.read_bytes()
    two = [e for e in entries(original)
           if e.name == "GCFIXB" and e.status == 255]
    if sorted(e.length for e in two) != [4096, 12288]:
        raise RuntimeError("source is not the two-active-record window")
    new = next(e for e in two if e.length == 12288)
    stub, _ = compile_payload(ROOT / "payload/archive_gc_stack_relocator.S",
                              output / "strict-stub",
                              ("EVO_GC_STUB_GCFIXD=1",))
    if len(stub) > 72:
        raise RuntimeError("strict GCFIXD stub exceeds its slot")
    candidate = bytearray(original)
    candidate[16 + new.data + 20:16 + new.data + 28] = b"GCFIXD\0\0"
    candidate[16 + new.data + 32:16 + new.data + 104] = \
        stub + b"\xff" * (72 - len(stub))
    struct.pack_into("<8H", candidate, 16 + new.header + 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXD"), 0, 0)
    if (len([e for e in entries(candidate)
             if e.name == "GCFIXD" and e.status == 255]) != 1 or
            len([e for e in entries(candidate)
                 if e.name == "GCFIXB" and e.status == 255]) != 1):
        raise RuntimeError("distinct-name fixture is malformed")
    flash = output / "working.flash"
    flash.write_bytes(candidate)
    home_state = output / "home.state"
    home_screen = output / "home.png"
    home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(home_state),
                      "--screenshot", str(home_screen))
    home_ok = ("resets: 0 " in home_report and
               digest(home_screen) == HOME_SHA256 and
               flash.read_bytes()[16 + 0x380000:16 + 0x1000000] ==
               candidate[16 + 0x380000:16 + 0x1000000])
    apps_screen = output / "apps.png"
    apps_report = run(output / "apps.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(home_state),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    apps_ok = ("resets: 0 " in apps_report and
               digest(apps_screen) == FIXED_APPS_LIST_SHA256)
    result = {"output": str(output), "strict_stub_bytes": len(stub),
              "home_ok": home_ok, "apps_list_ok": apps_ok,
              "signed_images_unchanged":
                  flash.read_bytes()[16 + 0x380000:16 + 0x680000] ==
                  original[16 + 0x380000:16 + 0x680000],
              "scope": "host-patched disposable emulator control"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))
    if not home_ok or not apps_ok:
        raise RuntimeError("strict distinct-name commit window failed")


if __name__ == "__main__":
    main()
