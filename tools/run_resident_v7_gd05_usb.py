"""GD05-only continuation pinned to reviewed GD04; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd04_usb as gd04
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD05_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "2f3a0c01ec6344d6926e0147668c9f0be4dd6e7962d76a72c439c3552cc2a30c"
PARENT_FILE_SHA256 = "a93a376296c8cd12827dcdea575b1a2386f1283a8945648f67e46fb1714a180c"
INTENT_SHA256 = "058650373c225315bd22075b79d52bdab6f0f22d5631cc9cab44205a311d6e55"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-05"
PROBE_MANIFEST_SHA256 = "20d257f477b159d1311cd454b2673d3dac4e9a47f30a570629d52f4631faf4f6"
PROBE_SHA256 = "aaaab1d5e1887d2e1a561fc3214b82a9075f2b4ce9b6d2fc4bfe8adf53845184"
GD05_SHA256 = "dc76fcd790571cba7170c9edcd31269994e4f506145825b016e6924386b57a4b"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_preflight_ok",
    "block_safety_observed", "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "1e97e99fc94537d13a00483da276fd6ac6945876857e32b1b52c7d6815297d7b",
    "block_safety_observed": "4b77d3835bf21fc785b044b6ee5704506b5ed51ed285a93939195ecbb80010fd",
    "block_writer_result": "0017e70e345d043279616e75f1ee76098a04fa6860c3cd25ca5da3ded413d168",
    "block_postflight_observed": "0e9151f0641165f64d68fc940794e3b5b7d9cccbc9ada6ef3f51a80db7214d34",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD05 needs the reviewed physical journal directory")
    gd04.reviewed_parent(directory, metadata)
    path = directory / "v7-GD04.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD04-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 10 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd04.PARENT_HASH or
            rows[1].get("stage") != 4 or
            rows[2].get("status") != 68 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd04.PROBE_SHA256 or
            rows[5].get("index") != 4 or
            rows[5].get("program_sha256") !=
                metadata["by_index"][4]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 69 or
            rows[9].get("index") != 4 or rows[9].get("gdnext") != 69 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((4, "write"), (8, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD04 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD04 {event} screen differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 68 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 69):
        raise RuntimeError("reviewed physical GD04 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK05.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD05 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 5 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD05 probe manifest differs")
    return row


class GD05Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 5 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD05 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD05-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 5 or program.resolve() != (PROBE_DIR / "GDBK05.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD05 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK05", "v7-GD05-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD05_WRITER_ENABLED:
            raise RuntimeError("physical GD05 writer remains disabled")
        if (index != 5 or program.resolve() !=
                (v7.PACKAGE / "stage-05-data.py").resolve() or
                digest(program.read_bytes()) != GD05_SHA256):
            raise RuntimeError("GD05 adapter received a different writer")
        screen = self.run_program(program, "GD05", "v7-GD05-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD05_WRITER_ENABLED:
        parser.error("physical GD05 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][5]["program_sha256"] != GD05_SHA256:
        raise RuntimeError("packaged GD05 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD05 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(5, GD05Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD05.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD05 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD05 package and physical-parent verification",
                      "GD05_program_sha256": GD05_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD05_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
