"""Transfer v7 modules, then request one guarded OS reset in the emulator.

The USB sender and Python runner continue from a saved guest state after EVSA,
so a cold boot cannot finish GCFIXC before the native reset request. This is
an emulator package control; it never connects to the physical calculator.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_resident_v7 import digest, verify as verify_build
from build_segmented_app_installer import fnv1a
from probe_launcher_capacity import read_ram
from probe_resident_guarded_reset import name_check
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import RAM_CLEARED_SHA256
from validate_resident_gated_order import record_bytes
from validate_resident_stage_gc import active_hashes
from validate_resident_v7_wrappers import ORDER, SIGNED, check_apps


SOURCE = ROOT / ".build/guest-resident-upgrade-kaawjczu/working.flash"
REFERENCE = ROOT / ".build/resident-v7-wrappers-zttau9r0/working.flash"
REFERENCE_SHA256 = "e40a8ff7be84763ba2d28a296580bdfc7616fa2e20b7d6128f100b690b5e05a2"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)
GUARDED = ("GCFIXD", "EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA")
BAD_EVSA_SCREEN_SHA256 = "a7a80c0b6df600f52ba2d09cb5b69c043fb5b25d7fa9b55ff49f2aa1a11151c0"


def named(image: bytes, name: str):
    return [item for item in entries(image) if item.name == name and item.status == 255]


def preserved(image: bytes, omit: set[str]) -> Counter[str]:
    result: Counter[str] = Counter()
    for item in entries(image):
        if item.status == 255 and item.name not in omit:
            result[digest(record_bytes(image, item))] += 1
    return result


def package_program(output: Path, source: bytes, reference: bytes,
                    wrappers: dict) -> tuple[Path, dict]:
    """Build the reset guard from verified App and wrapper record bytes."""
    records = {}
    lengths = {}
    old = named(source, "GCFIXD")
    if len(old) != 1:
        raise RuntimeError("v7 source lacks active GCFIXD")
    records["GCFIXD"] = record_bytes(source, old[0])
    lengths["GCFIXD"] = old[0].length
    for name in ORDER:
        found = named(reference, name)
        if len(found) != 1:
            raise RuntimeError(f"v7 reference lacks {name}")
        records[name] = record_bytes(reference, found[0])
        lengths[name] = found[0].length
    checkpoint = records["EVCKPA"]
    data, header = checkpoint[:-44], checkpoint[-44:]
    if len(data) != 124 or len(header) != 44:
        raise RuntimeError("v7 checkpoint size changed")
    expected_words = struct.unpack("<11I", header)
    assignments = "\n".join(
        [f"    data[{at}] = 0x{word:08x}u;"
         for at, word in enumerate(struct.unpack(f"<{len(data) // 4}I", data))] +
        [f"    wanted[{at}] = 0x{word:08x}u;"
         for at, word in enumerate(expected_words)])
    checks = []
    for index, name in enumerate(GUARDED):
        block = records[name]
        checks.append(
            f"        if ({name_check(name)}) {{\n"
            f"            if (status != 255u || header[3] != 17u ||\n"
            f"                    length != {lengths[name]}u || seen[{index}] ||\n"
            f"                    fnv(data_address, padded + 44u) != 0x{fnv1a(block):08x}u)\n"
            f"                return TAG(45);\n"
            f"            seen[{index}] = 1u;\n"
            f"        }}")
    template = (ROOT / "payload/archive_resident_checkpoint_reset.c.in").read_text(
        encoding="utf-8")
    for token, replacement in {
        "@NEW_NAME_CHECK@": name_check("GCFIXC"),
        "@DATA_BYTES@": str(len(data)),
        "@DATA_WORDS@": str(len(data) // 4),
        "@WORD_ASSIGNMENTS@": assignments,
        "@RECORD_CHECKS@": "\n".join(checks),
    }.items():
        template = template.replace(token, replacement)
    native = output / "reset-guard.c"
    native.write_text(template, encoding="utf-8")
    payload, _ = compile_payload(native, output / "reset-native")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    program = output / "GCRESET.py"
    program.write_text("# Disposable emulator v7 guarded reset trial.\n" +
                       loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                       encoding="utf-8")
    manifest = {
        "transfer_order": list(ORDER),
        "wrappers": {name: wrappers[name]["wrapper_sha256"] for name in ORDER},
        "guarded_records": {name: digest(records[name]) for name in GUARDED},
        "native_source_sha256": digest(native.read_bytes()),
        "reset_program_sha256": digest(program.read_bytes()),
        "reference_sha256": digest(reference),
        "scope": "disposable emulator only; never transfer GCRESET to hardware",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                          encoding="utf-8")
    return program, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--build-dir", type=Path,
                        default=ROOT / ".build/resident-v7-source-a")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    verify_build(build)
    index = json.loads((build / "v7-index.json").read_text(encoding="utf-8"))
    wrapper_index = json.loads((build / "wrappers/manifest.json").read_text(
        encoding="utf-8"))
    if tuple(wrapper_index["transfer_order"]) != ORDER:
        raise RuntimeError("v7 wrapper order changed")
    wrappers = {item["name"]: item for item in wrapper_index["records"]}
    if set(wrappers) != set(ORDER):
        raise RuntimeError("v7 wrapper set changed")
    source, reference = args.source.read_bytes(), args.reference.read_bytes()
    old, new = named(source, "GCFIXD"), named(reference, "GCFIXC")
    if (digest(reference) != REFERENCE_SHA256 or len(old) != 1 or
            len(new) != 1 or old[0].length != 12288 or
            digest(source[16 + old[0].data:16 + old[0].header]) !=
            index["target_data_sha256"] or
            reference[16 + new[0].data:16 + new[0].header] !=
            (build / "candidate/bundle/GCFIXC.data.bin").read_bytes() or
            source[SIGNED] != reference[SIGNED] or named(source, "GCFIXC")):
        raise RuntimeError("source D or completed v7 reference differs")

    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-v7-one-reset-", dir=ROOT / ".build"))
    package = output / "package"
    package.mkdir()
    program, manifest = package_program(package, source, reference, wrappers)
    flash = output / "working.flash"
    flash.write_bytes(source)
    state = None
    for name in ORDER:
        wrapper = Path(wrappers[name]["wrapper"])
        if digest(wrapper.read_bytes()) != wrappers[name]["wrapper_sha256"]:
            raise RuntimeError(f"{name} package wrapper changed")
        before = flash.read_bytes()
        free = host_chain(before)[2]
        if before[16 + free - 6144:16 + free + 44] != b"\xff" * 6188:
            raise RuntimeError(f"GCFIXC target occupied before {name}")
        state = output / f"send-{name}.state"
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(wrapper), name, str(state), "--native-file")
        current = flash.read_bytes()
        expected, actual = named(reference, name), named(current, name)
        if (len(expected) != 1 or len(actual) != 1 or
                record_bytes(current, actual[0]) != record_bytes(reference, expected[0]) or
                preserved(current, {name}) != active_hashes(before) or
                current[SIGNED] != source[SIGNED] or named(current, "GCFIXC")):
            raise RuntimeError(f"{name} transfer changed guarded records")
        print(f"{name}: transferred and verified", flush=True)
    assert state is not None
    staged = flash.read_bytes()
    (output / "pre-reset.flash").write_bytes(staged)

    # A wrong flash must not accept a saved state from the staged image.
    wrong = output / "wrong-flash.flash"
    wrong.write_bytes(source)
    rejected = subprocess.run(
        [str(sender), str(bundle), str(wrong), str(program), "GCRESET",
         str(output / "wrong-flash.state"), "--state-in", str(state)],
        capture_output=True, text=True, check=False)
    if (rejected.returncode == 0 or
            "save state was taken with other flash contents" not in rejected.stderr or
            wrong.read_bytes() != source):
        raise RuntimeError("state-in accepted a mismatched flash or wrote it")

    # Keep the guest in its post-EVSA state: a new cold boot would run GCFIXD.
    sent_reset = output / "send-GCRESET.state"
    run(output / "send-GCRESET.txt", str(sender), str(bundle), str(flash),
        str(program), "GCRESET", str(sent_reset), "--state-in", str(state))
    if flash.read_bytes()[PROTECTED] != staged[PROTECTED] or named(flash.read_bytes(), "GCFIXC"):
        raise RuntimeError("state-in transfer booted or changed Archive")

    # Damage EVSA in a separate flash so the resident callback and reset guard
    # must both refuse; the normal flash and state remain untouched.
    bad = bytearray(staged)
    evsa = named(staged, "EVSA")[0]
    bad[16 + evsa.data + 80] ^= 1
    bad_flash = output / "bad-EVSA.flash"
    bad_flash.write_bytes(bad)
    bad_state = output / "bad-EVSA-sent.state"
    run(output / "bad-EVSA-send.txt", str(sender), str(bundle), str(bad_flash),
        str(program), "GCRESET", str(bad_state))
    if bad_flash.read_bytes()[PROTECTED] != bytes(bad)[PROTECTED]:
        raise RuntimeError("negative control changed flash during transfer")
    bad_screen = output / "bad-EVSA.png"
    bad_report = run(output / "bad-EVSA.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(bad_flash), "--load-state", str(bad_state),
                     "--keys", KEYS, "--max-cycles", "1600000000",
                     "--screenshot", str(bad_screen))
    if ("resets: 0 " not in bad_report or
            digest(bad_screen.read_bytes()) != BAD_EVSA_SCREEN_SHA256 or
            bad_flash.read_bytes()[PROTECTED] != bytes(bad)[PROTECTED]):
        raise RuntimeError("damaged EVSA did not refuse without reset or flash write")

    run_screen, run_state = output / "reset.png", output / "reset.state"
    report = run(output / "reset.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent_reset),
                 "--keys", KEYS, "--max-cycles", "1600000000",
                 "--save-state", str(run_state), "--screenshot", str(run_screen))
    cleared = flash.read_bytes()
    if ("resets: 1 " not in report or
            digest(run_screen.read_bytes()) != RAM_CLEARED_SHA256 or
            cleared[PROTECTED] != staged[PROTECTED] or named(cleared, "GCFIXC")):
        raise RuntimeError("guarded deferred request did not stop at RAM Cleared")
    home, home_state = output / "home.png", output / "home.state"
    home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(run_state),
                      "--keys", "enter wait=300", "--max-cycles", "300000000",
                      "--save-state", str(home_state), "--screenshot", str(home))
    completed = flash.read_bytes()
    active_c = named(completed, "GCFIXC")
    old_d = [item for item in entries(completed) if item.name == "GCFIXD"]
    if ("resets: 1 " not in home_report or
            digest(home.read_bytes()) != HOME_SHA256 or len(active_c) != 1 or
            record_bytes(completed, active_c[0]) != record_bytes(reference, new[0]) or
            len(old_d) != 1 or old_d[0].status != 0 or
            preserved(completed, {"GCFIXC"}) != preserved(staged, {"GCFIXD"}) or
            completed[SIGNED] != source[SIGNED]):
        raise RuntimeError("resident callback did not complete after deferred reset")
    ram = read_ram(cli, bundle, flash, home_state,
                   {"marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    checkpoint = int.from_bytes(ram["checkpoint"], "little")
    if (marker, checkpoint) != (0x55, 0x02002e0f):
        raise RuntimeError("resident marker or checkpoint changed")
    check_apps(output, "one-reset", flash, home_state, bundle, cli)
    result = {
        "package_manifest_sha256": digest((package / "manifest.json").read_bytes()),
        "reset_program_sha256": manifest["reset_program_sha256"],
        "transfer_order": list(ORDER),
        "single_deferred_reset_requested": True,
        "mismatched_state_refused_without_flash_write": True,
        "damaged_EVSA_refused_without_reset_or_flash_write": True,
        "resident_callback_marker": f"0x{marker:02x}",
        "checkpoint_tag": f"0x{checkpoint:08x}",
        "GCFIXC_matches_independent_reference": True,
        "prior_active_records_and_signed_images_preserved": True,
        "home_and_apps_list_passed": True,
        "scope": "complete emulator-only v7 transfer and reset; no physical calculator",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
