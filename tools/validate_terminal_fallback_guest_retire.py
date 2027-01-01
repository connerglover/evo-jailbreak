"""Guest-retire old GCFIXC only after a separately guest-installed GCFIXE.

Disposable OS 7.1 emulator control. This does not rebuild or activate the new
combined hook, authenticate EVJRNL2 intent, or access calculator hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a
from probe_terminal_distinct_fallback import cold, reset_ram
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_evop_home18_persistent_guest import guest_run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes


INPUT = ROOT / ".build/terminal-fallback-guest-install-h57w_9h0/working.flash"
INPUT_SHA256 = "10c3b91871a05ff8259d35500eceb73d624d9e3363ab4d51fe9f3fafef17e1a2"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
GC_KEYS = "2nd 0 " + "down " * 94 + "enter enter wait=300"
TITLE_SHA256 = "84f137678f0df1e8a612244e8148645d433b2c2ddc334442567191e66f2d0505"
RETIRE_SCREEN_SHA256 = "99795404e6c43a2915178545adb8b6f45ca8de9a5c98ae89f70ea5ab03c38f42"
RETIRE_PROGRAM_SHA256 = "f323c6892f86951b97d629d3b27ee4f7e02e369af39f5afe9f175ec5bff20d94"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build_retire(output: Path, source: bytes, old, new) -> Path:
    old_record = source[16 + old.data:16 + old.header + 44]
    new_data = source[16 + new.data:16 + new.header]
    new_header = source[16 + new.header:16 + new.header + 44]
    required_headers = tuple((item.header,
                              fnv1a(source[16 + item.header:16 + item.header + 44]))
                             for item in entries(source))
    protected_start = new.header + 44
    layout = Layout(free_header=new.header, old_header=old.header,
                    old_record_fnv=fnv1a(old_record),
                    required_headers=required_headers,
                    old_name="GCFIXC", new_name="GCFIXE")
    assembly = retire_source(
        new.data, fnv1a(new_data), layout,
        new_data_size=len(new_data), old_data_size=old.length,
        staged_header_fingerprint=fnv1a(new_header),
        extra_required_spans=((protected_start,
                               0x1000000 - protected_start,
                               fnv1a(source[16 + protected_start:16 + 0x1000000])),))
    source_path = output / "retire-C-after-E.S"
    script = output / "retire-C-after-E.py"
    source_path.write_text(assembly, encoding="utf-8")
    run(output / "retire-build.txt", "python", str(ROOT / "tools/build.py"),
        str(source_path), "--output", str(script))
    return script


def main(resume: Path | None = None) -> dict:
    original = INPUT.read_bytes()
    if sha(original) != INPUT_SHA256:
        raise RuntimeError("pinned guest-installed E flash differs")
    old = [r for r in entries(original) if r.name == "GCFIXC" and r.status == 255]
    new = [r for r in entries(original) if r.name == "GCFIXE" and r.status == 255]
    if len(old) != 1 or len(new) != 1 or old[0].length != 6144 or new[0].length != 12288:
        raise RuntimeError("guest-installed C/E record identities differ")
    old, new = old[0], new[0]
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    if not cli.is_file() or not sender.is_file():
        raise RuntimeError("OS 7.1 emulator binaries unavailable")
    output = (resume.resolve() if resume is not None else
              Path(tempfile.mkdtemp(prefix="terminal-fallback-guest-retire-",
                                         dir=ROOT / ".build")))
    print("OUTPUT", output, flush=True)
    script = output / "retire-C-after-E.py"
    flash = output / "retired.flash"
    if resume is None:
        build_retire(output, original, old, new)
        shutil.copyfile(INPUT, flash)
        sent = output / "retire-sent.state"
        run(output / "retire-send.txt", str(sender), str(bundle), str(flash),
            str(script), "RETIRE", str(sent))
        before = flash.read_bytes()
        if before[PERSISTENT] != original[PERSISTENT]:
            raise RuntimeError("retirement transfer changed Archive")
        screen = output / "retire.png"
        run(output / "retire-run.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(sent),
            "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
            "--screenshot", str(screen))
    elif not all((script.is_file(), flash.is_file(),
                  (output / "retire.png").is_file(),
                  (output / "retire-run.txt").is_file())):
        raise RuntimeError("saved guest retirement files are incomplete")
    if sha(script.read_bytes()) != RETIRE_PROGRAM_SHA256:
        raise RuntimeError("saved guest retirement program differs")
    screen = output / "retire.png"
    report = (output / "retire-run.txt").read_text(encoding="utf-8")
    after = flash.read_bytes()
    expected = bytearray(original)
    expected[16 + old.header + 4] = 0
    if ("resets: 0 " not in report or
            sha(screen.read_bytes()) != RETIRE_SCREEN_SHA256 or
            after[PERSISTENT] != expected[PERSISTENT] or
            after[SIGNED] != original[SIGNED] or
            len([r for r in entries(after) if r.name == "GCFIXC" and r.status == 255]) != 0 or
            len([r for r in entries(after) if r.name == "GCFIXE" and r.status == 255]) != 1):
        raise RuntimeError("guest retirement did not clear only old C status")
    # Cold boot and Reset RAM now start from the guest-produced no-C gap.
    gap = cold(output, "guest-gap", after, cli, bundle)
    gap["reset_ram"] = reset_ram(output, "guest-gap", after, cli, bundle)
    if (gap["selected_screen_sha256"] != TITLE_SHA256 or
            gap["reset_ram"]["selected_screen_sha256"] != TITLE_SHA256):
        raise RuntimeError("fallback did not provide Home after guest C retirement")
    # GarbageCollect can now remove the retired C, so compare active payloads.
    gc_flash = output / "gc.flash"
    gc_flash.write_bytes(after)
    baseline = active_hashes(after)
    home, _ = guest_run(output, "gc-cold", cli, bundle, gc_flash)
    menu, menu_screen = guest_run(output, "gc-menu", cli, bundle, gc_flash,
                                   home, keys=GC_KEYS, cycles=2400000000)
    if sha(menu_screen.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("GC confirmation screen differs")
    _, done_screen = guest_run(output, "gc-done", cli, bundle, gc_flash,
                               menu, keys="down enter wait=1000",
                               cycles=1000000000)
    compacted = gc_flash.read_bytes()
    if (sha(done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != baseline or
            compacted[SIGNED] != original[SIGNED]):
        raise RuntimeError("post-retirement GC changed active payloads or signed images")
    post_gc = cold(output, "post-gc", compacted, cli, bundle)
    post_gc["reset_ram"] = reset_ram(output, "post-gc", compacted, cli, bundle)
    if (post_gc["selected_screen_sha256"] != TITLE_SHA256 or
            post_gc["reset_ram"]["selected_screen_sha256"] != TITLE_SHA256):
        raise RuntimeError("fallback title failed after post-retirement GC")
    result = {"scope": "guarded guest old-C retirement after guest-installed E; emulator only",
              "source_sha256": INPUT_SHA256,
              "retire_program_sha256": sha(script.read_bytes()),
              "old_c_header": old.header, "new_e_header": new.header,
              "single_guest_status_byte_change": True,
              "guest_gap_cold_and_reset": gap,
              "post_retirement_gc_active_payloads_preserved": True,
              "post_gc_cold_and_reset": post_gc,
              "signed_unchanged": True, "output": str(output),
              "limit": "no new C data/header installed or autonomous EVJRNL2 recovery"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", type=Path,
                        help="continue read-only checks from a saved guest retirement")
    main(parser.parse_args().resume)
