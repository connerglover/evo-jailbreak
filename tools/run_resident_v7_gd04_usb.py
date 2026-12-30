"""GD04-only continuation pinned to reviewed GD03; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd03_usb as gd03
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD04_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "f8bc7fdf57dc572132926be19699c6dac7883c72580197e22d65138d459ad6ca"
PARENT_FILE_SHA256 = "71bd3962dcd6bbd9f79d418f0d9c83c227caa7a6878fea72c4c571eb1d93d6c7"
INTENT_SHA256 = "4c4a5b0f2f260cc3f38d73865c618d863bf8e9e63dc53f579acc2c75c12af49d"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-04"
PROBE_MANIFEST_SHA256 = "e3b6d94492d2ce908631ccdeb0bc462fcba30811c97ee29985aad593f8bdc18d"
PROBE_SHA256 = "ba37edea0e2c4a7b9059d9186dbbd9de3e0e002b20b86c07ce6ecd6341c2ca4f"
GD04_SHA256 = "8c02c3b73bf5f227f6db98436219aa066e05595946d76bee8bcef36756a80042"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_backup_checked",
    "block_preflight_ok", "block_preflight_ok", "block_safety_observed",
    "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "9896dfba0eff763d7c3a526fb45b054f3e7e8b141d800373583275d764064706",
    "block_safety_observed": "b8422f8b1a6070b82fce103cfcd0e3ed1c080a325b19fe1163a9e3d13e1cff92",
    "block_writer_result": "25f0134db41117b575b073e56e8762d535cd4f219876be1479cdac11c183cb56",
    "block_postflight_observed": "1e97e99fc94537d13a00483da276fd6ac6945876857e32b1b52c7d6815297d7b",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD04 needs the reviewed physical journal directory")
    gd03.reviewed_parent(directory, metadata)
    path = directory / "v7-GD03.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD03-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 12 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd03.PARENT_HASH or
            rows[1].get("stage") != 3 or
            any(rows[i].get("status") != 67 for i in (3, 4)) or
            rows[5].get("status") != 42 or
            rows[5].get("probe_sha256") != gd03.PROBE_SHA256 or
            rows[7].get("index") != 3 or
            rows[7].get("program_sha256") !=
                metadata["by_index"][3]["program_sha256"] or
            rows[8].get("result") != "NATIVE 42" or
            rows[9].get("status") != 68 or
            rows[11].get("index") != 3 or rows[11].get("gdnext") != 68 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((2, "preflight"), (6, "write"), (10, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD03 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD03 {event} screen differs")
    if (decode_status(Path(rows[3]["screenshot"])) != 67 or
            decode_status(Path(rows[4]["screenshot"])) != 67 or
            decode_block(Path(rows[5]["screenshot"])) != 42 or
            decode_status(Path(rows[9]["screenshot"])) != 68):
        raise RuntimeError("reviewed physical GD03 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK04.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD04 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 4 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD04 probe manifest differs")
    return row


class GD04Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 4 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD04 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD04-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 4 or program.resolve() != (PROBE_DIR / "GDBK04.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD04 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK04", "v7-GD04-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD04_WRITER_ENABLED:
            raise RuntimeError("physical GD04 writer remains disabled")
        if (index != 4 or program.resolve() !=
                (v7.PACKAGE / "stage-04-data.py").resolve() or
                digest(program.read_bytes()) != GD04_SHA256):
            raise RuntimeError("GD04 adapter received a different writer")
        screen = self.run_program(program, "GD04", "v7-GD04-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD04_WRITER_ENABLED:
        parser.error("physical GD04 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][4]["program_sha256"] != GD04_SHA256:
        raise RuntimeError("packaged GD04 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD04 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(4, GD04Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD04.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD04 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD04 package and physical-parent verification",
                      "GD04_program_sha256": GD04_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD04_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
