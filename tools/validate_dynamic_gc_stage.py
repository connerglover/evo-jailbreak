"""Import one layout-relative GCFIXC stage from Archive in the emulator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_dynamic_gc_stage import build as build_stage
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


SUCCESS_SCREEN_SHA256 = "96115b9cc329b3a94664ba4086176d0990f6e10b0d95825cab889af5e1b3de5d"
REFUSAL_SCREEN_SHA256 = "8979a196528ed44415b4a3ad8b94026e8a3fe7809744f64fffde74b5fc65eb01"


def invoke(output: Path, label: str, flash: Path, launcher: Path) -> tuple[bytes, bytes, str]:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    sent = output / f"{label}-sent.state"
    before = flash.read_bytes()
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(launcher), "DYRUN", str(sent))
    sent_flash = flash.read_bytes()
    if sent_flash[16 + 0x680000:16 + 0x1000000] != \
            before[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError(f"{label}: RAM launcher transfer changed Archive")
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "700000000",
                 "--screenshot", str(screen))
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label}: guest reset")
    return sent_flash, flash.read_bytes(), hashlib.sha256(screen.read_bytes()).hexdigest()


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-stage-", dir=ROOT / ".build"))
    source = ROOT / ".build/checkpoint-gcfixb-cbohux91/working.flash"
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    stage = output / "DYSTG0.py"
    package = build_stage(stage, module_only=True)
    run(output / "stage-send.txt", str(sender), str(bundle), str(flash),
        str(stage), "DYSTG0", str(output / "stage-sent.state"), "--archive")
    archived = flash.read_bytes()
    chain = host_chain(archived)
    if chain[0] != 18 or chain[1] != 16:
        raise RuntimeError(f"archived stage did not extend the chain: {chain}")
    target = chain[2] - 6144
    if archived[16 + target:16 + chain[2] + 44] != \
            b"\xff" * (6144 + 44):
        raise RuntimeError("layout-relative target is occupied before stage")
    launcher = output / "DYRUN.py"
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    launcher.write_text(
        "# Emulator-only archived payload runner.\n" +
        loader.replace("    spacer = bytearray(0)",
                       "    import DYSTG0\n    spacer = bytearray(0)")
              .replace("__PAYLOAD_BYTES__", "DYSTG0.PAYLOAD"),
        encoding="ascii")
    before, after, screen_hash = invoke(output, "first", flash, launcher)
    # The builder's digest is the authoritative first-block target, while
    # unchanged bytes outside the target are checked independently below.
    changed = [at for at in range(0x680000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    if (screen_hash != SUCCESS_SCREEN_SHA256 or
            not changed or any(not target <= at < target + 256 for at in changed) or
            hashlib.sha256(after[16 + target:16 + target + 256]).hexdigest() !=
            package["data_sha256"] or
            before[16 + 0x380000:16 + 0x680000] !=
            after[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("dynamic stage wrote outside its block or wrong bytes")
    retry_before, retry_after, retry_hash = invoke(output, "retry", flash, launcher)
    if (retry_before[16 + 0x380000:16 + 0x1000000] !=
            retry_after[16 + 0x380000:16 + 0x1000000] or
            retry_hash != screen_hash):
        raise RuntimeError("dynamic stage retry was not idempotent")

    cases = {}
    for label, address in (("occupied_target", target + 512),
                           ("changed_old_hook", 16513212 - 4096 + 3000)):
        variant = bytearray(archived)
        variant[16 + address] = 0
        candidate = output / f"{label}.flash"
        candidate.write_bytes(variant)
        untouched, result, negative_hash = invoke(output, label, candidate, launcher)
        if (negative_hash != REFUSAL_SCREEN_SHA256 or
                untouched[16 + 0x380000:16 + 0x1000000] != \
                result[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: refused stage changed flash")
        cases[label] = {"guest_resets": 0, "archive_unchanged": True,
                        "screen_sha256": negative_hash}
    summary = {"archive_stage_import_wrote_dynamic_first_block": True,
               "stage_script_bytes": package["program_bytes"],
               "layout_free_header": chain[2],
               "first_block_target": target,
               "retry_unchanged": True,
               "negative_controls": cases,
               "scope": "disposable emulator flash only; no hardware stage",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
