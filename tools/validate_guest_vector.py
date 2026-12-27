"""Guest-install an Archive boot hook that chains SysTick after RAM resets.

Requires validate_boot_persistence.py evidence. Emulator only; the fixed RAM
vector location and boot stack layout have not been checked on hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import socket
import struct
import subprocess
import tempfile
from pathlib import Path

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, KEYS, run


HEADER = 0x00FFFFD4
LENGTH = 512
START = HEADER - LENGTH
ENTRY = START + 112
APP = START + 368
TICK = START + 448


def inspect(cli: Path, bundle: Path, flash: Path, state: Path) -> tuple[int, int, int]:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not match:
            raise RuntimeError(f"GDB startup failed: {line}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            count = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m20140500,4")), "little")
            vtor = int.from_bytes(bytes.fromhex(rsp_packet(sock, "me000ed08,4")), "little")
            vector = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m2014003c,4")), "little")
            rsp_packet(sock, "D")
        process.wait(timeout=5)
        return count, vtor, vector
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    summary = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if not summary.get("index0_valid_in_app_enumerator"):
        parser.error("input evidence does not establish the index-0 record")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")
    output = Path(tempfile.mkdtemp(prefix="guest-vector-", dir=source))
    hook, hook_disassembly = compile_payload(ROOT / "payload/archive_boot_vector.S", output / "hook-build")
    tick, tick_disassembly = compile_payload(ROOT / "payload/systick_chain.S", output / "tick-build")
    app, app_disassembly = compile_payload(ROOT / "payload/archive_app_probe.c", output / "app-build")
    for name, disassembly in (("hook", hook_disassembly), ("tick", tick_disassembly),
                              ("app", app_disassembly)):
        (output / f"{name}-disassembly.txt").write_text(disassembly, encoding="utf-8")
    if (len(hook) > 368 - 112 or len(app) > 448 - 368 or len(tick) > LENGTH - 448
            or APP != 0x00FFFF44 or TICK != 0x00FFFF94):
        raise RuntimeError("Archive payloads overlap")
    old = (source / "slot0-guest.flash").read_bytes()
    old_data = old[16 + HEADER - 384:16 + HEADER]
    old_header = bytearray(old[16 + HEADER:16 + HEADER + 44])
    if (len(old_data) != 384 or old_header[:4] != b"2TE#"
            or struct.unpack_from("<I", old_header, 16)[0] != 384):
        raise RuntimeError("unexpected parent Archive record")
    data = bytearray(b"\xff" * LENGTH)
    data[:112] = old_data[:112]
    struct.pack_into("<I", data, 104, ENTRY | 1)
    data[112:112 + len(hook)] = hook
    data[368:368 + len(app)] = app
    data[448:448 + len(tick)] = tick
    struct.pack_into("<I", old_header, 16, LENGTH)
    record = data + old_header
    encoded = "\n".join("    .byte " + ",".join(f"0x{x:02x}" for x in record[i:i + 16])
                        for i in range(0, len(record), 16))
    template = (ROOT / "payload/archive_direct_forge.S.in").read_text(encoding="utf-8")
    installer = output / "installer.S"
    installer.write_text(template.replace("@TARGET@", f"0x{START:08x}")
                         .replace("@SIZE@", str(len(record)))
                         .replace("@RECORD_BYTES@", encoded), encoding="utf-8")
    program = output / "SLOTVEC.py"
    run(output / "build.txt", "python", str(ROOT / "tools/build.py"),
        str(installer), "--output", str(program))
    flash = output / "guest.flash"
    shutil.copyfile(source / "baseline.flash", flash)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "SLOTVEC", str(sent))
    installed = run(output / "install.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(flash), "--load-state", str(sent),
                    "--keys", KEYS, "--max-cycles", "650000000")
    if ("resets: 0" not in installed or "stop: cycle-limit" not in installed
            or flash.read_bytes()[16 + START:16 + HEADER + 44] != record):
        raise RuntimeError("guest did not install the exact vector boot record")
    cold_flash = output / "cold.flash"
    shutil.copyfile(flash, cold_flash)
    state, screen = output / "home.state", output / "home.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--save-state", str(state), "--screenshot", str(screen))
    if ("resets: 0" not in cold or "stop: cycle-limit" not in cold
            or hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("guest vector hook did not return to stock Home")
    count, vtor, vector = inspect(cli, bundle, cold_flash, state)
    if count < 100 or vtor != 0x20140000 or vector != TICK | 1:
        raise RuntimeError(f"guest vector setup failed: {count}, {vtor:#x}, {vector:#x}")
    repeat_flash = output / "repeat.flash"
    shutil.copyfile(cold_flash, repeat_flash)
    repeat_state, repeat_screen = output / "repeat.state", output / "repeat.png"
    repeated = run(output / "repeat.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(repeat_flash), "--max-cycles", "700000000",
                   "--save-state", str(repeat_state), "--screenshot", str(repeat_screen))
    if ("resets: 0" not in repeated or "stop: cycle-limit" not in repeated
            or hashlib.sha256(repeat_screen.read_bytes()).hexdigest() != HOME_SHA256
            or repeat_flash.read_bytes()[16 + START:16 + HEADER + 44] != record):
        raise RuntimeError("guest vector hook did not survive another fresh boot")
    repeat_count, repeat_vtor, repeat_vector = inspect(
        cli, bundle, repeat_flash, repeat_state)
    if repeat_count < 100 or repeat_vtor != 0x20140000 or repeat_vector != TICK | 1:
        raise RuntimeError("repeated boot did not reinstall the SysTick chain")
    result = {"guest_installed_vector": True, "fresh_boot_systick_entries": count,
              "repeat_fresh_boot_systick_entries": repeat_count,
              "fresh_boot_home": True, "fresh_boot_resets": 0,
              "repeat_fresh_boot_home": True, "repeat_fresh_boot_resets": 0,
              "guest_installed_home_tile": False, "hardware_verified": False,
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
