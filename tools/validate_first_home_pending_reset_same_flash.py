"""Emulator-only Reset RAM control from an unfinished first-Home raw install.

The debugger defers one Home callback in guest RAM. The Home state and Archive
flash must remain paired; no physical calculator or persistent patch is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import socket
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import _token, action, SLOTS_AT
from probe_launcher_capacity import read_ram
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, run
from validate_combined_hook_install_guest import HOOK, HOOK_DATA_SHA256, HOOK_HEADER_SHA256, sha
from validate_combined_journal_archive_guest import INNER_AT
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED, inner, model_header
from validate_first_home_raw_three_guest import load_fixture, MARKER


WRAPPER = 0x20171200
GRID_CALLBACK = 0x200e638c
SOURCE_CALLBACK = 0x200a73dc
STOCK_CALLBACK = 0x004d630d
STOCK_PC = STOCK_CALLBACK & ~1
HOME_COUNT = 0x200a74f0
GRID_COUNT = 0x200e6508


def gdb_defer(cli: Path, bundle: Path, flash: Path, before: Path,
              after: Path, wrapper: bytes) -> dict:
    command = [str(cli), "run", str(bundle), "--flash-file", str(flash),
               "--load-state", str(before), "--gdb", "0", "--save-state", str(after)]
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        announcement = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", announcement)
        if not match:
            raise RuntimeError(f"GDB startup failed: {announcement!r}")
        with socket.create_connection(("127.0.0.1", int(match[1])), timeout=10) as sock:
            sock.settimeout(10)

            def memory(address: int, size: int) -> bytes:
                raw = rsp_packet(sock, f"m{address:08x},{size:x}")
                if len(raw) != size * 2:
                    raise RuntimeError(f"short GDB read at 0x{address:08x}: {raw!r}")
                return bytes.fromhex(raw)

            pc_raw = rsp_packet(sock, "pf")
            if len(pc_raw) != 8:
                raise RuntimeError(f"short GDB PC read: {pc_raw!r}")
            pc = int.from_bytes(bytes.fromhex(pc_raw), "little")
            old = {"pc": pc,
                   "marker": int.from_bytes(memory(MARKER, 4), "little"),
                   "grid_callback": int.from_bytes(memory(GRID_CALLBACK, 4), "little"),
                   "source_callback": int.from_bytes(memory(SOURCE_CALLBACK, 4), "little"),
                   "home_count": int.from_bytes(memory(HOME_COUNT, 2), "little"),
                   "grid_count": int.from_bytes(memory(GRID_COUNT, 2), "little"),
                   "wrapper_match": memory(WRAPPER, len(wrapper)) == wrapper}
            if old != {"pc": WRAPPER, "marker": 0,
                       "grid_callback": WRAPPER + 1,
                       "source_callback": WRAPPER + 1,
                       "home_count": 17, "grid_count": 17,
                       "wrapper_match": True}:
                raise RuntimeError(f"wrapper breakpoint RAM preflight differs: {old}")

            writes = ((MARKER, (1).to_bytes(4, "little")),
                      (GRID_CALLBACK, STOCK_CALLBACK.to_bytes(4, "little")),
                      (SOURCE_CALLBACK, STOCK_CALLBACK.to_bytes(4, "little")))
            for address, value in writes:
                if rsp_packet(sock, f"M{address:08x},4:{value.hex()}") != "OK":
                    raise RuntimeError(f"GDB refused RAM-only write 0x{address:08x}")
                if memory(address, 4) != value:
                    raise RuntimeError(f"RAM-only readback differs at 0x{address:08x}")
            if rsp_packet(sock, f"Pf={STOCK_PC.to_bytes(4, 'little').hex()}") != "OK":
                raise RuntimeError("GDB refused stock callback PC write")
            new_pc = int.from_bytes(bytes.fromhex(rsp_packet(sock, "pf")), "little")
            if new_pc != STOCK_PC:
                raise RuntimeError(f"stock callback PC readback differs: 0x{new_pc:08x}")
            if rsp_packet(sock, "D") != "OK":
                raise RuntimeError("GDB detach failed")
        if process.wait(timeout=10) or not after.is_file():
            raise RuntimeError("GDB session did not save deferred state")
        return old
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def pending_reset(output: Path, flash: Path, home: Path, pending: bytes,
                  expected: bytes, cli: Path, bundle: Path) -> dict:
    steps = (("memory", "wait=2500 2nd toggle wait=500", 850000000, 0),
             ("reset-menu", "7 wait=500", 300000000, 0),
             ("confirm", "1 wait=500", 300000000, 0),
             ("cleared", "2 wait=1000", 600000000, 1),
             ("home", "enter wait=300", 300000000, 1))
    prior = home
    for name, keys, cycles, resets in steps:
        state = output / f"reset-{name}.state"
        screen = output / f"reset-{name}.png"
        report = run(output / f"reset-{name}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(prior),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(state), "--screenshot", str(screen))
        if f"resets: {resets} " not in report:
            raise RuntimeError(f"{name}: guest reset count differs: {report}")
        wanted = expected if name == "home" else pending
        if flash.read_bytes()[PERSISTENT] != wanted[PERSISTENT]:
            raise RuntimeError(f"{name}: persistent bytes differ from exact stages/slots")
        prior = state
    ram = read_ram(cli, bundle, flash, prior,
                   {"source_count": (HOME_COUNT, 2), "marker": (MARKER, 4)})
    home_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
    if home_hash != HOME_SHA256:
        raise RuntimeError(f"post-reset Home screenshot differs: {home_hash}")
    return {"one_guest_reset": True,
            "home_source": ram["source_count"].hex(),
            "marker": int.from_bytes(ram["marker"], "little"),
            "home_screen_sha256": home_hash}


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True,
                        help="complete output directory from validate_first_home_raw_three_guest.py")
    parser.add_argument("--case", choices=("progress1", "torn1"), default="progress1")
    args = parser.parse_args()
    fixture = args.fixture.resolve()
    source = (fixture / "host-seeded-before-boot.flash").read_bytes()
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if (sha(hook_data), sha(hook_header)) != (HOOK_DATA_SHA256, HOOK_HEADER_SHA256):
        raise RuntimeError("pinned GCFIXC hook differs")
    seeded, manifest, journal_data, digest, targets, _, _, _ = load_fixture(
        fixture, hook_data, hook_header)
    if seeded != source:
        raise RuntimeError("saved fixture source differs")
    wrapper = (fixture / "final/wrapper-build/payload.bin").read_bytes()
    if not 0 < len(wrapper) <= 112:
        raise RuntimeError("saved wrapper length differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if not cli.is_file():
        raise RuntimeError("emulator CLI missing")
    output = Path(tempfile.mkdtemp(prefix="pending-reset-same-flash-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    image = bytearray(seeded)
    address, part = targets[0]
    image[16+address:16+address+len(part)] = part
    slot = journal_data + INNER_AT + SLOTS_AT
    image[16+slot:16+slot+8] = _token(digest, 0)
    if args.case == "torn1":
        address, part = targets[1]
        image[16+address:16+address+len(part)] = part
        second = slot + 8
        image[16+second:16+second+4] = _token(digest, 1)[:4]
    pending = bytes(image)
    flash = output / "pending.flash"
    flash.write_bytes(pending)
    before = output / "wrapper.state"
    report = run(output / "wrapper.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--break", f"{WRAPPER:08x}",
                 "--max-cycles", "700000000", "--save-state", str(before))
    if (f"stop: breakpoint pc=0x{WRAPPER:08x}" not in report or
            "resets: 0 " not in report or
            flash.read_bytes()[PERSISTENT] != pending[PERSISTENT]):
        raise RuntimeError(f"pending cold boot did not stop intact at wrapper: {report}")
    pre_gdb_flash = flash.read_bytes()
    deferred = output / "deferred.state"
    preflight = gdb_defer(cli, bundle, flash, before, deferred, wrapper)
    if flash.read_bytes() != pre_gdb_flash:
        raise RuntimeError("GDB RAM-only control changed flash")
    home = output / "pending-home.state"
    screen = output / "pending-home.png"
    home_report = run(output / "pending-home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(deferred),
                      "--keys", "wait=300", "--max-cycles", "700000000",
                      "--save-state", str(home), "--screenshot", str(screen))
    if ("resets: 0 " not in home_report or "stop: cycle-limit" not in home_report or
            flash.read_bytes()[PERSISTENT] != pending[PERSISTENT]):
        raise RuntimeError(f"deferred Home changed flash/reset: {home_report}")
    if hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("deferred pending Home screenshot differs")
    ram = read_ram(cli, bundle, flash, home,
                   {"marker": (MARKER, 4), "grid_callback": (GRID_CALLBACK, 4),
                    "source_callback": (SOURCE_CALLBACK, 4),
                    "source_count": (HOME_COUNT, 2)})
    actual_ram = {key: int.from_bytes(value, "little") for key, value in ram.items()}
    if actual_ram != {"marker": 1, "grid_callback": STOCK_CALLBACK,
                      "source_callback": STOCK_CALLBACK, "source_count": 17}:
        raise RuntimeError(f"deferred Home RAM differs: {actual_ram}")
    journal_header = next(r.header for r in entries(pending) if r.name == "EVJOUR")
    progress, _ = action(inner(pending, journal_data),
                         model_header(pending[16+journal_header:16+journal_header+44]),
                         manifest, hook_data, hook_header, pending)
    if progress.completed != 1:
        raise RuntimeError(f"pending journal progress differs: {progress.completed}")
    expected = bytearray(pending)
    for index in (1, 2):
        address, part = targets[index]
        expected[16+address:16+address+len(part)] = part
        at = slot + index*8
        expected[16+at:16+at+8] = _token(digest, index)
    reset = pending_reset(output, flash, home, pending, bytes(expected), cli, bundle)
    after = flash.read_bytes()
    if (not reset["one_guest_reset"] or after[PERSISTENT] != bytes(expected)[PERSISTENT]
            or after[SIGNED] != seeded[SIGNED] or reset["home_source"] != "1100"
            or reset["marker"] != 85):
        raise RuntimeError("pending Reset RAM did not produce exact progress3 flash/Home")
    completed, _ = action(inner(after, journal_data),
                          model_header(after[16+journal_header:16+journal_header+44]),
                          manifest, hook_data, hook_header, after)
    if completed.completed != 3:
        raise RuntimeError(f"post-reset journal progress differs: {completed.completed}")
    result = {"scope": "host-seeded emulator-only same-flash pending Reset RAM control",
              "case": args.case, "preflight": preflight,
              "pending_home_flash_sha256": hashlib.sha256(pending).hexdigest(),
              "pending_home_ram": actual_ram, "pending_progress": 1,
              "one_expected_reset": True, "post_progress": 3,
              "persistent_exact": True, "signed_exact": True,
              "home_source": reset["home_source"], "hardware": False,
              "guest_installer": False, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)
    return result


if __name__ == "__main__":
    main()
