"""Confirm a corrupt guest-transferred group stops before later flash blocks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries, python_source
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run

SOURCE = ROOT / ".build/guest-grouped-bundle-o7d10955"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="guest-grouped-corrupt-", dir=ROOT / ".build"))
    before = bytearray((SOURCE / "transferred.flash").read_bytes())
    entry = next(e for e in entries(before) if e.name == "EVSB" and e.status == 255)
    source = python_source(before, entry)
    marker = source.index(b"PAYLOAD = b'") + len(b"PAYLOAD = b'")
    at = 16 + entry.data + 25 + len(entry.name) + marker + 2
    before[at] = ord("1") if before[at] != ord("1") else ord("2")
    free = host_chain(before)[2]
    target = free - 6144
    if before[16 + target:16 + free] != b"\xff" * 6144:
        raise RuntimeError("source staging is not erased")
    flash = output / "working.flash"
    flash.write_bytes(before)
    state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    result_ram = read_ram(cli, bundle, flash, state,
                          {"marker": (0x2014065c, 4)})
    changed = [address for address in range(0x380000, 0x1000000)
               if before[16 + address] != after[16 + address]]
    data = (SOURCE / "bundle/GCFIXC.data.bin").read_bytes()
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
            int.from_bytes(result_ram["marker"], "little") != 0x67 or
            after[16 + target:16 + target + 1536] != data[:1536] or
            after[16 + target + 1536:16 + free] != b"\xff" * (6144 - 1536) or
            not changed or min(changed) < target or max(changed) >= target + 1536 or
            any(e.name == "GCFIXC" for e in entries(after))):
        raise RuntimeError("corrupt EVSB changed a later group or activated the record")
    result = {"output": str(output), "corrupt_module": "EVSB",
              "first_group_written": True, "later_groups_erased": True,
              "new_record_absent": True, "changed_bytes": len(changed),
              "home_screen_match": True, "resets": 0,
              "scope": "disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
