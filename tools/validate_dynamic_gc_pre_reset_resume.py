"""Check a completed GC commit when its boot-selected RAM marker is absent.

This is a debugger-made RAM state, not an observed interruption. It exercises
the package controller's guarded Reset RAM branch without changing Archive.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile

from archive_checkpoint_scan import select
from audit_launcher_registry import ROOT, audit
from dynamic_gc_package_manifest import verify_index
from probe_launcher_capacity import read_ram
from trace_boot_validation import rsp_packet
from validate_archive_wrap import KEYS, run
from validate_layout_app_installer import RAM_CLEARED_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("completed_flash", type=Path)
    args = parser.parse_args()
    source = args.completed_flash.resolve().read_bytes()
    folder = args.completed_flash.resolve().parent
    index = verify_index(folder / "package-manifest.json", source,
                         allow_retired=True)
    chosen = select(source, bytes.fromhex(index["manifest_sha256"]))
    if chosen is None or (chosen.next_stage, chosen.sequence) != (7, 23):
        raise RuntimeError("completed source lacks its package-bound checkpoint")
    launcher = folder / "DYRUN.py"
    if not launcher.is_file():
        raise RuntimeError("package launcher is missing")
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-pre-reset-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.completed_flash, flash)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    protected = slice(16 + 0x380000, 16 + 0x1000000)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(launcher), "DYRESUME", str(sent))
    if flash.read_bytes()[protected] != source[protected]:
        raise RuntimeError("RAM launcher transfer changed Archive or signed images")
    selected = read_ram(cli, bundle, flash, sent,
                        {"checkpoint": (0x20140658, 4)})["checkpoint"]
    if int.from_bytes(selected, "little") != 0x02002e0f:
        raise RuntimeError("source state did not select the checkpoint")
    patched = output / "marker-cleared.state"
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(sent), "--gdb", "0", "--save-state", str(patched)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        announcement = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", announcement)
        if not match:
            raise RuntimeError(f"GDB stub did not announce a port: {announcement}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            if rsp_packet(sock, "m20140658,4") != "0f2e0002" or \
                    rsp_packet(sock, "M20140658,4:00000000") != "OK" or \
                    rsp_packet(sock, "m20140658,4") != "00000000":
                raise RuntimeError("emulator RAM checkpoint marker patch failed")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not patched.is_file():
            raise RuntimeError("GDB did not save the patched RAM state")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    state = output / "cleared.state"
    screen = output / "cleared.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(patched),
                 "--keys", KEYS, "--max-cycles", "1600000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 1 " not in report or
            screen_sha != RAM_CLEARED_SHA256 or
            after[protected] != source[protected]):
        raise RuntimeError("guarded resumed launcher did not reset exactly once")
    ram = read_ram(cli, bundle, flash, state,
                   {"checkpoint": (0x20140658, 4)})
    tag = int.from_bytes(ram["checkpoint"], "little")
    if tag != 0x02002e0f:
        raise RuntimeError(f"checkpoint after resumed reset was {tag:#x}")
    summary = {"synthetic_missing_marker_requested_one_reset": True,
               "archive_and_signed_images_unchanged": True,
               "checkpoint_tag_after_reset": f"0x{tag:08x}",
               "scope": "disposable emulator GDB RAM marker control; not observed reset interruption or automatic boot launch",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
