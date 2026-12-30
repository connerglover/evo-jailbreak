"""Guard then request Reset RAM from Python on a disposable GCFIXD fixture.

The generated program is research code, not a hardware installer. Its
preflight reads exact active Archive records and an erased GCFIXC span.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from install_checkpoint import record as checkpoint_record
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import RAM_CLEARED_SHA256


DEFAULT_SOURCE = ROOT / ".build/resident-reset-auto-9eieywcr/pre-checkpoint.flash"
DEFAULT_PACKAGE = ROOT / ".build/resident-bundle-usb-v3"
DEFAULT_COMPLETE = ROOT / ".build/resident-bundle-wrappers-4yeuj4cb/working.flash"
NAMES = ("GCFIXD", "EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA")
PREFLIGHT_SCREEN = "1f695c0111cf080bc17102707d8b0885ee41fefce75d4007f910f6c265abb186"
REFUSAL_SCREEN = "64f46f6ba126b8a6e2d6db8a2b90d696a17a7452dd2c654ac69469904cec7b2b"
STOP_DATA_SCREEN = "c5922014edbd883f0044f18308b87175a7ff86a9efa417636ef1934e3e804123"
STOP_TAIL_SCREEN = "d35bdef44ce3be3412bbc21e49a887fcb7b416d2b2845a99f14637ea53a48b62"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def name_check(name: str) -> str:
    tokens = [0xe800 + ord(letter) - ord("A") for letter in name]
    words = struct.unpack("<4I", struct.pack("<8H", *(tokens + [0] * (8 - len(tokens)))))
    name_bytes = 16 if name.startswith("GCFIX") else len(name) * 2
    return " && ".join([f"header[6] == {name_bytes}u"] +
                       [f"header[{index + 7}] == 0x{value:08x}u"
                        for index, value in enumerate(words)])


def build_programs(source: bytes, package: dict, output: Path) -> tuple[Path, Path, Path, Path, bytes]:
    indexed = {item.name: item for item in entries(source) if item.name in NAMES}
    if (len(indexed) != len(NAMES) - 1 or "EVCKPA" in indexed or
            any(indexed[name].status != 255 for name in NAMES[:-1])):
        raise RuntimeError("source lacks five active prerequisites or already has checkpoint")
    if any(item.name == "GCFIXC" for item in entries(source)):
        raise RuntimeError("source already contains GCFIXC")
    expected = {item["name"]: item for item in package["records"]}
    checkpoint_data, checkpoint_header = checkpoint_record(
        "EVCKPA", bytes.fromhex(package["checkpoint_manifest"]), 7, 23)
    checkpoint = checkpoint_data + checkpoint_header
    if (digest(checkpoint_data) != expected["EVCKPA"]["archive_data_sha256"] or
            digest(checkpoint_header) != expected["EVCKPA"]["archive_header_sha256"]):
        raise RuntimeError("generated checkpoint differs from wrapper package")
    old = indexed["GCFIXD"]
    if (digest(source[16 + old.data:16 + old.header]) !=
            package["source_hook_data_sha256"] or
            digest(source[16 + old.header:16 + old.header + 44]) !=
            package["source_hook_header_sha256"]):
        raise RuntimeError("resident hook differs from package")
    checks = []
    for index, name in enumerate(NAMES):
        item = indexed.get(name)
        block = (source[16 + item.data:16 + item.header + 44]
                 if item else checkpoint)
        if name != "GCFIXD":
            measured = expected[name]
            if (len(block) - 44 != ((measured["archive_length"] + 3) & ~3) or
                    digest((source[16 + item.data:16 + item.data + item.length]
                            if item else checkpoint_data)) !=
                    measured["archive_data_sha256"] or
                    digest((source[16 + item.header:16 + item.header + 44]
                            if item else checkpoint_header)) !=
                    measured["archive_header_sha256"]):
                raise RuntimeError(f"{name} differs from package")
        length = item.length if item else len(checkpoint_data)
        checks.append(
            f"        if ({name_check(name)}) {{\n"
            f"            if (status != 255u || header[3] != 17u ||\n"
            f"                    length != {length}u || seen[{index}] ||\n"
            f"                    fnv(data_address, padded + 44u) != 0x{fnv1a(block):08x}u)\n"
            f"                return TAG(45);\n"
            f"            seen[{index}] = 1u;\n"
            f"        }}")
    template = (ROOT / "payload/archive_resident_checkpoint_reset.c.in").read_text(
        encoding="utf-8")
    source_file = output / "guarded-reset.c"
    if len(checkpoint_data) % 4:
        raise RuntimeError("checkpoint data is not word aligned")
    assignments = "\n".join(
        [f"    data[{i}] = 0x{word:08x}u;" for i, word in enumerate(
            struct.unpack(f"<{len(checkpoint_data) // 4}I", checkpoint_data))] +
        [f"    wanted[{i}] = 0x{word:08x}u;" for i, word in enumerate(
            struct.unpack("<11I", checkpoint_header))])
    source_file.write_text(template.replace("@NEW_NAME_CHECK@", name_check("GCFIXC"))
                           .replace("@DATA_BYTES@", str(len(checkpoint_data)))
                           .replace("@DATA_WORDS@", str(len(checkpoint_data) // 4))
                           .replace("@WORD_ASSIGNMENTS@", assignments)
                           .replace("@RECORD_CHECKS@", "\n".join(checks)),
                           encoding="utf-8")
    no_reset, _ = compile_payload(source_file, output / "preflight", ("EVO_NO_RESET=1",))
    reset, _ = compile_payload(source_file, output / "reset")
    stop_data, _ = compile_payload(source_file, output / "stop-data",
                                   ("EVO_NO_RESET=1", "EVO_STOP_AFTER_DATA=1"))
    stop_tail, _ = compile_payload(source_file, output / "stop-tail",
                                   ("EVO_NO_RESET=1", "EVO_STOP_AFTER_TAIL=1"))
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    programs = []
    for name, payload in (("RSPRE", no_reset), ("RSRESET", reset),
                          ("RSDATA", stop_data), ("RSTAIL", stop_tail)):
        program = output / f"{name}.py"
        program.write_text("# Disposable emulator resident reset probe.\n" +
                           loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                           encoding="utf-8")
        programs.append(program)
    return programs[0], programs[1], programs[2], programs[3], checkpoint


def trial(label: str, source: bytes, program: Path, output: Path,
          bundle: Path, cli: Path, sender: Path) -> tuple[bytes, str, Path]:
    folder = output / label
    folder.mkdir()
    flash = folder / "working.flash"
    flash.write_bytes(source)
    state = folder / "sent.state"
    run(folder / "send.txt", str(sender), str(bundle), str(flash),
        str(program), program.stem, str(state))
    sent = flash.read_bytes()
    if sent[16 + 0x380000:16 + 0x1000000] != source[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError(f"{label} transfer changed Archive or signed images")
    screen = folder / "run.png"
    report = run(folder / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "1600000000",
                 "--save-state", str(folder / "run.state"),
                 "--screenshot", str(screen))
    return flash.read_bytes(), report, screen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--complete", type=Path, default=DEFAULT_COMPLETE)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-guarded-reset-", dir=ROOT / ".build"))
    source = args.source.read_bytes()
    package = json.loads((args.package / "manifest.json").read_text(encoding="utf-8"))
    preflight, request, stop_data, stop_tail, checkpoint = build_programs(
        source, package, output)
    protected = slice(16 + 0x380000, 16 + 0x1000000)
    free = host_chain(source)[2]
    ck_start = free - len(checkpoint) + 44

    checked, report, preflight_screen = trial("valid_preflight", source, preflight, output,
                               bundle, cli, sender)
    if ("resets: 0 " not in report or
            digest(preflight_screen.read_bytes()) != PREFLIGHT_SCREEN or
            checked[16 + ck_start:16 + free + 44] != checkpoint or
            checked[16 + 0x380000:16 + ck_start] !=
            source[16 + 0x380000:16 + ck_start] or
            checked[16 + free + 44:16 + 0x1000000] !=
            source[16 + free + 44:16 + 0x1000000] or
            any(e.name == "GCFIXC" for e in entries(checked))):
        raise RuntimeError("valid guarded checkpoint append changed unexpected flash")
    cases = {}
    for label, name in (("missing_module", "EVSD"), ("damaged_module", "EVSB")):
        changed = bytearray(source)
        item = next(e for e in entries(source) if e.name == name)
        at = 16 + (item.header + 4 if label == "missing_module" else item.data + 80)
        changed[at] = 0 if label == "missing_module" else changed[at] ^ 1
        refused, report, refused_screen = trial(label, bytes(changed), request, output,
                                   bundle, cli, sender)
        if ("resets: 0 " not in report or
                digest(refused_screen.read_bytes()) != REFUSAL_SCREEN or
                refused[protected] != bytes(changed)[protected]):
            raise RuntimeError(f"{label} did not refuse without flash change")
        cases[label] = {"resets": 0, "screen_sha256": digest(refused_screen.read_bytes())}

    completed, report, screen = trial("complete", source, request, output,
                                      bundle, cli, sender)
    if ("resets: 1 " not in report or
            digest(screen.read_bytes()) != RAM_CLEARED_SHA256 or
            any(e.name == "GCFIXC" for e in entries(completed))):
        raise RuntimeError("guarded request did not stop at RAM Cleared")
    complete_folder = output / "complete"
    home = complete_folder / "home.png"
    home_state = complete_folder / "home.state"
    report = run(complete_folder / "home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(complete_folder / "working.flash"),
                 "--load-state", str(complete_folder / "run.state"),
                 "--keys", "enter wait=300", "--max-cycles", "300000000",
                 "--save-state", str(home_state), "--screenshot", str(home))
    completed = (complete_folder / "working.flash").read_bytes()
    if ("resets: 1 " not in report or
            digest(home.read_bytes()) != HOME_SHA256 or
            completed[protected] != args.complete.read_bytes()[protected] or
            len([e for e in entries(completed) if e.name == "GCFIXC" and e.status == 255]) != 1):
        raise RuntimeError("guarded request did not reset and auto-complete")
    ram = read_ram(cli, bundle, complete_folder / "working.flash", home_state,
                   {"marker": (0x2014065c, 4), "checkpoint": (0x20140658, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    checkpoint_tag = int.from_bytes(ram["checkpoint"], "little")
    if (marker, checkpoint_tag) != (0x55, 0x02002e0f):
        raise RuntimeError("resident callback marker or checkpoint changed")
    data_only, report, data_screen = trial("stop_after_data", source, stop_data,
                                           output, bundle, cli, sender)
    if ("resets: 0 " not in report or
            digest(data_screen.read_bytes()) != STOP_DATA_SCREEN or
            data_only[16 + ck_start:16 + free] != checkpoint[:-44] or
            data_only[16 + free:16 + free + 44] != b"\xff" * 44 or
            data_only[16 + 0x380000:16 + ck_start] !=
            source[16 + 0x380000:16 + ck_start] or
            data_only[16 + free + 44:16 + 0x1000000] !=
            source[16 + free + 44:16 + 0x1000000]):
        raise RuntimeError("checkpoint data interruption changed unexpected flash")
    tail_only, report, tail_screen = trial("stop_after_tail", data_only, stop_tail,
                                           output, bundle, cli, sender)
    if ("resets: 0 " not in report or
            digest(tail_screen.read_bytes()) != STOP_TAIL_SCREEN or
            tail_only[16 + ck_start:16 + free] != checkpoint[:-44] or
            tail_only[16 + free:16 + free + 4] != b"\xff" * 4 or
            tail_only[16 + free + 4:16 + free + 44] != checkpoint[-40:] or
            tail_only[16 + 0x380000:16 + ck_start] !=
            source[16 + 0x380000:16 + ck_start] or
            tail_only[16 + free + 44:16 + 0x1000000] !=
            source[16 + free + 44:16 + 0x1000000]):
        raise RuntimeError("checkpoint header interruption changed unexpected flash")
    resumed, report, resumed_screen = trial("resume_after_tail", tail_only, request,
                                            output, bundle, cli, sender)
    if ("resets: 1 " not in report or
            digest(resumed_screen.read_bytes()) != RAM_CLEARED_SHA256 or
            any(e.name == "GCFIXC" for e in entries(resumed))):
        raise RuntimeError("partial checkpoint failed to resume through RAM clear")
    resume_folder = output / "resume_after_tail"
    resume_home = resume_folder / "home.png"
    resume_report = run(resume_folder / "home.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(resume_folder / "working.flash"),
                        "--load-state", str(resume_folder / "run.state"),
                        "--keys", "enter wait=300", "--max-cycles", "300000000",
                        "--screenshot", str(resume_home))
    if ("resets: 1 " not in resume_report or
            digest(resume_home.read_bytes()) != HOME_SHA256 or
            (resume_folder / "working.flash").read_bytes()[protected] !=
            args.complete.read_bytes()[protected]):
        raise RuntimeError("partial checkpoint resume differs from completed control")
    result = {"preflight": {"checkpoint_appended": True, "resets": 0,
                             "screen_sha256": digest(preflight_screen.read_bytes())},
              "refusals": cases, "request_resets": 1,
              "resident_callback_marker": f"0x{marker:02x}",
              "checkpoint_tag": f"0x{checkpoint_tag:08x}",
              "home_ok": True,
              "interrupted_checkpoint": {
                  "after_data_screen_sha256": digest(data_screen.read_bytes()),
                  "after_tail_screen_sha256": digest(tail_screen.read_bytes()),
                  "resumed_to_identical_archive": True},
              "archive_identical_to_cold_boot_control": True,
              "request_screen_sha256": digest(screen.read_bytes()),
              "scope": "disposable emulator; no physical calculator or hardware-safe reset API",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
