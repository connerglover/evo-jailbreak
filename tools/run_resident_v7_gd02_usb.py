"""Reviewed-parent GD02 USB candidate with one guarded physical writer.

Read-only preflight and safety phases leave one RAM Python program for manual
removal. The write phase requires fresh status and safety screens after an
independent review enabled this stage only. No later stage is accepted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from resident_block_ocr import decode_block
from resident_gd01_safety_ocr import decode_safety
from resident_status_ocr import decode as decode_status
import run_resident_v7_next_guest as continuation
import run_resident_v7_stage1_usb as stage1
import run_resident_v7_usb as v7


PHYSICAL_GD02_WRITER_ENABLED = True
DIRECTORY = v7.PHYSICAL_PROBE_DIR
PARENT_HASH = "e84a0299ab1c01aa8a89b6aaaa183f602fff8062387bfecea55ebb30c6494644"
INTENT_SHA256 = "b3710af2c43cdd53ad3466b1bbc33d625d504b824997f7c3cb047baeace1310e"
PROBE_DIR = v7.ROOT / ".build/v7-next-block-probe-02"
PROBE_MANIFEST_SHA256 = "84b3fba3f62d495370d3003eb8369cdbe450fc8f3e361ed701e8f9f582da5a7e"
PROBE_SHA256 = "487b46855920c269c48ea78e75ff70f1e4caba13300f0726d625bd7512937cf4"
GD02_SHA256 = "4731de05c0ff01de5d9b854a4eed2d49cb7634e46517cf055f7da635ea6908bd"
PARENT_EVENTS = (
    "session_bound", "stage_zero_bound", "visible_backup_checked",
    "stage_one_preflight_ok", "visible_backup_checked",
    "stage_one_safety_observed", "visible_backup_checked",
    "stage_one_writer_started", "stage_one_writer_result",
    "visible_backup_checked", "stage_one_postflight_observed",
    "stage_one_boundary_ok",
)
SCREEN_HASHES = {
    "stage_one_preflight_ok": "af974d056765e367cf07fe5ee3c7140ff42b6aeabc76ce1feaaea09e1147943d",
    "stage_one_safety_observed": "1317bc0c8c7b61db19c57395d7cd4bfe84ff2bf6bd154cf01d5114d782dd3d03",
    "stage_one_writer_result": "acedff06c6f9685a6f18ef0b602e2d9d372248ac2538a317822126e31e2a3a45",
    "stage_one_postflight_observed": "94a58cabdc6f72af53f9a40b30b9aafaf47d61d51d36c6f807b677a1e3503365",
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def reviewed_parent(directory: Path, metadata: dict,
                    expected_hash: str = PARENT_HASH) -> v7.Journal:
    if directory.resolve() != DIRECTORY.resolve():
        raise RuntimeError("GD02 needs the reviewed physical journal directory")
    zero = v7.Journal(directory / "v7-probe.jsonl").events()
    parent = v7.Journal(directory / "v7-stage1.jsonl")
    rows = parent.events()
    intent = directory / "v7-stage1-gd01-writer-intent.json"
    if (not zero or zero[-1].get("hash") != stage1.STAGE_ZERO_LAST_HASH or
            len(rows) != 12 or tuple(row.get("event") for row in rows) != PARENT_EVENTS or
            rows[-1].get("hash") != expected_hash or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[1].get("parent_hash") != stage1.STAGE_ZERO_LAST_HASH or
            rows[7].get("index") != 1 or
            rows[7].get("program_sha256") !=
            metadata["by_index"][1]["program_sha256"] or
            rows[8].get("result") != "NATIVE 42" or
            rows[11].get("index") != 1 or rows[11].get("gdnext") != 66 or
            not intent.is_file() or digest(intent.read_bytes()) != INTENT_SHA256):
        raise RuntimeError("reviewed physical GD01 journal or intent differs")
    for row in rows:
        event = row["event"]
        if event not in SCREEN_HASHES:
            continue
        screen = Path(row.get("screenshot", ""))
        expected = SCREEN_HASHES[event]
        if (not screen.is_file() or
                screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"reviewed physical GD01 {event} screen differs")
    if (decode_status(Path(rows[3]["screenshot"])) != 65 or
            decode_safety(Path(rows[5]["screenshot"])) != 42 or
            decode_status(Path(rows[10]["screenshot"])) != 66):
        raise RuntimeError("reviewed physical GD01 read-only results differ")
    # The generic controller also verifies the writer/result screen and the
    # manifest stage hash before any phase can proceed.
    return parent


def pinned_probe() -> dict:
    manifest_path = PROBE_DIR / "manifest.json"
    program = PROBE_DIR / "GDBK02.py"
    if (not manifest_path.is_file() or
            digest(manifest_path.read_bytes()) != PROBE_MANIFEST_SHA256 or
            not program.is_file() or digest(program.read_bytes()) != PROBE_SHA256):
        raise RuntimeError("reviewed source-generated GD02 probe differs")
    row = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (row.get("stage") != 2 or row.get("program_sha256") != PROBE_SHA256 or
            Path(row.get("program", "")).resolve() != program.resolve()):
        raise RuntimeError("reviewed GD02 probe manifest differs")
    return row


class GD02Desktop(v7.DesktopUsb):
    # Image exports reopen the serial client for each reviewed variable. A
    # 30-second process kill hit Image7 before any GD02 probe or writer. Give
    # read-only exports time to finish; never retry a timeout automatically.
    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        if index != 2 or phase not in ("preflight", "postflight"):
            raise RuntimeError("GD02 adapter received a different stage or phase")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-GD02-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        if (index != 2 or program.resolve() != (PROBE_DIR / "GDBK02.py").resolve() or
                digest(program.read_bytes()) != PROBE_SHA256):
            raise RuntimeError("GD02 adapter received a different safety probe")
        screen = self.run_program(program, "GDBK02", "v7-GD02-independent-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        if not PHYSICAL_GD02_WRITER_ENABLED:
            raise RuntimeError("physical GD02 writer remains disabled")
        if (index != 2 or program.resolve() !=
                (v7.PACKAGE / "stage-02-data.py").resolve() or
                digest(program.read_bytes()) != GD02_SHA256):
            raise RuntimeError("GD02 adapter received a different writer")
        screen = self.run_program(program, "GD02", "v7-GD02-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    if args.phase == "write" and not PHYSICAL_GD02_WRITER_ENABLED:
        parser.error("physical GD02 writer remains disabled pending independent review")
    metadata = v7.package()
    if metadata["by_index"][2]["program_sha256"] != GD02_SHA256:
        raise RuntimeError("packaged GD02 writer differs")
    probe = pinned_probe()
    if args.phase:
        if not args.port or not args.journal_dir:
            parser.error("GD02 phase needs explicit port and reviewed journal directory")
        directory = args.journal_dir.resolve()
        parent = reviewed_parent(directory, metadata)
        with v7.stage_lock(directory):
            runner = continuation.BlockController(2, GD02Desktop(args.port, directory),
                v7.Journal(directory / "v7-GD02.jsonl"), parent, PARENT_HASH,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("port and journal directory require a GD02 phase")
    reviewed_parent(DIRECTORY, metadata)
    print(json.dumps({"mode": "offline GD02 package and physical-parent verification",
                      "GD02_program_sha256": GD02_SHA256,
                      "probe_sha256": PROBE_SHA256,
                      "parent_hash": PARENT_HASH,
                      "physical_writer_enabled": PHYSICAL_GD02_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
