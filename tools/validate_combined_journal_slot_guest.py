"""Exercise one guarded EVJOUR progress slot in a disposable emulator guest.

Uses a copied stock flash with a guest-created journal. The first combined
stage output is seeded on that copy to isolate the slot writer. No calculator
USB port or sibling emulator source is accessed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import ARCHIVE_FLOOR, ARCHIVE_TOP, entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_combined_checkpoint_journal_v1 import (SLOTS_AT, binding, build_record,
                                                read as read_journal)
from validate_archive_wrap import KEYS, run
from validate_combined_journal_archive_guest import (HOOK, MODEL, NAME, INNER_AT,
                                                      directory, os_record, sha)


SOURCE = ROOT / ".build/journal-archive-guest-cuvjz422/working.flash"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
TEMPLATE = ROOT / "payload/combined_journal_slot_guest.c.in"
EXPECTED_SCREENS = {
    "torn_first_word": "86cb797b11580ead30d6092e022507369a6476128cb163d36e77a4b9dd312287",  # JSTEP 50
    "resume": "9b1302a7f95e5acaf81afaaa169a9a141481c8d91bd5ff1a59f6a34f7e4ae02f",  # JSTEP 42
    "duplicate": "42176c45c3c39558574c46f8a38336b39414b4e25c4a14efef0f6e28e52a354c",  # JSTEP 43
    "wrong-digest": "abfdf36fc8a2ef6a3ddc79b2101e20033082459a5de81ec8335e465e2d267631",  # JSTEP 46
    "stale-address": "cbb73cbc0553a7f18cb6e26804fd2ae2032bf48d5c6132af6cad4ffca60dcec6",  # JSTEP 46
    "stage-incomplete": "12dd629821fdc36af8d8079d53421861fd41530a1480b01f3c1d7d9bba679886",  # JSTEP 48
    "wrong-slot-order": "375618bad331736b3080061abdd5e6663d68be5d055128ef26ad2c09b31f03aa",  # JSTEP 45
}


def assignments(name: str, raw: bytes) -> str:
    if len(raw) % 4:
        raise ValueError("word array is not aligned")
    return "\n".join(f"    {name}[{index}] = 0x{word:08x}u;"
                     for index, word in enumerate(struct.unpack(f"<{len(raw)//4}I", raw)))


def build_writer(output: Path, name: str, header_at: int, data: bytes,
                 header: bytes, stage_at: int, stage: bytes, token: bytes,
                 *, stop: bool = False, slot_index: int = 0) -> Path:
    if (len(data) != 1064 or len(header) != 44 or
            (len(stage) != 1 and (not stage or len(stage) % 4)) or len(token) != 8):
        raise ValueError("writer geometry differs")
    data_start = header_at - len(data)
    if (not ARCHIVE_FLOOR + len(data) <= header_at <= ARCHIVE_TOP or
            header_at % 4 or
            not ARCHIVE_FLOOR <= stage_at <= ARCHIVE_TOP + 44 or
            len(stage) > ARCHIVE_TOP + 44 - stage_at or
            not (stage_at >= header_at + 44 or
                 (stage_at <= data_start and len(stage) <= data_start - stage_at))):
        raise ValueError("journal header or stage target is outside guarded Archive bounds")
    stage_count = struct.unpack_from("<I", data, INNER_AT + 12)[0]
    if not 0 <= slot_index < stage_count or stage_count > 120:
        raise ValueError("journal slot index differs")
    source = output / f"{name}.c"
    replacements = {
        "@HEADER_AT@": f"0x{header_at:08x}", "@DATA_BYTES@": str(len(data)),
        "@DATA_WORDS@": str(len(data) // 4),
        "@SLOT_WORD@": str((INNER_AT + SLOTS_AT + slot_index * 8) // 4),
        "@STAGE_AT@": f"0x{stage_at:08x}", "@STAGE_BYTES@": str(len(stage)),
        "@STAGE_WORDS@": str(max(1, len(stage) // 4)),
        "@STAGE_BYTE_VALUE@": str(stage[0]),
        "@WORD0@": f"0x{int.from_bytes(token[:4], 'little'):08x}",
        "@WORD1@": f"0x{int.from_bytes(token[4:], 'little'):08x}",
        "@ASSIGNMENTS@": "\n".join((assignments("wanted_header", header),
                                     assignments("wanted_data", data),
                                     assignments("wanted_stage", stage if len(stage) != 1 else stage + b"\0" * 3))),
    }
    code = TEMPLATE.read_text("utf-8")
    for key, value in replacements.items():
        if code.count(key) != 1:
            raise RuntimeError(f"missing or repeated template field {key}")
        code = code.replace(key, value)
    source.write_text(code, "utf-8")
    defines = ((("STOP_AFTER_FIRST_WORD",) if stop else ()) +
               (("STAGE_SINGLE_BYTE",) if len(stage) == 1 else ()))
    payload, _ = compile_payload(source, output / f"{name}-build", defines)
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    if loader.count("    print('NATIVE', entry())") != 1:
        raise RuntimeError("loader output changed")
    program = output / f"{name}.py"
    program.write_text("# Disposable EVJOUR slot experiment; never use on hardware.\n" +
                       loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                             .replace("    print('NATIVE', entry())",
                                      "    print('JSTEP', entry())"), "utf-8")
    return program


def guest_run(output: Path, label: str, source: bytes, program: Path,
              sender: Path, cli: Path, bundle: Path) -> tuple[bytes, str, Path]:
    flash = output / f"{label}.flash"
    flash.write_bytes(source)
    state = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), program.stem, str(state))
    if flash.read_bytes()[PERSISTENT] != source[PERSISTENT]:
        raise RuntimeError(f"{label}: transfer wrote persistent flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    if "resets: 0 " not in report or after[SIGNED] != source[SIGNED]:
        raise RuntimeError(f"{label}: guest reset or signed image changed")
    return after, sha(screen.read_bytes()), screen


def main() -> dict:
    manifest = json.loads(MODEL.read_text("utf-8"))
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    inner, inner_header = build_record(manifest, hook_data, hook_header)
    data, header = os_record(inner, inner_header)
    base = SOURCE.read_bytes()
    journal = [item for item in entries(base)
               if item.name == NAME and item.status == 255]
    if len(journal) != 1 or journal[0].length != len(data):
        raise RuntimeError("guest-created EVJOUR record differs")
    item = journal[0]
    if (base[16 + item.data:16 + item.data + len(data)] != data or
        base[16 + item.header:16 + item.header + 44] != header):
        raise RuntimeError("guest-created EVJOUR bytes differ")
    _, targets = binding(manifest, hook_data, hook_header)
    stage_at, stage = targets[0]
    if (len(stage) != 256 or
        base[16 + stage_at:16 + stage_at + len(stage)] != b"\xff" * len(stage)):
        raise RuntimeError("synthetic first-stage target is not erased")
    ready = bytearray(base)
    ready[16 + stage_at:16 + stage_at + len(stage)] = stage
    ready = bytes(ready)
    digest, _ = binding(manifest, hook_data, hook_header)
    token = hashlib.sha256(b"EVJRNL1\0" + digest + struct.pack("<I", 0)).digest()[:8]
    slot = 16 + item.data + INNER_AT + SLOTS_AT
    if ready[slot:slot + 8] != b"\xff" * 8:
        raise RuntimeError("first journal slot is not erased")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-slot-guest-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    full = build_writer(output, "JSFULL", item.header, data, header,
                        stage_at, stage, token)
    stopped = build_writer(output, "JSSTOP", item.header, data, header,
                           stage_at, stage, token, stop=True)
    stale = build_writer(output, "JSSTALE", item.header - len(data) - 44,
                         data, header, stage_at, stage, token)
    outcomes = {}
    first, screen, _ = guest_run(output, "first-word", ready, stopped,
                                  sender, cli, bundle)
    expected = bytearray(ready)
    expected[slot:slot + 4] = token[:4]
    if first[PERSISTENT] != expected[PERSISTENT]:
        raise RuntimeError("first-word stop changed bytes outside slot word")
    model_header = bytearray(header)
    struct.pack_into("<I", model_header, 16, 1024)
    inner_at = 16 + item.data + INNER_AT
    progress = read_journal(first[inner_at:inner_at + 1024],
                            bytes(model_header), manifest, hook_data, hook_header)
    if (progress.completed, progress.pending) != (0, "word-prefix"):
        raise RuntimeError("host model did not recognize torn first word")
    if screen != EXPECTED_SCREENS["torn_first_word"]:
        raise RuntimeError("torn-word result differs")
    outcomes["torn_first_word"] = screen
    complete, screen, _ = guest_run(output, "resume", first, full,
                                     sender, cli, bundle)
    expected[slot + 4:slot + 8] = token[4:]
    if complete[PERSISTENT] != expected[PERSISTENT]:
        raise RuntimeError("resume changed bytes outside final slot word")
    progress = read_journal(complete[inner_at:inner_at + 1024],
                            bytes(model_header), manifest, hook_data, hook_header)
    if (progress.completed, progress.pending) != (1, "erased"):
        raise RuntimeError("host model did not accept committed first slot")
    if screen != EXPECTED_SCREENS["resume"]:
        raise RuntimeError("resume result differs")
    outcomes["resume"] = screen
    duplicate, screen, _ = guest_run(output, "duplicate", complete, full,
                                      sender, cli, bundle)
    if duplicate[PERSISTENT] != complete[PERSISTENT]:
        raise RuntimeError("duplicate commit changed persistent flash")
    if screen != EXPECTED_SCREENS["duplicate"]:
        raise RuntimeError("duplicate result differs")
    outcomes["duplicate"] = screen
    completed_flash = output / "resume.flash"
    cold_state = output / "completed-cold.state"
    cold = run(output / "completed-cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(completed_flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state))
    if ("resets: 0 " not in cold or
            completed_flash.read_bytes()[PERSISTENT] != complete[PERSISTENT]):
        raise RuntimeError("cold boot changed the committed journal")
    directory(output, "completed-cold", cli, bundle, completed_flash, cold_state)
    for label, mutated, program in (
        ("wrong-digest", bytearray(ready), full),
        ("stale-address", bytearray(ready), stale),
        ("stage-incomplete", bytearray(base), full),
        ("wrong-slot-order", bytearray(ready), full),
    ):
        if label == "wrong-digest":
            mutated[16 + item.data + INNER_AT + 16] ^= 1
        elif label == "wrong-slot-order":
            mutated[slot + 4:slot + 8] = token[4:]
        before = bytes(mutated)
        after, screen, _ = guest_run(output, label, before, program,
                                     sender, cli, bundle)
        if after[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{label}: refusal changed persistent flash")
        if screen != EXPECTED_SCREENS[label]:
            raise RuntimeError(f"{label}: refusal screen differs")
        outcomes[label] = screen
    result = {"scope": "one EVJOUR slot, synthetic completed stage, emulator only",
              "slot_vma": hex(item.data + INNER_AT + SLOTS_AT),
              "stage_vma": hex(stage_at), "token_hex": token.hex(),
              "writer_sha256": sha(full.read_bytes()),
              "first_word_only": True, "resume_second_word_only": True,
              "completed_cold_directory_visible": True,
              "duplicate_and_refusals_no_write": True,
              "screens": outcomes, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
