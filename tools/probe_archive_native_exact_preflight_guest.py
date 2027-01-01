"""Check two archived Python modules byte-for-byte before importing either.

This host-seeded OS 7.1 emulator control reads Archive and writes no flash.
It is not an installer and does not alter the guarded stage builder.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import sha
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED


EXPECTED_PAYLOAD_SHA256 = "838375927349e9a11ccd050f728bfa1bda29f3f93bd1c53b3e3fc6432983fd70"
EXPECTED_SCREENS = {
    "valid": "b2336f5b44aeb7f94da98e35864be0a5d7c6e9f970c19077393b52832d0c9394",
    "mutated_first": "de83e8d5534ce83dcfa96af6b0a9b912ea81f7c1dfe3ceb564b9e58f1cf4bbc6",
    "mutated_second": "de83e8d5534ce83dcfa96af6b0a9b912ea81f7c1dfe3ceb564b9e58f1cf4bbc6",
}


def aligned_record(text: str, name: str) -> tuple[bytes, bytes]:
    for padding in range(4):
        source = (text + "#" * padding + "\n").encode("ascii")
        try:
            return encode(name, source)
        except RuntimeError:
            pass
    raise RuntimeError("module source did not align")


def exact_preflight(output: Path, records: list[tuple[int, bytes]]) -> bytes:
    # Each record includes its data and 44-byte Archive header. Literal bytes
    # in .text allow exact comparison without a self-referential hash.
    lines = [".syntax unified", ".thumb", ".global evo_entry", ".type evo_entry,%function",
             "evo_entry:", "    push {r4-r7,lr}"]
    for index, (address, record) in enumerate(records):
        if not 1 <= len(record) <= 255:
            raise RuntimeError("bounded preflight record length differs")
        lines += [f"    ldr r4,=0x{address:08x}", f"    adr r5,expected_{index}",
                  f"    movs r6,#{len(record)}", f"check_{index}:",
                  "    ldrb r0,[r4]", "    ldrb r1,[r5]", "    cmp r0,r1",
                  "    bne mismatch", "    adds r4,#1", "    adds r5,#1",
                  "    subs r6,#1", f"    bne check_{index}"]
    lines += ["    movs r0,#85", "    pop {r4-r7,pc}",
              "mismatch:", "    movs r0,#91", "    pop {r4-r7,pc}", ".align 2"]
    for index, (_, record) in enumerate(records):
        lines += [f"expected_{index}:"]
        for offset in range(0, len(record), 16):
            lines.append("    .byte " + ",".join(str(x) for x in record[offset:offset + 16]))
        lines.append(".align 2")
    lines.append(".ltorg")
    asm = output / "exact-preflight.S"
    asm.write_text("\n".join(lines) + "\n", encoding="ascii")
    payload, _ = compile_payload(asm, output / "preflight-build")
    return payload


def controller_source(payload: bytes) -> str:
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    marker = "    print('NATIVE', entry())"
    if loader.count(marker) != 1:
        raise RuntimeError("native loader layout differs")
    body = ("    result = entry()\n"
            "    if result == 42:\n"
            "        print('PREFLIGHT', result)\n"
            "        import COMBA\n"
            "        import COMBB\n"
            "    else:\n"
            "        print('REFUSE', result)")
    return loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(marker, body)


def main() -> dict:
    base = SOURCE.read_bytes()
    if sha(base) != SOURCE_SHA256:
        raise RuntimeError("stock source flash differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-native-preflight-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    seeded = bytearray(base)
    free = entries(base)[-1].data - 44
    records: list[tuple[int, bytes]] = []
    for name, text in (("COMBA", "print('IMPORTA')\n"),
                       ("COMBB", "print('IMPORTB')\n")):
        data, header = aligned_record(text, name)
        address = free - len(data)
        record = data + header
        if seeded[16 + address:16 + free + 44] != b"\xff" * len(record):
            raise RuntimeError("host-seeded target occupied")
        seeded[16 + address:16 + free + 44] = record
        records.append((address, record))
        free = address - 44
    payload = exact_preflight(output, records)
    if len(payload) != 256 or hashlib.sha256(payload).hexdigest() != EXPECTED_PAYLOAD_SHA256:
        raise RuntimeError("exact preflight payload differs")
    program = output / "JCTRL.py"
    program.write_text(controller_source(payload), encoding="ascii")
    screens = {}
    for label in ("valid", "mutated_first", "mutated_second"):
        fixture = bytearray(seeded)
        if label != "valid":
            index = 0 if label == "mutated_first" else 1
            address, record = records[index]
            needle = b"IMPORTA" if index == 0 else b"IMPORTB"
            at = record.find(needle)
            if at < 0:
                raise RuntimeError("module source differs")
            fixture[16 + address + at:16 + address + at + len(needle)] = b"ALTERED"
        flash = output / f"{label}.flash"
        flash.write_bytes(fixture)
        state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "JCTRL", str(state))
        if flash.read_bytes()[PERSISTENT] != fixture[PERSISTENT]:
            raise RuntimeError(f"{label}: transfer changed persistent flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "900000000",
                     "--screenshot", str(screen))
        actual = flash.read_bytes()
        if ("resets: 0 " not in report or actual[PERSISTENT] != fixture[PERSISTENT] or
                actual[SIGNED] != base[SIGNED]):
            raise RuntimeError(f"{label}: preflight reset or changed flash")
        screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
        if screen_sha != EXPECTED_SCREENS[label]:
            raise RuntimeError(f"{label}: preflight screen differs")
        screens[label] = screen_sha
    result = {"scope": "exact archived module preflight; emulator only",
              "output": str(output), "guest_resets": 0,
              "persistent_unchanged": True, "payload_bytes": len(payload),
              "program_bytes": program.stat().st_size, "screens": screens}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
