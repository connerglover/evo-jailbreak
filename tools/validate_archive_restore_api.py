"""Guest-test the pinned OS Archive-to-RAM move call on disposable flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from probe_launcher_capacity import read_ram
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/archived-import-v6yprh58/working.flash"
POSITIVE_SCREEN_SHA256 = (
    "05dab7ba91866d09db59f800eb66e4aafdf9bc469a0c2e5e62522a877e264a21")


def run_case(output: Path, label: str, source: bytes,
             wrong_os_word: bool) -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    payload, _ = compile_payload(
        ROOT / "payload/archive_restore_api.c", output / f"{label}-native",
        ("EVO_EXPECT_OS_WORD=0u",) if wrong_os_word else ())
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    program = output / "RESTCALL.py"
    program.write_text("# Emulator-only restore route probe.\n" +
                       loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                       encoding="ascii")
    flash = output / f"{label}.flash"
    flash.write_bytes(source)
    sent = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), "RESTCALL", str(sent))
    before = flash.read_bytes()
    if before[16 + 0x380000:16 + 0x1000000] != \
            source[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError(f"{label}: RAM transfer changed signed images or Archive")
    state = output / f"{label}.state"
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    changed = [at for at in range(0x380000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    expected = [] if wrong_os_word else [0x00ffffd8]
    screen_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in report or changed != expected or
            (not wrong_os_word and screen_hash != POSITIVE_SCREEN_SHA256)):
        raise RuntimeError(f"{label}: restore did not match guarded result")
    base, count = 0x20100000, 0x800
    chunks = read_ram(cli, bundle, flash, state,
                      {str(at): (base + at * 0x100, 0x100)
                       for at in range(count)})
    ram = b"".join(chunks[str(at)] for at in range(count))
    hits = [base + at for at in range(len(ram))
            if ram.startswith(b"EVMOD\x00\x0c\x00\x00\x02VALUE = 42\r\n", at)]
    if (not wrong_os_word and len(hits) != 1) or (wrong_os_word and hits):
        raise RuntimeError(f"{label}: unexpected RAM script copies: {hits}")
    return {"screen_sha256": screen_hash,
            "signed_and_archive_changed_addresses":
                [f"0x{at:08x}" for at in changed],
            "ram_script_address": f"0x{hits[0]:08x}" if hits else None,
            "guest_resets": 0}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    source = SOURCE.read_bytes()
    existing = [item for item in entries(source)
                if item.name == "EVMOD" and item.status == 255 and
                item.header == 0x00ffffd4 and item.length == 43]
    if len(existing) != 1:
        raise RuntimeError("source is not the pinned EVMOD Archive fixture")
    output = Path(tempfile.mkdtemp(prefix="archive-restore-api-",
                                   dir=ROOT / ".build"))
    positive = run_case(output, "restore", source, False)
    wrong_os = run_case(output, "wrong-os", source, True)
    summary = {"positive": positive, "wrong_os_control": wrong_os,
               "scope": "disposable emulator only; fixed layout and live OS manager",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
