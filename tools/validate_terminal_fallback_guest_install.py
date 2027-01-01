"""Install a distinct GCFIXE fallback with guarded stages in disposable OS 7.1.

This separate geometry deliberately occupies the current combined-hook target.
It tests guest installation and resident survival, not EVJRNL2 recovery or a
hardware package. The pinned source and sibling emulator source are untouched.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_segmented_app_installer import fnv1a, make_stage
from probe_terminal_distinct_fallback import (SOURCE, SOURCE_SHA256,
                                              append_fallback, cold, reset_ram)
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_evop_home18_persistent_guest import guest_run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes


SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
ARCHIVE_END = 0x1000000
BLOCK = 1024
GC_KEYS = "2nd 0 " + "down " * 94 + "enter enter wait=300"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def candidate(source: bytes, output: Path) -> tuple[bytes, bytes, dict]:
    stub, _ = compile_payload(ROOT / "payload/archive_gc_stack_relocator.S",
                              output / "strict-e-stub", ("EVO_GC_STUB_GCFIXE=1",))
    if len(stub) > 72:
        raise RuntimeError("strict E stub exceeds 72-byte Archive slot")
    synthetic, where = append_fallback(source, stub, retire_c=False)
    start, head = where["new_e_data"], where["new_e_header"]
    data = synthetic[16 + start:16 + head]
    header = synthetic[16 + head:16 + head + 44]
    if (len(data) != 12288 or len(header) != 44 or
            synthetic[16 + start:16 + head + 44] != data + header):
        raise RuntimeError("distinct E candidate geometry differs")
    (output / "GCFIXE.data.bin").write_bytes(data)
    (output / "GCFIXE.header.bin").write_bytes(header)
    return data, header, where


def stages(output: Path, source: bytes, data: bytes, header: bytes,
           where: dict, *, expected_stages: int = 13) -> list[dict]:
    output.mkdir()
    start, head = where["new_e_data"], where["new_e_header"]
    if start + len(data) != head:
        raise RuntimeError("record data/header are not adjacent")
    # One immutable span covers every preexisting Archive payload and header.
    # The new data and header are below it, so stage writes cannot alter it.
    protected_start = head + 44
    protected = (protected_start, ARCHIVE_END - protected_start,
                 fnv1a(source[16 + protected_start:16 + ARCHIVE_END]))
    rows = []
    for offset in range(0, len(data), BLOCK):
        block = data[offset:offset + BLOCK]
        if block == b"\xff" * BLOCK:
            continue
        later_start = start + offset + BLOCK
        later_bytes = head + 44 - later_start
        later = ((later_start, later_bytes, fnv1a(b"\xff" * later_bytes)),)
        if offset == 0:
            preflight = later[0]
            required = (protected,)
        else:
            preflight = (start, offset, fnv1a(data[:offset]))
            required = ((protected,) + later if later_bytes else (protected,))
        row = make_stage(output, len(rows), "data", start + offset, block,
                         preflight=preflight, required_spans=required)
        rows.append(row)
    rows.append(make_stage(output, len(rows), "header-tail", head + 4,
                           header[4:], preflight=(start, len(data), fnv1a(data)),
                           required_spans=(protected,
                                           (head, 4, fnv1a(b"\xff" * 4)))))
    rows.append(make_stage(output, len(rows), "header-magic", head, header[:4],
                           preflight=(start, len(data) + 44,
                                      fnv1a(data + b"\xff" * 4 + header[4:])),
                           required_spans=(protected,)))
    if len(rows) != expected_stages or [row["index"] for row in rows] != list(range(expected_stages)):
        raise RuntimeError("distinct E stage count or order differs")
    return rows


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned EVJRNL2 source differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    if not cli.is_file() or not sender.is_file():
        raise RuntimeError("OS 7.1 emulator binaries unavailable")
    output = Path(tempfile.mkdtemp(prefix="terminal-fallback-guest-install-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    data, header, where = candidate(source, output)
    rows = stages(output / "stages", source, data, header, where)
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    completed = []
    for row in rows:
        index = row["index"]
        before = flash.read_bytes()
        script = Path(row["program"])
        if sha(script.read_bytes()) != row["program_sha256"]:
            raise RuntimeError(f"stage {index}: generated program hash differs")
        sent = output / f"stage-{index:02d}-sent.state"
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), str(script), "INSTALL", str(sent))
        if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"stage {index}: transfer changed persistent flash")
        screen = output / f"stage-{index:02d}.png"
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state",
                     str(sent), "--keys", PYTHON_KEYS,
                     "--max-cycles", "650000000", "--screenshot", str(screen))
        after = flash.read_bytes()
        at = int(row["target_vma"], 16)
        size = row["bytes"]
        if row["label"] == "data":
            wanted = data[at - where["new_e_data"]:at - where["new_e_data"] + size]
        elif row["label"] == "header-tail":
            wanted = header[4:]
        else:
            wanted = header[:4]
        lo, hi = 16 + at, 16 + at + size
        if ("resets: 0 " not in report or
                not screenshot_matches(screen, INSTALL_SHA256) or
                after[lo:hi] != wanted or after[PERSISTENT.start:lo] !=
                before[PERSISTENT.start:lo] or after[hi:PERSISTENT.stop] !=
                before[hi:PERSISTENT.stop] or after[SIGNED] != source[SIGNED]):
            raise RuntimeError(f"stage {index}: screen or exact write differs")
        completed.append(index)
    installed = flash.read_bytes()
    expected = bytearray(source)
    start, head = where["new_e_data"], where["new_e_header"]
    expected[16 + start:16 + head + 44] = data + header
    live_e = [r for r in entries(installed) if r.name == "GCFIXE" and r.status == 255]
    old_c = [r for r in entries(installed) if r.name == "GCFIXC" and r.status == 255]
    if (installed[PERSISTENT] != expected[PERSISTENT] or len(live_e) != 1 or
            live_e[0].data != start or live_e[0].length != len(data) or
            len(old_c) != 1 or installed[SIGNED] != source[SIGNED]):
        raise RuntimeError("guest-installed E does not match independent host fixture")
    # Cold and OS Reset RAM while C is still active; this is the required
    # pre-retirement placement state.
    installed_case = cold(output, "installed", installed, cli, bundle)
    installed_case["reset_ram"] = reset_ram(output, "installed", installed,
                                              cli, bundle)
    selected_hash = installed_case["selected_screen_sha256"]
    if (selected_hash != "84f137678f0df1e8a612244e8148645d433b2c2ddc334442567191e66f2d0505" or
            installed_case["reset_ram"]["selected_screen_sha256"] != selected_hash):
        raise RuntimeError("guest-installed E did not show the distinct Home title")
    # On a separate copy only, seed the old C status as retired. This models
    # the terminal gap; no guest retirement claim follows from this control.
    gap = bytearray(installed)
    gap[16 + old_c[0].header + 4] = 0
    gap_case = cold(output, "c-retired-control", bytes(gap), cli, bundle)
    gap_case["reset_ram"] = reset_ram(output, "c-retired-control",
                                       bytes(gap), cli, bundle)
    if (gap_case["selected_screen_sha256"] != selected_hash or
            gap_case["reset_ram"]["selected_screen_sha256"] != selected_hash):
        raise RuntimeError("guest-installed E did not survive seeded C retirement")
    # Compact only another installed copy; GC is an OS action in the guest.
    compact_flash = output / "gc.flash"
    compact_flash.write_bytes(installed)
    before_hashes = active_hashes(installed)
    home, _ = guest_run(output, "gc-cold", cli, bundle, compact_flash)
    menu, menu_screen = guest_run(output, "gc-menu", cli, bundle,
                                   compact_flash, home, keys=GC_KEYS,
                                   cycles=2400000000)
    if sha(menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GC confirmation screen differs")
    _, done_screen = guest_run(output, "gc-done", cli, bundle, compact_flash,
                               menu, keys="down enter wait=1000",
                               cycles=1000000000)
    compacted = compact_flash.read_bytes()
    if (sha(done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != before_hashes or
            compacted[SIGNED] != source[SIGNED]):
        raise RuntimeError("GC changed active Archive payloads or signed images")
    post_gc = cold(output, "post-gc", compacted, cli, bundle)
    post_gc["reset_ram"] = reset_ram(output, "post-gc", compacted, cli, bundle)
    if (post_gc["selected_screen_sha256"] != selected_hash or
            post_gc["reset_ram"]["selected_screen_sha256"] != selected_hash):
        raise RuntimeError("E title failed after OS GarbageCollect")
    result = {"scope": "13 guarded guest E stages; emulator only",
              "source_sha256": SOURCE_SHA256,
              "candidate_data_sha256": sha(data),
              "candidate_header_sha256": sha(header),
              "target": where, "completed_stages": completed,
              "guest_matches_host_fixture": True,
              "old_c_active_after_install": True,
              "installed_cold_and_reset": installed_case,
              "host_seeded_c_retired_gap": gap_case,
              "gc_active_payloads_unchanged": True,
              "post_gc_cold_and_reset": post_gc,
              "signed_unchanged": True, "output": str(output),
              "limit": "fallback occupies the old combined-hook target; no EVJRNL2 recovery"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
