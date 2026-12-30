"""GD08-only continuation pinned to reviewed GD07; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd07_usb as gd07
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD08_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "ac489b7dde2738752938ecb87256f7a430fa4057f71d0b003dea91e83b756c48"
PARENT_FILE_SHA256 = "af416d4c6783006c1bd538ea6aa00e96762dc0c909f7079deaeb84be5e4bafd1"
INTENT_SHA256 = "7422d6fe8963e3e86de9c15f1742e81a1b9c7cb696fe497b82fdc2747667dcac"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-08"
PROBE_MANIFEST_SHA256 = "722720cc0b2547cfa17157660fd14425e225ebb6dd927075ee5e8fede96aa04c"
PROBE_SHA256 = "2db41e0f019e8307b52e400c79b775e810da714839e96a4ae9e81f373bc8ba9e"
GD08_SHA256 = "1d241a68b59afabe81d1b29532680d713634ac5e57acfd5f90b5fa402f40b03b"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_preflight_ok",
    "block_safety_observed", "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "f34ef8d35c3261c909e624070969b3b7d29a2ef4a8d85995ebd46b3b333524e1",
    "block_safety_observed": "4294f2db1228d6e872b9ec840478282c9505f041e2e9054c8c8c5660993df87e",
    "block_writer_result": "a8ff381bd5aef37947f43cf23e9bd9117863c0ccf3f3f10184746e7fcf11a3d4",
    "block_postflight_observed": "010233a05533e1efbbff12542362562607e910bf862dea0d256e9c78aa3f7066",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD08 needs the reviewed physical journal directory")
    gd07.reviewed_parent(directory, metadata)
    path = directory / "v7-GD07.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD07-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 10 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd07.PARENT_HASH or
            rows[1].get("stage") != 7 or
            rows[2].get("status") != 71 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd07.PROBE_SHA256 or
            rows[5].get("index") != 7 or
            rows[5].get("program_sha256") !=
                metadata["by_index"][7]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 72 or
            rows[9].get("index") != 7 or rows[9].get("gdnext") != 72 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((4, "write"), (8, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD07 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD07 {event} screen differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 71 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 72):
        raise RuntimeError("reviewed physical GD07 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK08.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD08 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 8 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD08 probe manifest differs")
    return row


class GD08Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 8 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD08 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD08-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 8 or program.resolve() != (PROBE_DIR / "GDBK08.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD08 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK08", "v7-GD08-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD08_WRITER_ENABLED:
            raise RuntimeError("physical GD08 writer remains disabled")
        if (index != 8 or program.resolve() !=
                (v7.PACKAGE / "stage-08-data.py").resolve() or
                digest(program.read_bytes()) != GD08_SHA256):
            raise RuntimeError("GD08 adapter received a different writer")
        screen = self.run_program(program, "GD08", "v7-GD08-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD08_WRITER_ENABLED:
        parser.error("physical GD08 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][8]["program_sha256"] != GD08_SHA256:
        raise RuntimeError("packaged GD08 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD08 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(8, GD08Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD08.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD08 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD08 package and physical-parent verification",
                      "GD08_program_sha256": GD08_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD08_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
