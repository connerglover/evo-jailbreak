"""Install the combined 14,080-byte GCFIXC through guarded emulator guest stages.

The source flash and hook are pinned local disposable fixtures. This script
never opens a physical USB port or changes those source files.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_hook_stages import MeasuredLayout, build as build_stages
from build_segmented_app_installer import fnv1a
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


HOOK = ROOT / ".build/evop-home-auto-t9qzk81l/hook"
HOOK_DATA_SHA256 = "de2d1611e1807d90b3a5a90978135ab80fc5f6ecbb1ffc51be35c4d82a333e4c"
HOOK_HEADER_SHA256 = "f57fac58acfc57189abf00c3a1c65ed0a1c957ee23a5a82760caa0ea8e6e0c3e"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def measured(source: bytes) -> MeasuredLayout:
    records = entries(source)
    old = [item for item in records if item.name == "GCFIXC" and item.status == 255]
    if len(old) != 1 or old[0].length != 6144:
        raise RuntimeError("source GCFIXC record differs")
    item = old[0]
    free_header = records[-1].data - 44
    old_raw = source[16 + item.data:16 + item.header + 44]
    return MeasuredLayout(
        source_sha256=sha(source), free_header=free_header,
        old_data=item.data, old_header=item.header, old_length=item.length,
        old_record_fnv1a32=fnv1a(old_raw),
        required_headers=tuple((entry.header,
                                fnv1a(source[16 + entry.header:16 + entry.header + 44]))
                               for entry in records),
        required_spans=tuple((entry.data, entry.length,
                              fnv1a(source[16 + entry.data:16 + entry.data + entry.length]))
                             for entry in records if entry != item and entry.length),
    )


def expected_write(row: dict, data: bytes, header: bytes, start: int) -> bytes:
    label = row["label"]
    address = int(row["target_vma"], 16)
    size = row["bytes"]
    if label == "data":
        result = data[address - start:address - start + size]
    elif label == "header-tail":
        result = header[4:]
    elif label == "retire-old-GCFIXC":
        result = b"\0"
    elif label == "header-magic":
        result = header[:4]
    else:
        raise RuntimeError(f"unexpected stage label: {label}")
    if len(result) != size:
        raise RuntimeError(f"stage {row['index']} expected size differs")
    return result


def main() -> dict:
    source = SOURCE.read_bytes()
    data = (HOOK / "GCFIXC.data.bin").read_bytes()
    header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if (sha(source) != SOURCE_SHA256 or len(data) != 14080 or
            sha(data) != HOOK_DATA_SHA256 or sha(header) != HOOK_HEADER_SHA256):
        raise RuntimeError("pinned source or combined hook differs")
    layout = measured(source)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="combined-hook-install-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    manifest = build_stages(output / "stages", source, data, header, layout)
    stages = manifest["stages"]
    data_stages = sum(data[offset:offset + 256] != b"\xff" * len(data[offset:offset + 256])
                      for offset in range(0, len(data), 256))
    if (len(stages) != data_stages + 3 or
            [row["index"] for row in stages] != list(range(len(stages)))):
        raise RuntimeError("combined stage count or order differs")
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    start = int(manifest["new_data_vma"], 16)
    completed = []
    for row in stages:
        index = row["index"]
        before = flash.read_bytes()
        sent_state = output / f"stage-{index:02d}-sent.state"
        if sha(Path(row["program"]).read_bytes()) != row["program_sha256"]:
            raise RuntimeError(f"stage {index}: program hash differs")
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), row["program"], "INSTALL", str(sent_state))
        if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"stage {index}: transfer changed persistent flash")
        screen = output / f"stage-{index:02d}.png"
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state",
                     str(sent_state), "--keys", PYTHON_KEYS, "--max-cycles",
                     "650000000", "--screenshot", str(screen))
        after = flash.read_bytes()
        address, size = int(row["target_vma"], 16), row["bytes"]
        lo, hi = 16 + address, 16 + address + size
        expected = expected_write(row, data, header, start)
        if ("resets: 0 " not in report or
                not screenshot_matches(screen, INSTALL_SHA256) or
                before[SIGNED] != after[SIGNED] or
                before[16 + 0x680000:lo] != after[16 + 0x680000:lo] or
                before[hi:16 + 0x1000000] != after[hi:16 + 0x1000000] or
                after[lo:hi] != expected or before[lo:hi] == after[lo:hi]):
            raise RuntimeError(f"stage {index}: write, screen, or byte boundary differs")
        completed.append(index)
    expected = bytearray(source)
    head = int(manifest["new_header_vma"], 16)
    expected[16 + start:16 + start + len(data)] = data
    expected[16 + head:16 + head + len(header)] = header
    expected[16 + layout.old_header + 4] = 0
    final = flash.read_bytes()
    hooks = [item for item in entries(final) if item.name == "GCFIXC" and item.status == 255]
    if (final[PERSISTENT] != expected[PERSISTENT] or len(hooks) != 1 or
            hooks[0].length != len(data) or final[SIGNED] != source[SIGNED]):
        raise RuntimeError("guest-installed combined hook differs from host fixture")
    result = {"scope": "guarded guest stages; emulator only",
              "source_sha256": SOURCE_SHA256, "hook_data_sha256": sha(data),
              "manifest_sha256": sha((output / "stages/manifest.json").read_bytes()),
              "completed_stages": completed, "stage_count": len(stages),
              "guest_installed_matches_host_fixture": True,
              "signed_unchanged": True, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
