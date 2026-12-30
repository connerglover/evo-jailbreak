"""Reviewed-parent GD03 candidate; physical writer remains disabled.

Each phase is separate and leaves one RAM Python program for manual removal.
The shared BlockController owns the single-use writer intent and read-only
screens. This module accepts no stage other than GD03.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd02_usb as gd02
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD03_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "fbf97cb1609a0639f37b2951abdb1e5c290124ba015547f768967f341718c3a5"
INTENT_SHA256 = "8fa219b3f4085a46f2c66bc5387511a26ef784af47a0e87de44ff7208ce9a4ad"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-03"
PROBE_MANIFEST_SHA256 = "5d1396c7914f097911d5f657e48caefd5b6f7c2c4c3482199c9bb09a7a2dbf8c"
PROBE_SHA256 = "4a782b48caf087312eafa6e5dc1dd64a5bf3486647eb2bcd210a98fe7d5b1f80"
GD03_SHA256 = "1f08684d3e03837292b7d1a5d627a706faeda1b33bdb6da010ba910b7e2dade5"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_backup_checked",
    "block_preflight_ok", "block_backup_checked", "block_safety_observed",
    "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_backup_checked", "block_postflight_observed", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "94a58cabdc6f72af53f9a40b30b9aafaf47d61d51d36c6f807b677a1e3503365",
    "block_safety_observed": "af58d1836cb9f6f7a3cb0f0ac004ef99363f7354cf10a91ba884799b0805d512",
    "block_writer_result": "2b5f35498e8614c9990a112dc4c03201da4c9cd2499b122b5b5076452debc986",
    "block_postflight_observed": "ecbc11b82212384cccf31bbd694111f64d689846739c1172e1b03cb0406d2a50",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD03 needs the reviewed physical journal directory")
    gd02.reviewed_parent(directory, metadata)
    parent = v7.Journal(directory / "v7-GD02.jsonl")
    rows = parent.events()
    intent = directory / "GD02-writer-intent.json"
    if (len(rows) != 12 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd02.PARENT_HASH or
            rows[1].get("stage") != 2 or
            rows[3].get("status") != 66 or
            rows[5].get("status") != 42 or
            rows[5].get("probe_sha256") != gd02.PROBE_SHA256 or
            rows[7].get("index") != 2 or
            rows[7].get("program_sha256") !=
                metadata["by_index"][2]["program_sha256"] or
            rows[8].get("result") != "NATIVE 42" or
            rows[10].get("status") != 67 or
            rows[11].get("index") != 2 or rows[11].get("gdnext") != 67 or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD02 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD02 {event} screen differs")
    if (decode_status(Path(rows[3]["screenshot"])) != 66 or
            decode_block(Path(rows[5]["screenshot"])) != 42 or
            decode_status(Path(rows[10]["screenshot"])) != 67):
        raise RuntimeError("reviewed physical GD02 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK03.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD03 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 3 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD03 probe manifest differs")
    return row


class GD03Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 3 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD03 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD03-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 3 or program.resolve() != (PROBE_DIR / "GDBK03.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD03 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK03", "v7-GD03-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD03_WRITER_ENABLED:
            raise RuntimeError("physical GD03 writer remains disabled")
        if (index != 3 or program.resolve() !=
                (v7.PACKAGE / "stage-03-data.py").resolve() or
                digest(program.read_bytes()) != GD03_SHA256):
            raise RuntimeError("GD03 adapter received a different writer")
        screen = self.run_program(program, "GD03", "v7-GD03-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD03_WRITER_ENABLED:
        parser.error("physical GD03 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][3]["program_sha256"] != GD03_SHA256:
        raise RuntimeError("packaged GD03 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD03 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(3, GD03Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD03.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD03 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD03 package and physical-parent verification",
                      "GD03_program_sha256": GD03_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD03_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
