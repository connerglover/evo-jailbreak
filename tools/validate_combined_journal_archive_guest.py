"""Validate a wrapped EVJOUR record in a disposable OS 7.1 emulator guest.

This creates a journal with a native guest writer, not with a host flash seed.
It never opens a physical USB port or modifies the source fixtures.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

import cbor2

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_combined_checkpoint_journal_v1 import build_record, read as read_journal
from validate_ram_reset_menu import SCREENS as RESET_SCREENS
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


NAME = "EVJOUR"
MODEL = ROOT / ".build/combined-hook-install-ek_hsgao/stages/manifest.json"
HOOK = ROOT / ".build/evop-home-auto-t9qzk81l/hook"
MODEL_SHA256 = "8fc69bfff9e9efbd657b8b2e64dc1336f97e07501934311b59a35019fc3cc56d"
HOOK_DATA_SHA256 = "de2d1611e1807d90b3a5a90978135ab80fc5f6ecbb1ffc51be35c4d82a333e4c"
HOOK_HEADER_SHA256 = "f57fac58acfc57189abf00c3a1c65ed0a1c957ee23a5a82760caa0ea8e6e0c3e"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
INNER_AT = 36


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def os_record(inner: bytes, inner_header: bytes) -> tuple[bytes, bytes]:
    """Put mutable journal words at a four-byte aligned Python source offset."""
    name = NAME.encode("ascii")
    source = b"#####" + inner + b"\n\n\n"
    data = (struct.pack("<5I", 1, 0x1101, 0x113,
                        18 + len(name) + len(source), len(name)) +
            name + b"\0" + struct.pack("<I", 0x02000000 | len(source)) +
            source + b"\0")
    header = bytearray(inner_header)
    struct.pack_into("<I", header, 16, len(data))
    if (len(inner) != 1024 or len(data) != 1064 or len(header) != 44 or
            data[INNER_AT:INNER_AT + len(inner)] != inner):
        raise ValueError("EVJOUR OS wrapper geometry differs")
    return data, bytes(header)


def find_record(flash: bytes, data: bytes, header: bytes, manifest: dict,
                hook_data: bytes, hook_header: bytes) -> int:
    matches = [item for item in entries(flash) if item.name == NAME and item.status == 255]
    if len(matches) != 1 or matches[0].type_id != 17 or matches[0].length != len(data):
        raise RuntimeError("one active EVJOUR record was not found")
    item = matches[0]
    actual = flash[16 + item.data:16 + item.data + len(data)]
    actual_header = flash[16 + item.header:16 + item.header + 44]
    if actual != data or actual_header != header:
        raise RuntimeError("EVJOUR bytes changed")
    model_header = bytearray(header)
    struct.pack_into("<I", model_header, 16, 1024)
    progress = read_journal(actual[INNER_AT:INNER_AT + 1024],
                            bytes(model_header), manifest, hook_data, hook_header)
    if (progress.completed, progress.pending) != (0, "erased"):
        raise RuntimeError("EVJOUR inner model rejected record")
    return item.header


def build_writer(output: Path, data: bytes, header: bytes) -> Path:
    def assignments(name: str, raw: bytes) -> str:
        return "\n".join(f"    {name}[{i}] = 0x{word:08x}u;"
                         for i, word in enumerate(struct.unpack(f"<{len(raw)//4}I", raw)))

    template = (ROOT / "payload/archive_checkpoint_append.c.in").read_text("utf-8")
    source = output / "journal-writer.c"
    source.write_text(template.replace("@DATA_BYTES@", str(len(data)))
                      .replace("@DATA_COUNT@", str(len(data) // 4))
                      .replace("@WORD_ASSIGNMENTS@", assignments("data", data) +
                               "\n" + assignments("header", header)), "utf-8")
    payload, _ = compile_payload(source, output / "journal-native", ())
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    if loader.count("    print('NATIVE', entry())") != 1:
        raise RuntimeError("native loader output changed")
    program = output / "JWRITE.py"
    program.write_text("# Disposable emulator EVJOUR writer; never use on hardware.\n" +
                       loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                             .replace("    print('NATIVE', entry())",
                                      "    print('JOURNAL', entry())"), "utf-8")
    return program


def directory(output: Path, label: str, cli: Path, bundle: Path,
              flash: Path, state: Path) -> None:
    file = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(file))
    found = [row for row in cbor2.loads(file.read_bytes())["data"]
             if row.get("dispName") == NAME.encode("ascii")]
    if len(found) != 1 or found[0].get("type") != 15 or not found[0].get("mem"):
        raise RuntimeError("OS directory did not accept archived EVJOUR")


def stock_reset(output: Path, cli: Path, bundle: Path, flash: Path,
                initial_state: Path) -> bytes:
    folder = output / "reset-journal"
    folder.mkdir()
    stages = (("memory", initial_state, "wait=2500 2nd toggle wait=500", 850000000),
              ("reset_menu", folder / "memory.state", "7 wait=500", 300000000),
              ("confirm", folder / "reset_menu.state", "1 wait=500", 300000000),
              ("cleared", folder / "confirm.state", "2 wait=1000", 600000000),
              ("home", folder / "cleared.state", "enter wait=300", 300000000))
    for stage, prior, keys, cycles in stages:
        screen = folder / f"{stage}.png"
        report = run(folder / f"{stage}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(prior),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(folder / f"{stage}.state"),
                     "--screenshot", str(screen))
        expected = HOME_SHA256 if stage == "home" else RESET_SCREENS[stage]
        if "resets: 0 " not in report or sha(screen.read_bytes()) != expected:
            raise RuntimeError(f"stock Reset RAM changed {stage}")
    return flash.read_bytes()


def main() -> dict:
    manifest_raw = MODEL.read_bytes()
    manifest = json.loads(manifest_raw)
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if (sha(manifest_raw) != MODEL_SHA256 or sha(hook_data) != HOOK_DATA_SHA256 or
            sha(hook_header) != HOOK_HEADER_SHA256):
        raise RuntimeError("pinned combined-hook fixtures changed")
    inner, inner_header = build_record(manifest, hook_data, hook_header)
    data, header = os_record(inner, inner_header)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-archive-guest-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    filler = output / "FILLER.py"
    filler.write_text("# disposable archived filler\nVALUE=42\n", "ascii")
    run(output / "filler-send.txt", str(sender), str(bundle), str(flash),
        str(filler), "FILLER", str(output / "filler.state"), "--archive")
    before = flash.read_bytes()
    writer = build_writer(output, data, header)
    run(output / "writer-send.txt", str(sender), str(bundle), str(flash),
        str(writer), "JWRITE", str(output / "writer.state"))
    if flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("RAM writer transfer modified Archive")
    report = run(output / "writer-run.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(output / "writer.state"),
        "--keys", KEYS, "--max-cycles", "650000000",
        "--save-state", str(output / "written.state"),
        "--screenshot", str(output / "written.png"))
    written = flash.read_bytes()
    free = entries(before)[-1].data - 44
    start = free - len(data)
    expected = bytearray(before)
    expected[16 + start:16 + free] = data
    expected[16 + free:16 + free + 44] = header
    if ("resets: 0 " not in report or written[ARCHIVE] != expected[ARCHIVE] or
            written[SIGNED] != before[SIGNED]):
        raise RuntimeError("guest writer did not append only exact EVJOUR bytes")
    first_header = find_record(written, data, header, manifest, hook_data, hook_header)
    # The current Python session caches the directory. Check OS recognition
    # after a fresh boot rather than interpreting stale RAM as invalid flash.
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--save-state", str(output / "cold.state"),
        "--screenshot", str(output / "cold.png"))
    if ("resets: 0 " not in cold or
            sha((output / "cold.png").read_bytes()) != HOME_SHA256 or
            flash.read_bytes()[ARCHIVE] != written[ARCHIVE]):
        raise RuntimeError("cold boot lost EVJOUR or did not return Home")
    directory(output, "cold", cli, bundle, flash, output / "cold.state")
    reset_bytes = stock_reset(output, cli, bundle, flash, output / "cold.state")
    if reset_bytes[ARCHIVE] != written[ARCHIVE] or reset_bytes[SIGNED] != before[SIGNED]:
        raise RuntimeError("Reset RAM changed EVJOUR or signed images")
    find_record(reset_bytes, data, header, manifest, hook_data, hook_header)
    # Retire the filler so OS GarbageCollect must move EVJOUR.
    run(output / "filler-delete.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "FILLER", str(output / "deleted.state"), "--delete-python")
    deleted = flash.read_bytes()
    if (len(entries(deleted)) != 2 or entries(deleted)[0].status != 0 or
            deleted[SIGNED] != before[SIGNED]):
        raise RuntimeError("filler retirement changed unexpected records")
    gc_home = run(output / "gc-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--save-state", str(output / "gc-home.state"))
    if "resets: 0 " not in gc_home:
        raise RuntimeError("pre-GC cold boot reset")
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(output / "gc-home.state"),
        "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
        "--max-cycles", "2400000000", "--save-state", str(output / "gc-menu.state"),
        "--screenshot", str(output / "gc-menu.png"))
    if ("resets: 0 " not in menu or
            sha((output / "gc-menu.png").read_bytes()) != GC_MENU_SHA256):
        raise RuntimeError("OS GarbageCollect confirmation did not open")
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(output / "gc-menu.state"),
        "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
        "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done or
            sha((output / "gc-done.png").read_bytes()) != GC_DONE_SHA256 or
            compacted[SIGNED] != before[SIGNED]):
        raise RuntimeError("OS GarbageCollect reset or modified signed images")
    second_header = find_record(compacted, data, header, manifest, hook_data, hook_header)
    if second_header <= first_header or len(entries(compacted)) != 1:
        raise RuntimeError("GarbageCollect did not relocate EVJOUR over retired filler")
    post = run(output / "post-gc-cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--save-state", str(output / "post-gc-cold.state"),
        "--screenshot", str(output / "post-gc-cold.png"))
    if ("resets: 0 " not in post or
            sha((output / "post-gc-cold.png").read_bytes()) != HOME_SHA256):
        raise RuntimeError("post-GC cold boot did not return Home")
    directory(output, "post-gc", cli, bundle, flash, output / "post-gc-cold.state")
    result = {"scope": "guest-written wrapped EVJOUR on disposable stock emulator flash",
              "os_data_bytes": len(data), "inner_bytes": len(inner),
              "inner_sha256": sha(inner), "writer_sha256": sha(writer.read_bytes()),
              "guest_writer_exact": True, "os_directory_after_cold_and_gc": True,
              "reset_ram_archive_preserved": True, "gc_relocated_record": True,
              "before_header": hex(first_header), "after_header": hex(second_header),
              "signed_unchanged": True, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
