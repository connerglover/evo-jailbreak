"""Test interrupted v6 data, header-tail, and retirement guest stages.

All interrupted flash images are synthetic disposable emulator fixtures.
No serial port or physical calculator is accessed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, KEYS as PYTHON_KEYS, run


SOURCE_SHA256 = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
FINAL_SHA256 = "a99b5bfb0c9bc8fe219666deac7c0805aceb5dbc34892ca184aa28a6ccb52f98"
SUCCESS_SHA256 = "e8cb17a55e3ffdab703ddb05c9d328d5028ba6c37d3a4ee2c83c822fbf1e60e1"
REFUSAL_SHA256 = "8d2ac9cc59faf3238a792986db45e58b52396bc776a7c329011b22d825d98b8a"
LAYOUT_REFUSAL_SHA256 = "0d1f01554bc8f46faa4b143aca60fb75f4bb5ea55c2a649a60949e51e7c5b877"
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_ui(case: Path, flash: Path, cli: Path, bundle: Path) -> None:
    before = flash.read_bytes()
    state = case / "home.state"
    home = case / "home.png"
    report = run(case / "home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(home))
    if "resets: 0 " not in report or digest(home.read_bytes()) != HOME_SHA256:
        raise RuntimeError(f"cold Home failed for {case.name}")
    apps = case / "apps.png"
    report = run(case / "apps.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(apps))
    if ("resets: 0 " not in report or
            digest(apps.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            flash.read_bytes()[SIGNED] != before[SIGNED] or
            flash.read_bytes()[ARCHIVE] != before[ARCHIVE]):
        raise RuntimeError(f"Apps list or flash changed for {case.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-dir", type=Path,
                        default=ROOT / ".build/resident-v6-eager-candidate-retryall/candidate")
    parser.add_argument("--source-flash", type=Path,
                        default=ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash")
    parser.add_argument("--installed-flash", type=Path,
                        default=ROOT / ".build/guest-resident-upgrade-1wkpp905/working.flash")
    args = parser.parse_args()
    stage_dir = args.stage_dir.resolve()
    manifest = json.loads((stage_dir / "manifest.json").read_text(encoding="utf-8"))
    source = args.source_flash.read_bytes()
    installed = args.installed_flash.read_bytes()
    data = (stage_dir / "GCFIXD.data.bin").read_bytes()
    header = (stage_dir / "GCFIXD.header.bin").read_bytes()
    if (digest(source) != SOURCE_SHA256 or digest(installed) != FINAL_SHA256 or
            digest(data) != manifest["target_data_sha256"] or
            digest(header) != manifest["target_header_sha256"]):
        raise RuntimeError("v6 source, installed fixture, or package differs")
    stages = {item["index"]: item for item in manifest["stages"]}
    start = 16 + manifest["target_data_vma"]
    free = 16 + manifest["target_header_vma"]
    status = 16 + int(stages[50]["target_vma"], 16)
    output = Path(tempfile.mkdtemp(prefix="resident-v6-stage-interruptions-",
                                   dir=ROOT / ".build"))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    results = {}

    def stage_case(name: str, image: bytearray, index: int,
                   expected: bytearray | None, *, ui: bool = False,
                   refusal_hash: str = REFUSAL_SHA256) -> None:
        case = output / name
        case.mkdir()
        flash = case / "working.flash"
        flash.write_bytes(image)
        stage = stages[index]
        program = Path(stage["program"]).resolve()
        if digest(program.read_bytes()) != stage["program_sha256"]:
            raise RuntimeError(f"stage {index} script differs")
        sent = case / "sent.state"
        run(case / "send.txt", str(sender), str(bundle), str(flash),
            str(program), "INSTALL", str(sent))
        if (flash.read_bytes()[ARCHIVE] != image[ARCHIVE] or
                flash.read_bytes()[SIGNED] != image[SIGNED]):
            raise RuntimeError(f"{name} transfer changed persistent flash")
        screen = case / "result.png"
        report = run(case / "result.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        wanted = image if expected is None else expected
        screen_hash = refusal_hash if expected is None else SUCCESS_SHA256
        if ("resets: 0 " not in report or digest(screen.read_bytes()) != screen_hash or
                after[ARCHIVE] != wanted[ARCHIVE] or after[SIGNED] != source[SIGNED]):
            raise RuntimeError(f"{name} did not produce the guarded result")
        if ui:
            check_ui(case, flash, cli, bundle)
        results[name] = {"stage": index, "success": expected is not None,
                         "cold_home_and_apps": ui, "evidence_dir": str(case)}
        print(f"{name}: passed", flush=True)

    # First data block: one interrupted byte, a 128-byte word prefix, and an
    # impossible zero bit where the expected first data byte has a one bit.
    first = bytearray(source)
    first[start] = data[0]
    completed = bytearray(first)
    completed[start:start + 256] = data[:256]
    stage_case("data-byte-prefix", first, 0, completed, ui=True)
    words = bytearray(source)
    words[start:start + 128] = data[:128]
    completed_words = bytearray(words)
    completed_words[start:start + 256] = data[:256]
    stage_case("data-word-prefix", words, 0, completed_words)
    stage_case("data-complete-retry", bytearray(completed), 0,
               bytearray(completed))
    bad_data = bytearray(source)
    bad_data[start] = data[0] & (data[0] - 1)
    stage_case("data-incompatible", bad_data, 0, None)

    # The tail stays invisible until the magic stage. Keep the old hook active.
    base_tail = bytearray(installed)
    base_tail[status] = 255
    base_tail[free:free + 44] = bytes([255]) * 44
    tail_byte = bytearray(base_tail)
    tail_byte[free + 4:free + 6] = header[4:6]
    completed_tail = bytearray(tail_byte)
    completed_tail[free + 4:free + 44] = header[4:]
    stage_case("tail-byte-prefix", tail_byte, 48, completed_tail, ui=True)
    tail_words = bytearray(base_tail)
    tail_words[free + 4:free + 24] = header[4:24]
    completed_tail_words = bytearray(tail_words)
    completed_tail_words[free + 4:free + 44] = header[4:]
    stage_case("tail-word-prefix", tail_words, 48, completed_tail_words)
    stage_case("tail-complete-retry", bytearray(completed_tail), 48,
               bytearray(completed_tail))
    bad_tail = bytearray(base_tail)
    bad_tail[free + 4] = 0xfe  # desired byte is 0xff: a zero bit cannot be restored
    stage_case("tail-incompatible", bad_tail, 48, None)

    # A partly cleared status is no longer active. The complete GCFIXD hook
    # keeps boot working while retirement is retried to status zero.
    for label, value in (("retire-active", 255), ("retire-partial", 0x7f),
                         ("retire-complete", 0)):
        old = bytearray(installed)
        old[status] = value
        retired = bytearray(old)
        retired[status] = 0
        stage_case(label, old, 50, retired, ui=(value == 0x7f))
    bad_replacement = bytearray(installed)
    bad_replacement[status] = 255
    bad_replacement[start] = data[0] & (data[0] - 1)
    stage_case("retire-corrupt-replacement", bad_replacement, 50, None,
               refusal_hash=LAYOUT_REFUSAL_SHA256)

    summary = {"cases": results, "source_sha256": SOURCE_SHA256,
               "installed_sha256": FINAL_SHA256,
               "scope": "synthetic interrupted flash in disposable emulator only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
