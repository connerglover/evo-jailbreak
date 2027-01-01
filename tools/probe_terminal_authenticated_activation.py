"""Host-seeded emulator control for a fully guarded first-Home magic write.

This is not a guest installer or a hardware payload. It rebuilds the EVJRNL2
binding around an experimental activation wrapper, then cold-boots copies.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from probe_saved_registers import read_saved
from probe_terminal_authenticated_first_home import (
    HOOK, MARKER, PERSISTENT, SIGNED, prepare_activation,
)
from probe_terminal_distinct_fallback import cold
from validate_archive_wrap import run
from validate_combined_hook_install_guest import sha


def refusal_case(output: Path, label: str, source: bytes,
                 expected_marker: int,
                 cli: Path, bundle: Path) -> dict:
    before = bytes(source)
    boot = cold(output, label, before, cli, bundle)
    flash = output / f"{label}.flash"
    after = flash.read_bytes()
    ram = read_ram(cli, bundle, flash, output / f"{label}.state",
                   {"marker": (MARKER, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    if after[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError(f"{label}: refusal changed persistent flash")
    if (boot["guest_resets"] != 0 or marker != expected_marker or
            after[SIGNED] != before[SIGNED]):
        raise RuntimeError(f"{label}: reset, marker, or signed image differs")
    return {"marker": marker, "guest_resets": boot["guest_resets"],
            "magic_written": False,
            "screen_sha256": boot["screen_sha256"],
            "persistent_before_sha256": sha(before[PERSISTENT]),
            "persistent_after_sha256": sha(after[PERSISTENT])}


def valid_case(output: Path, source: bytes, c_header: int,
               cli: Path, bundle: Path) -> dict:
    flash = output / "valid.flash"
    flash.write_bytes(source)
    state = output / "valid-entry.state"
    report = run(output / "valid-entry.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--break", "0x001038a8", "--max-cycles", "700000000",
                 "--save-state", str(state))
    if ("stop: breakpoint pc=0x001038a8" not in report or
            "resets: 0 " not in report or flash.read_bytes()[PERSISTENT] != source[PERSISTENT]):
        raise RuntimeError("valid case did not reach flash writer without change")
    regs = read_saved(cli, bundle, flash, state)["registers"]
    if (int(regs["r0"], 16) != c_header or regs["r2"] != "0x00000004" or
            int(regs["r1"], 16) % 4):
        raise RuntimeError("flash-write target, length, or source alignment differs")
    ram = read_ram(cli, bundle, flash, state,
                   {"source": (int(regs["r1"], 16), 4),
                    "target": (c_header, 4)})
    if ram != {"source": b"2TE#", "target": b"\xff" * 4}:
        raise RuntimeError("flash-write source or erased target differs")
    continued = run(output / "valid-continued.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(flash), "--load-state", str(state),
                    "--keys", "wait=300", "--max-cycles", "350000000",
                    "--screenshot", str(output / "valid-continued.png"))
    after = flash.read_bytes()
    lo, hi = 16 + c_header, 16 + c_header + 4
    if ("resets: 0 " not in continued or after[lo:hi] != b"2TE#" or
            source[PERSISTENT.start:lo] != after[PERSISTENT.start:lo] or
            source[hi:PERSISTENT.stop] != after[hi:PERSISTENT.stop] or
            source[SIGNED] != after[SIGNED]):
        raise RuntimeError("valid case changed more than exact C magic or reset")
    return {"breakpoint_before_write": True, "target": c_header,
            "source_word": ram["source"].hex(), "guest_resets": 0,
            "magic_written": True,
            "persistent_before_sha256": sha(source[PERSISTENT]),
            "persistent_after_sha256": sha(after[PERSISTENT])}


def main(hook_dir: Path = HOOK) -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="terminal-auth-activation-",
                                   dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    valid, info = prepare_activation(output / "builder", hook_dir=hook_dir)
    c_header = info["c_header"]
    if valid[16 + c_header:16 + c_header + 4] != b"\xff" * 4:
        raise RuntimeError("new C magic was not erased")
    journal = info["journal_data"] + 36
    bad_token = bytearray(valid)
    bad_token[16 + journal + 64 + 5 * 8] ^= 1
    bad_binding = bytearray(valid)
    bad_binding[16 + journal + 16] ^= 1
    # CRC must match the changed immutable prefix so the binding guard runs.
    import struct, zlib
    struct.pack_into("<I", bad_binding, 16 + journal + 48,
                     zlib.crc32(bad_binding[16 + journal:16 + journal + 48]))
    cases = {
        "valid": valid_case(output, valid, c_header, cli, bundle),
        "bad-token": refusal_case(output, "bad-token", bytes(bad_token),
                                  0xb5, cli, bundle),
        "bad-binding": refusal_case(output, "bad-binding", bytes(bad_binding),
                                    0xb4, cli, bundle),
    }
    activated = cold(output, "activated-cold",
                     (output / "valid.flash").read_bytes(), cli, bundle)
    if (activated["guest_resets"] != 0 or
            activated["home_source"] != "1200" or
            activated["home_grid"] != "1200"):
        raise RuntimeError("activated C did not own the cold Home")
    result = {"scope": "host-seeded authenticated first-Home magic write; emulator only",
              "output": str(output), "hook_dir": str(hook_dir),
              "hook_data_sha256": sha((hook_dir / "GCFIXC.data.bin").read_bytes()),
              "geometry": info, "cases": cases,
              "activated_cold": activated,
              "guest_install": False, "hardware": False}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hook-dir", type=Path, default=HOOK)
    main(parser.parse_args().hook_dir)
