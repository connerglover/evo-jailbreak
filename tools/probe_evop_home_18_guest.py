"""Test an eighteenth Home descriptor only in disposable emulator RAM."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from probe_evop_runner import boot
from probe_launcher_capacity import read_ram
from trace_boot_validation import read_registers, rsp_packet
from validate_archive_wrap import run
from validate_resident_stage_gc import active_hashes


SOURCE = ROOT / ".build/guest-resident-bundle-_vrw0dtl/working.flash"
SOURCE_SHA = "25e6c9816166c7e81458c37b33e54856e11ee82e048dcd2b09426b8ab463a616"


def patch(cli: Path, bundle: Path, flash: Path, before: Path, after: Path) -> dict:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(before), "--gdb", "0", "--save-state", str(after)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        announcement = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", announcement)
        if not match:
            raise RuntimeError(f"GDB port unavailable: {announcement}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            read = lambda address, length: bytes.fromhex(
                rsp_packet(sock, f"m{address:08x},{length:x}"))
            source = read(0x200A74D0, 16)
            grid = read(0x200E6480, 16)
            if (read(0x200A74F0, 2) != b"\x11\x00" or
                    read(0x200E6508, 2) != b"\x11\x00" or
                    read(0x200E650C, 4) != b"\x01\x00\x05\x00" or
                    any(read(0x200A74E0, 16)) or
                    any(read(0x200E6490, 16))):
                raise RuntimeError("Home 17-item state or next slots changed")
            writes = ((0x200A74E0, source), (0x200E6490, grid),
                      (0x200A74F0, b"\x12\x00"),
                      (0x200E6508, b"\x12\x00"),
                      (0x200E650C, b"\x02\x00\x05\x00"))
            for address, data in writes:
                if rsp_packet(sock, f"M{address:08x},{len(data):x}:{data.hex()}") != "OK":
                    raise RuntimeError(f"GDB write refused at {address:#x}")
            result = {"source_17": source.hex(), "grid_17": grid.hex(),
                      "source_18": read(0x200A74E0, 16).hex(),
                      "grid_18": read(0x200E6490, 16).hex()}
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not after.exists():
            raise RuntimeError("GDB did not save patched state")
        return result
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> None:
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA:
        raise RuntimeError("saved final dual-hook guest changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-home18-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    home = boot(output, "home", cli, bundle, flash)
    patched = output / "patched.state"
    before = read_ram(cli, bundle, flash, home)
    copied = patch(cli, bundle, flash, home, patched)
    screenshots = {}
    callbacks = {}
    for label, keys in (("first", "down down down down wait=300"),
                        ("second", "down down down down right wait=300")):
        screenshot = output / f"{label}.png"
        state = output / f"{label}.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(patched),
                     "--keys", keys, "--max-cycles", "400000000",
                     "--save-state", str(state), "--screenshot", str(screenshot))
        screenshots[label] = {"sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
                              "report": report.strip()[-150:]}
        image = Image.open(screenshot).convert("RGB")
        if (image.getpixel((55, 199)) != (255, 255, 0) or
                image.getpixel((125, 199)) != (255, 255, 0) or
                image.getpixel((165, 199)) != (255, 255, 255)):
            raise RuntimeError("two fifth-row tiles were not drawn")
        selected = read_ram(cli, bundle, flash, state,
                            {"selected": (0x200E6504, 4),
                             "counts": (0x200E6508, 8),
                             "launchers": (0x200A75C0, 36)})
        screenshots[label]["selected_index"] = int.from_bytes(selected["selected"][:2], "little")
        if (selected["counts"][:2] != b"\x12\x00" or
                selected["launchers"] != before["launchers"]):
            raise RuntimeError("grid count or stock App launchers changed")
        callback = output / f"{label}-callback.state"
        stopped = run(output / f"{label}-callback.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(state),
                      "--keys", "enter wait=100", "--break", "20160000",
                      "--max-cycles", "400000000", "--save-state", str(callback))
        if "stop: breakpoint pc=0x20160000" not in stopped:
            raise RuntimeError(f"{label}: shared callback not reached")
        regs = read_registers(cli, bundle, flash, callback, (0, 1, 2, 3, 15))
        inputs = read_ram(cli, bundle, flash, callback,
                          {"selected": (0x200E6504, 4),
                           "event": (regs[1], 32),
                           "argument": (regs[0], 64)})
        callbacks[label] = {"registers": [regs[at] for at in (0, 1, 2, 3, 15)],
                            "selected": inputs["selected"].hex(),
                            "event": inputs["event"].hex(),
                            "argument": inputs["argument"].hex()}
    if (screenshots["first"]["selected_index"] != 16 or
            screenshots["second"]["selected_index"] != 17 or
            callbacks["first"] != callbacks["second"] or
            callbacks["first"]["selected"] != "00000000"):
        raise RuntimeError("Home alias dispatch observation changed")
    after_flash = flash.read_bytes()
    if (active_hashes(after_flash) != active_hashes(source) or
            after_flash[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("RAM-only Home control changed active Archive or signed images")
    result = {"source_sha256": SOURCE_SHA, "before_launchers":
              [hex(int.from_bytes(before["launchers"][at:at + 4], "little"))
               for at in range(0, 36, 4)], "patched": copied,
              "screens": screenshots, "callbacks": callbacks,
              "active_archive_unchanged": True,
              "signed_images_unchanged": True,
              "evidence_dir": str(output), "scope": "RAM-only GDB control in disposable guest"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
