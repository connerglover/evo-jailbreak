"""Check a guest-delivered PIC image at the OS allocator handoff.

Run on a completed EVO_MAIN_PIC_OWNED_DATA_TRIAL guest evidence directory.
This is an emulator-only breakpoint and RAM readout, not a hardware package.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess

from audit_pic_image import sections, symbols

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    elf, binary = run / "attempt-1.elf", run / "attempt-1.bin"
    start_flash, home = run / "before-smartpad.flash", run / "home.state"
    if any(not path.is_file() for path in (elf, binary, start_flash, home)):
        raise RuntimeError("need a completed PIC owned-data guest run")
    sym, sec = symbols(elf), sections(elf)
    required = ("evo_entry", "evo_app_main", "evo_pic_bootstrap", "_sbrk",
                "__data_start", "__data_load_start", "__bss_start", "__bss_end",
                "__rel_dyn_start", "__rel_dyn_end")
    if any(name not in sym for name in required):
        raise RuntimeError("linked image is missing an owned-data symbol")
    xip, data, load = sym["evo_entry"], sym["__data_start"], sym["__data_load_start"]
    bss, end = sym["__bss_start"], sym["__bss_end"]
    rel_start, rel_end = sym["__rel_dyn_start"], sym["__rel_dyn_end"]
    image = binary.read_bytes()
    init_bytes = bss - data
    if (xip != int(json.loads((run / "startup-summary.json").read_text())
                   ["linked_address"], 16)
            or len(image) != load - xip + init_bytes
            or (rel_start, rel_end) != (sec[".rel.dyn"][0],
                                        sec[".rel.dyn"][0] + sec[".rel.dyn"][1])
            or (rel_end - rel_start) % 8):
        raise RuntimeError("unexpected packed PIC image layout")

    initialized = bytearray(image[load - xip:load - xip + init_bytes])
    records = []
    metadata = []
    for at in range(rel_start - xip, rel_end - xip, 8):
        site, info = struct.unpack_from("<II", image, at)
        if info != 23:
            raise RuntimeError(f"unsupported ELF relocation type {info:#x}")
        if xip <= site < load:
            addend = struct.unpack_from("<I", image, site - xip)[0]
            if data <= addend <= end:
                metadata.append((site, addend))
            continue
        if not data <= site <= bss - 4:
            raise RuntimeError(f"relocation site outside initialized data: {site:#x}")
        offset = site - data
        value = struct.unpack_from("<I", initialized, offset)[0]
        if data <= value <= end:
            records.append((offset, value))
        elif not xip <= value <= load + init_bytes:
            raise RuntimeError(f"relocation addend outside image: {value:#x}")
    if (sorted(value for _, value in metadata) != sorted((data, bss, end)) or
            any(not sym["evo_pic_bootstrap"] <= site < sym["_sbrk"]
                for site, _ in metadata)):
        raise RuntimeError(f"unexpected flash-to-RAM sites: {metadata}")

    flash = run / "pic-owned-verify.flash"
    state = run / "pic-owned-verify.state"
    shutil.copy2(start_flash, flash)
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(home),
               "--keys", "down down down right right enter wait=300",
               "--max-cycles", "450000000", "--break", f"0x{sym['evo_app_main']:08x}",
               "--save-state", str(state)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    trace = result.stdout + result.stderr
    (run / "pic-owned-verify.trace.txt").write_text(trace, encoding="utf-8")
    if result.returncode or "stop: breakpoint" not in trace or "resets: 0" not in trace:
        raise RuntimeError(f"guest did not reach app entry: {trace[-600:]}")

    server = subprocess.Popen([str(CLI), "run", str(BUNDLE),
                               "--flash-file", str(flash), "--load-state", str(state),
                               "--gdb", "0"], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)
    captured = run / "pic-owned-initialized-ram.bin"
    try:
        assert server.stderr is not None
        first = server.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", first)
        if not port:
            raise RuntimeError(f"GDB server did not start: {first}")
        instructions = [f"target remote 127.0.0.1:{port[1]}",
                        "info registers pc r6 r9", "x/wx $r6", "x/wx 0x2009b21c",
                        f"dump binary memory {captured.as_posix()} $r9 $r9+{init_bytes}",
                        "detach"]
        command = ["arm-none-eabi-gdb", "-q", "-batch"]
        for instruction in instructions:
            command += ["-ex", instruction]
        gdb = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                             timeout=30)
        transcript = gdb.stdout + gdb.stderr
        (run / "pic-owned-verify.gdb.txt").write_text(transcript, encoding="utf-8")
        if gdb.returncode:
            raise RuntimeError(f"GDB readout failed: {transcript[-800:]}")
        registers = dict((name, int(value, 16)) for name, value in
                         re.findall(r"^(pc|r6|r9)\s+0x([0-9a-f]+)",
                                    gdb.stdout, re.M))
        actual = registers["r9"]
        handle = registers["r6"]
        handle_word = re.search(rf"^0x{handle:08x}:\s+0x([0-9a-f]+)",
                                gdb.stdout, re.M)
        slot = re.search(r"^0x2009b21c:\s+0x([0-9a-f]+)", gdb.stdout, re.M)
        if (registers["pc"] != sym["evo_app_main"] or actual == data or
                not 0x20000000 <= actual < 0x20180000 or
                not handle_word or int(handle_word[1], 16) != actual or
                not slot or int(slot[1], 16) == 0):
            raise RuntimeError(f"OS handle and PIC base disagree: {transcript[-800:]}")
    finally:
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()

    for offset, value in records:
        struct.pack_into("<I", initialized, offset, actual + value - data)
    observed = captured.read_bytes()
    if observed != initialized:
        mismatch = next((i for i, (a, b) in enumerate(zip(initialized, observed))
                         if a != b), min(len(initialized), len(observed)))
        raise RuntimeError(f"initialized RAM differs from ELF relocation at {mismatch:#x}")
    direct = json.loads((run / "direct-summary.json").read_text(encoding="utf-8"))
    stages = ("smartpad", "main-direct-first", "main-direct-second",
              "main-direct-third", "main-direct-f1-menu",
              "main-direct-factor-selected", "main-direct-factor-answer",
              "main-direct-symbolic", "main-direct-graph", "main-direct-graph-pan",
              "main-direct-graph-zoom", "main-direct-graph-trace",
              "main-direct-graph-trace-right", "main-direct-graph-zoom-menu",
              "main-direct-graph-table")
    if (direct["console_lines"] != ["1+1", "2", "2+3", "5", "(2+3)*2", "10"] or
            not direct["lifecycle_survived"] or
            not all("resets: 0" in (run / f"{name}.txt").read_text()
                    for name in stages)):
        raise RuntimeError("guest UI or no-reset evidence is incomplete")
    newlib = ROOT / ".build/flowce/newlib-pic-nontext-build/arm-none-eabi/newlib"
    report = {"diagnostic_only": True, "guest_facing_delivery": True,
              "hardware_ready": False, "firmware_version": "7.1.0.4421",
              "linked_data_base": f"0x{data:08x}",
              "os_data_base": f"0x{actual:08x}",
              "os_handle": f"0x{handle:08x}",
              "category0_slot_nonzero": True,
              "initialized_bytes_compared": init_bytes,
              "relocation_records": (rel_end - rel_start) // 8,
              "ram_pointer_relocations_compared": len(records),
              "loader_metadata_literals": len(metadata),
              "initialized_ram_sha256": sha(observed),
              "image_sha256": sha(image), "firmware_bundle_sha256": sha(BUNDLE.read_bytes()),
              "newlib_libc_sha256": sha((newlib / "libc.a").read_bytes()),
              "newlib_libm_sha256": sha((newlib / "libm.a").read_bytes()),
              "calculation_lines": direct["console_lines"],
              "factor_menu": direct["f1_factor_menu"],
              "symbolic_lines": direct["symbolic_console_lines"],
              "graph_pan_zoom_trace_table": all(direct[key] for key in
                  ("upstream_graph_pan", "graph_zoom_menu", "graph_table")),
              "zero_reset_guest_stages": len(stages), "aircr_resets": 0}
    (run / "pic-owned-verify.json").write_text(json.dumps(report, indent=2) + "\n",
                                                 encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
