"""GD07-only continuation pinned to reviewed GD06; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd06_usb as gd06
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD07_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "836d7dc4a743c9d0a10d3a73e8b100ed6ee7967c502a63189f474d463d333a37"
PARENT_FILE_SHA256 = "b8d1e7fac4901f134ab5ac671331402cf7f6ff41eb0aee6ea45c6f6e21f07124"
INTENT_SHA256 = "b090cc50ea107b1d2c89a7bd4108d86ff24d7a6ba96340735bc6a85e71942b98"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-07"
PROBE_MANIFEST_SHA256 = "75f0d730f1fdceb150045ee9cd18e4c19d1526a22ced2f2dccc6cdc2c4619cdf"
PROBE_SHA256 = "c4cad860124de21529283ce54298a7bb4685270abd69d20b8c0bd86291225c4e"
GD07_SHA256 = "dfcd410564ef77d7db5f9223c6b24204053f34bc93904e26e7428bb5227b8b0e"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_preflight_ok",
    "block_safety_observed", "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "b6a75e51952a4be30de65688d5b73bf48d26b84e41605eac619f6926717ef211",
    "block_safety_observed": "c167d3d8f6e8d353dbb3e5a599f8997589f871927999fb51fb51c7805c221da0",
    "block_writer_result": "b6a5edd2c587ac94b6013bab6cf2f58977c5ae32c43af3297bdbdf1bdde636ef",
    "block_postflight_observed": "f34ef8d35c3261c909e624070969b3b7d29a2ef4a8d85995ebd46b3b333524e1",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD07 needs the reviewed physical journal directory")
    gd06.reviewed_parent(directory, metadata)
    path = directory / "v7-GD06.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD06-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 10 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd06.PARENT_HASH or
            rows[1].get("stage") != 6 or
            rows[2].get("status") != 70 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd06.PROBE_SHA256 or
            rows[5].get("index") != 6 or
            rows[5].get("program_sha256") !=
                metadata["by_index"][6]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 71 or
            rows[9].get("index") != 6 or rows[9].get("gdnext") != 71 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((4, "write"), (8, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD06 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD06 {event} screen differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 70 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 71):
        raise RuntimeError("reviewed physical GD06 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK07.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD07 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 7 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD07 probe manifest differs")
    return row


class GD07Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 7 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD07 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD07-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 7 or program.resolve() != (PROBE_DIR / "GDBK07.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD07 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK07", "v7-GD07-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD07_WRITER_ENABLED:
            raise RuntimeError("physical GD07 writer remains disabled")
        if (index != 7 or program.resolve() !=
                (v7.PACKAGE / "stage-07-data.py").resolve() or
                digest(program.read_bytes()) != GD07_SHA256):
            raise RuntimeError("GD07 adapter received a different writer")
        screen = self.run_program(program, "GD07", "v7-GD07-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD07_WRITER_ENABLED:
        parser.error("physical GD07 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][7]["program_sha256"] != GD07_SHA256:
        raise RuntimeError("packaged GD07 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD07 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(7, GD07Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD07.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD07 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD07 package and physical-parent verification",
                      "GD07_program_sha256": GD07_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD07_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
