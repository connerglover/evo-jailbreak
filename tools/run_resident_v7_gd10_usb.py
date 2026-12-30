"""GD10-only continuation pinned to reviewed GD09; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd09_usb as gd09
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD10_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "6fe5d57e9b7fb565d78eb8dcd5fd5ea4ffbd3c19b043ccacbba299e2c88c85a9"
PARENT_FILE_SHA256 = "5e4b427ae737e8fc7ec08179ff8df4bdceab802de2fd15c72a97be9b31ea5bcb"
INTENT_SHA256 = "d020c74066879b57ed574a9d1bcdcc15a10b037652a1e9bb510cff832ba09112"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-10"
PROBE_MANIFEST_SHA256 = "d9cd5a82b7408a2f4bc19ac15f974ff4099639662f7e52c3d47e3ff3365884ce"
PROBE_SHA256 = "227f71618250daf8f14a5a4650b24e95fbbdb65aa5daee00dce675ef0382e2e1"
GD10_SHA256 = "34a15631792001599d3db45d3f81e99c154f923bc01f0d8ed4bbfb7660737ecc"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_preflight_ok",
    "block_safety_observed", "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "d359744a318e37dce7bb5b16f7d4ad99868f5c3008da33ae9d33b418e9356d46",
    "block_safety_observed": "0f4e6c6106121102053b268cec1c7414911ac43be7f0f9ea4194c3251f4f48b1",
    "block_writer_result": "adbdb073a21128a2c3943e07a75b953558316cf43938ca9fc045bfaf5d26749c",
    "block_postflight_observed": "c942c5192c5ab3772a6babaf8dc60648016c9b8d6df407095e1710f937229632",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD10 needs the reviewed physical journal directory")
    gd09.reviewed_parent(directory, metadata)
    path = directory / "v7-GD09.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD09-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 10 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd09.PARENT_HASH or
            rows[1].get("stage") != 9 or
            rows[2].get("status") != 73 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd09.PROBE_SHA256 or
            rows[5].get("index") != 9 or
            rows[5].get("program_sha256") !=
                metadata["by_index"][9]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 74 or
            rows[9].get("index") != 9 or rows[9].get("gdnext") != 74 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((4, "write"), (8, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD09 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD09 {event} screen differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 73 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 74):
        raise RuntimeError("reviewed physical GD09 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK10.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD10 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 10 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD10 probe manifest differs")
    return row


class GD10Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 10 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD10 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD10-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 10 or program.resolve() != (PROBE_DIR / "GDBK10.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD10 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK10", "v7-GD10-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD10_WRITER_ENABLED:
            raise RuntimeError("physical GD10 writer remains disabled")
        if (index != 10 or program.resolve() !=
                (v7.PACKAGE / "stage-10-data.py").resolve() or
                digest(program.read_bytes()) != GD10_SHA256):
            raise RuntimeError("GD10 adapter received a different writer")
        screen = self.run_program(program, "GD10", "v7-GD10-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD10_WRITER_ENABLED:
        parser.error("physical GD10 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][10]["program_sha256"] != GD10_SHA256:
        raise RuntimeError("packaged GD10 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD10 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(10, GD10Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD10.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD10 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD10 package and physical-parent verification",
                      "GD10_program_sha256": GD10_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD10_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
