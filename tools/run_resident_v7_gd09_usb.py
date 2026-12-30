"""GD09-only continuation pinned to reviewed GD08; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd08_usb as gd08
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD09_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "902a6c1896e45192447a05dbd1561392d67dc70e2c0638da43060d2e3417e03d"
PARENT_FILE_SHA256 = "dcd8cb8997f2a7492beb653037cb43b3c28fd4bba0ababd8bc0b6c3e013a6d2f"
INTENT_SHA256 = "5f56513acbdfedb5ed8366fec6f87c2e71a62f89f4e5e6711595df1e935c491d"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-09"
PROBE_MANIFEST_SHA256 = "ba88d1e2ca80182d7c5c20dea83247634d81be60024a7dc2674155e41a52fe49"
PROBE_SHA256 = "bc2754363253c9c5023ccc37afeac6c05e95bd79c413a8834e298f3dbc343c30"
GD09_SHA256 = "5a219268b34c68d28bd28874ff67979fe84f073c3311c8d74b04607e9222db19"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_preflight_ok",
    "block_safety_observed", "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "bdd253cd252365ccfd2fe04d63718c65cd4ef5c4eb72e555398032ce535b4f44",
    "block_safety_observed": "122eec3736b686cfe5e2c68970eef4825ecd00b416ea5fa59c246b6b2be71445",
    "block_writer_result": "25d752a694419ffb403132c54fbe1fa1e259df3621ed9381ce48832ea24472ec",
    "block_postflight_observed": "1e2f556634b75505414c761f7f40a02dc68ec57c23fcfea3048d17ef22a6b3f3",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD09 needs the reviewed physical journal directory")
    gd08.reviewed_parent(directory, metadata)
    path = directory / "v7-GD08.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD08-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 10 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd08.PARENT_HASH or
            rows[1].get("stage") != 8 or
            rows[2].get("status") != 72 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd08.PROBE_SHA256 or
            rows[5].get("index") != 8 or
            rows[5].get("program_sha256") !=
                metadata["by_index"][8]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 73 or
            rows[9].get("index") != 8 or rows[9].get("gdnext") != 73 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((4, "write"), (8, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD08 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD08 {event} screen differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 72 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 73):
        raise RuntimeError("reviewed physical GD08 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK09.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD09 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 9 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD09 probe manifest differs")
    return row


class GD09Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 9 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD09 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD09-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 9 or program.resolve() != (PROBE_DIR / "GDBK09.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD09 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK09", "v7-GD09-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD09_WRITER_ENABLED:
            raise RuntimeError("physical GD09 writer remains disabled")
        if (index != 9 or program.resolve() !=
                (v7.PACKAGE / "stage-09-data.py").resolve() or
                digest(program.read_bytes()) != GD09_SHA256):
            raise RuntimeError("GD09 adapter received a different writer")
        screen = self.run_program(program, "GD09", "v7-GD09-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD09_WRITER_ENABLED:
        parser.error("physical GD09 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][9]["program_sha256"] != GD09_SHA256:
        raise RuntimeError("packaged GD09 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD09 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(9, GD09Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD09.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD09 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD09 package and physical-parent verification",
                      "GD09_program_sha256": GD09_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD09_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
