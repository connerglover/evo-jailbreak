"""GD06-only continuation pinned to reviewed GD05; writer disabled."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_gd05_usb as gd05
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GD06_WRITER_ENABLED = False
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "d10865257849542e9712e96b75a0dbf0c5d9357dcd62e02e568f692393aae0ec"
PARENT_FILE_SHA256 = "b3b6c6e05a6a272e77e487114f5c8f470328ab0ff9228b614543b08fe9a6f1ea"
INTENT_SHA256 = "7a99a08b2ba03967cf030867cdff4d1fa4c14a75ea0fd27f391e1745e22e65aa"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-06"
PROBE_MANIFEST_SHA256 = "4015568cddfeeaa71fc34e53edc1483eb8f6c23c44fa73057acdd1e9c4ed5629"
PROBE_SHA256 = "352450315d85abbdac2f64d5d2b9868c7947cbb75dd1e7eeade9cc7d9421aadc"
GD06_SHA256 = "d254cf39d0c1e62a42e7d33c62ef4880b9849e387a7831ccc0b64f28114b2abc"
PARENT_EVENTS = (
    "session_bound", "block_parent_bound", "block_preflight_ok",
    "block_safety_observed", "block_backup_checked", "block_writer_started", "block_writer_result",
    "block_postflight_observed", "block_backup_checked", "block_boundary_ok",
)
SCREEN_HASHES = {
    "block_preflight_ok": "0e9151f0641165f64d68fc940794e3b5b7d9cccbc9ada6ef3f51a80db7214d34",
    "block_safety_observed": "c80c22f0f71a7dde5099230ba089067a3f5c45e051187dbeb3d148662892781b",
    "block_writer_result": "65bc280a33d7aa38537eb8884b4cc1ef298d38b8e938586917afb80b3bd708d8",
    "block_postflight_observed": "d99a077e195efcf44a95f3d55e11ef7ea584f9bec226219f7a2bf1144b20f38d",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD06 needs the reviewed physical journal directory")
    gd05.reviewed_parent(directory, metadata)
    path = directory / "v7-GD05.jsonl"
    parent = v7.Journal(path)
    rows = parent.events()
    intent = directory / "GD05-writer-intent.json"
    if (digest(path.read_bytes()) != PARENT_FILE_SHA256 or
            len(rows) != 10 or
            tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != gd05.PARENT_HASH or
            rows[1].get("stage") != 5 or
            rows[2].get("status") != 69 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd05.PROBE_SHA256 or
            rows[5].get("index") != 5 or
            rows[5].get("program_sha256") !=
                metadata["by_index"][5]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 70 or
            rows[9].get("index") != 5 or rows[9].get("gdnext") != 70 or
            any(rows[i].get("phase") != phase or rows[i].get("count") != 13
                for i, phase in ((4, "write"), (8, "postflight"))) or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD05 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD05 {event} screen differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 69 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 70):
        raise RuntimeError("reviewed physical GD05 read-only results differ")
    return parent


def pinned_probe() -> dict:
    manifest = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK06.py"
    if (not manifest.is_file() or
            digest(manifest.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD06 probe differs")
    row = json.loads(manifest.read_text(encoding="utf-8"))
    if (row.get("stage") != 6 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD06 probe manifest differs")
    return row


class GD06Desktop(v7.DesktopUsb):
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 6 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD06 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD06-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 6 or program.resolve() != (PROBE_DIR / "GDBK06.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD06 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK06", "v7-GD06-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD06_WRITER_ENABLED:
            raise RuntimeError("physical GD06 writer remains disabled")
        if (index != 6 or program.resolve() !=
                (v7.PACKAGE / "stage-06-data.py").resolve() or
                digest(program.read_bytes()) != GD06_SHA256):
            raise RuntimeError("GD06 adapter received a different writer")
        screen = self.run_program(program, "GD06", "v7-GD06-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD06_WRITER_ENABLED:
        parser.error("physical GD06 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][6]["program_sha256"] != GD06_SHA256:
        raise RuntimeError("packaged GD06 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD06 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(6, GD06Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD06.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD06 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD06 package and physical-parent verification",
                      "GD06_program_sha256": GD06_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD06_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
