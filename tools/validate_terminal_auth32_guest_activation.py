"""Verify first-Home activation from guest-installed E, journal, and C.

The input is the saved flash immediately after both terminal intent words were
written by guest programs. Every emulator case receives a separate copy; this
validator never writes the input, the physical calculator, or emulator source.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import tempfile
import zlib

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import action, binding
from probe_launcher_capacity import read_ram
from probe_terminal_authenticated_activation import refusal_case
from probe_terminal_authenticated_first_home import MARKER, PERSISTENT, SIGNED
from validate_archive_wrap import run
from validate_combined_hook_install_guest import sha
from validate_combined_journal_two_stage_resume_guest import inner, model_header
from validate_evop_home18_persistent_guest import assert_home, guest_run
from validate_fallback_combined_v2_postflight import reset_ram


SOURCE_SHA256 = "93f509a960ae7b765828b729200d9752c7e001c92fd8577916bfe21648920b31"


def exact_magic(before: bytes, after: bytes, header: int) -> None:
    lo, hi = 16 + header, 16 + header + 4
    if (before[lo:hi] != b"\xff" * 4 or after[lo:hi] != b"2TE#" or
            before[PERSISTENT.start:lo] != after[PERSISTENT.start:lo] or
            before[hi:PERSISTENT.stop] != after[hi:PERSISTENT.stop] or
            before[SIGNED] != after[SIGNED]):
        raise RuntimeError("first Home did not write exactly C header magic")


def main(source_path: Path, plan_dir: Path) -> dict:
    source_path = source_path.resolve()
    if not source_path.is_relative_to((ROOT / ".build").resolve()):
        raise RuntimeError("guest source must be a saved .build flash image")
    source = source_path.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("saved guest-produced terminal image fingerprint differs")
    plan = json.loads((plan_dir / "summary.json").read_text("utf-8"))
    if plan.get("activation") != "authenticated first-Home magic writer":
        raise RuntimeError("plan is not activation-bound")
    data = (plan_dir / "GCFIXC.data.bin").read_bytes()
    header_data = (plan_dir / "GCFIXC.header.bin").read_bytes()
    manifest = json.loads((plan_dir / "stages/manifest.json").read_text("utf-8"))
    digest, targets = binding(manifest, data, header_data)
    if (digest.hex() != plan["journal"]["digest"] or len(targets) != 43 or
            sha(data) != plan["hook_data_sha256"]):
        raise RuntimeError("C/journal binding differs from activation plan")
    c_header = plan["replacement_c"]["header"]
    if targets[42] != (c_header, b"2TE#"):
        raise RuntimeError("terminal target is not C header magic")
    journal, = (r for r in entries(source) if r.name == "EVJOUR" and r.status == 255)
    fallback, = (r for r in entries(source) if r.name == "GCFIXE" and r.status == 255)
    if ((journal.data, journal.header) !=
            (plan["journal"]["data"], plan["journal"]["header"]) or
            (fallback.data, fallback.header, fallback.length) !=
            (plan["fallback_e"]["data"], plan["fallback_e"]["header"], 32768)):
        raise RuntimeError("guest E/journal layout differs from activation plan")
    model_head = model_header(source[16 + journal.header:16 + journal.header + 44])
    progress, state = action(inner(source, journal.data), model_head,
                             manifest, data, header_data, source)
    if (progress.completed, progress.pending, state) != (42, "terminal-intent", "erased"):
        raise RuntimeError("guest source is not complete terminal intent")

    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="terminal-auth32-guest-activation-",
                                   dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    flash, home = output / "valid.flash", output / "valid-home.state"
    flash.write_bytes(source)
    report = run(output / "valid-home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(home),
                 "--screenshot", str(output / "valid-home.png"))
    activated = flash.read_bytes()
    if "resets: 0 " not in report:
        raise RuntimeError("activation cold boot reset")
    exact_magic(source, activated, c_header)
    first_home_ram = read_ram(cli, bundle, flash, home,
                              {"source": (0x200a74f0, 2),
                               "grid": (0x200e6508, 2)})
    if first_home_ram != {"source": b"\x11\0", "grid": b"\x11\0"}:
        raise RuntimeError("fallback E did not keep first Home visible")
    progress, state = action(inner(activated, journal.data), model_head,
                             manifest, data, header_data, activated)
    if (progress.completed, progress.pending, state) != (43, "done", "done"):
        raise RuntimeError("autonomous activation did not complete journal")
    stable_home, _ = guest_run(output, "activated-cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, stable_home)
    if flash.read_bytes()[PERSISTENT] != activated[PERSISTENT]:
        raise RuntimeError("second cold boot changed persistent flash")
    reset_home = reset_ram(output, cli, bundle, flash, stable_home, "valid")
    if flash.read_bytes()[PERSISTENT] != activated[PERSISTENT]:
        raise RuntimeError("Reset RAM changed activation flash")
    ram = read_ram(cli, bundle, flash, reset_home,
                   {"marker": (MARKER, 4)})
    if ram["marker"] != b"\0" * 4:
        raise RuntimeError("Reset RAM left a stale activation marker")

    journal_inner = journal.data + 36
    bad_token = bytearray(source)
    bad_token[16 + journal_inner + 64 + 5 * 8] ^= 1
    bad_binding = bytearray(source)
    bad_binding[16 + journal_inner + 16] ^= 1
    struct.pack_into("<I", bad_binding, 16 + journal_inner + 48,
                     zlib.crc32(bad_binding[16 + journal_inner:16 + journal_inner + 48]))
    refusals = {
        "bad_token": refusal_case(output, "bad-token", bytes(bad_token),
                                  0xb5, cli, bundle),
        "bad_binding": refusal_case(output, "bad-binding", bytes(bad_binding),
                                    0xb4, cli, bundle),
    }
    result = {
        "scope": "guest-installed activation-bound E+EVJRNL2+C; emulator only",
        "input_flash": str(source_path), "input_sha256": sha(source),
        "plan": str(plan_dir), "journal_digest": digest.hex(),
        "autonomous_first_home_magic": True, "host_or_python_magic_stage": False,
        "exact_persistent_delta_bytes": 4, "magic_address": c_header,
        "guest_resets_on_cold": 0, "first_home_fallback_17_tiles": True,
        "second_cold_activated_18_tiles": True, "reset_ram_home": True,
        "post_reset_marker": int.from_bytes(ram["marker"], "little"),
        "signed_unchanged": True, "refusals": refusals,
        "output": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    main(args.source, args.plan)
