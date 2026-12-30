"""GD11-only continuation pinned to reviewed GD10; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd10_usb as gd10
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD11_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "9fc0e45e76f3c465748ed2a638d2c8916133a9e222049edbba07dfc38bee8b11"
PARENT_FILE_SHA256 = "61233899dbb5b3dd7a1f6ee100810bda9c3134d6676e740d3ceaaf5f96a4a87a"
INTENT_SHA256 = "00c56ad91ec4f4f2c250728bc26548ca0cc36a985d272dc9904523b86a7361d1"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-11"
PROBE_MANIFEST_SHA256 = "b0af7f5ae14c2ec0e5e7065d9e6575a2c4cd1ddf3bab48c5dabf78663cbfcdbd"
PROBE_SHA256 = "c74a963f29af86feb1e091a8c26a85c0013bfcbc298faea1df00539863c2ed71"
GD11_SHA256 = "4880db21a8f53a1e42061ae0651be7af285348331dfa3b60131881289ddd329e"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_preflight_ok",
    "block_safety_observed", "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "020f8dd3f6d1d95e7323188fd1d925a724818d6666c6e96225194c229ece52ba",
    "block_safety_observed": "d9285c26725009396c0f948d2f521f437ba47de73815ed86d25dc0d2c50638cb",
    "block_writer_result": "82131f522ae6288775f8469a3ab8b312826403b74fe4aae1161db47b153410ef",
    "block_postflight_observed": "2a4062c43894fc8a206aca432ff8ad02e2df718cc432c01e009713a6b179015a",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD11 needs the reviewed physical journal directory")
    gd10.reviewed_parent(directory, metadata)
    path = directory / "v7-GD10.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD10-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 10 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd10.PARENT_HASH or
            rows[1].get("stage") != 10 or
            rows[2].get("status") != 74 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd10.PROBE_SHA256 or
            rows[5].get("index") != 10 or
            rows[5].get("program_sha256") !=
                metadata["by_index"][10]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 75 or
            rows[9].get("index") != 10 or rows[9].get("gdnext") != 75 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((4, "write"), (8, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD10 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD10 {event} screen differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 74 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 75):
        raise RuntimeError("reviewed physical GD10 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK11.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD11 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 11 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD11 probe manifest differs")
    return row


class GD11Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 11 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD11 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD11-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 11 or program.resolve() != (PROBE_DIR / "GDBK11.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD11 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK11", "v7-GD11-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD11_WRITER_ENABLED:
            raise RuntimeError("physical GD11 writer remains disabled")
        if (index != 11 or program.resolve() !=
                (v7.PACKAGE / "stage-11-data.py").resolve() or
                digest(program.read_bytes()) != GD11_SHA256):
            raise RuntimeError("GD11 adapter received a different writer")
        screen = self.run_program(program, "GD11", "v7-GD11-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD11_WRITER_ENABLED:
        parser.error("physical GD11 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][11]["program_sha256"] != GD11_SHA256:
        raise RuntimeError("packaged GD11 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD11 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(11, GD11Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD11.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD11 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD11 package and physical-parent verification",
                      "GD11_program_sha256": GD11_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD11_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
