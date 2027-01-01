"""Host-seeded emulator control for an independent resident at the terminal gap.

This is a selection experiment, not a guest installer. It copies a retired
GCFIXE record into erased Archive space in a disposable EVJRNL2 fixture, then
tests cold boot with the old GCFIXC active and retired. The appended record
occupies the later combined-hook target, so it cannot be used for recovery.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_launcher_capacity import read_ram
from validate_archive_wrap import run


SOURCE = ROOT / ".build/journal-terminal-6_a27zwm/journal-setup.flash"
SOURCE_SHA256 = "9311462e28c3c1e2aa9cb61ddbc18919301c8ba7e731b2999b548bcee8ec8f45"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def append_fallback(source: bytes, stub: bytes, *, retire_c: bool) -> tuple[bytes, dict]:
    records = entries(source)
    old_e = [r for r in records if r.name == "GCFIXE" and r.status == 0]
    old_c = [r for r in records if r.name == "GCFIXC" and r.status == 255]
    if len(old_e) != 1 or len(old_c) != 1 or old_e[0].length != 12288:
        raise RuntimeError("source lacks expected retired E and active C")
    old_e, old_c = old_e[0], old_c[0]
    free = records[-1].data - 44
    new_data = free - old_e.length
    if (new_data % 4 or source[16 + new_data:16 + free + 44] !=
            b"\xff" * (old_e.length + 44)):
        raise RuntimeError("fallback target is not fully erased")
    image = bytearray(source)
    image[16 + new_data:16 + free] = source[16 + old_e.data:16 + old_e.header]
    image[16 + new_data + 20:16 + new_data + 28] = b"GCFIXE\0\0"
    image[16 + new_data + 32:16 + new_data + 104] = stub.ljust(72, b"\xff")
    # Distinguish the new resident's visible Home tile from older GCFIXD.
    if image[16 + new_data + 6900:16 + new_data + 6909] != b"EvoColor\0":
        raise RuntimeError("source E Home title offset differs")
    image[16 + new_data + 6900:16 + new_data + 6909] = b"EvoProbe\0"
    header = bytearray(source[16 + old_e.header:16 + old_e.header + 44])
    header[4] = 255
    image[16 + free:16 + free + 44] = header
    if retire_c:
        image[16 + old_c.header + 4] = 0
    after = entries(image)
    if (len([r for r in after if r.name == "GCFIXE" and r.status == 255]) != 1 or
            len([r for r in after if r.name == "GCFIXC" and r.status == 255]) !=
            (0 if retire_c else 1) or image[SIGNED] != source[SIGNED]):
        raise RuntimeError("fallback fixture malformed or signed image changed")
    return bytes(image), {"old_c_header": old_c.header, "new_e_data": new_data,
                          "new_e_header": free}


def cold(output: Path, label: str, image: bytes, cli: Path, bundle: Path) -> dict:
    flash = output / f"{label}.flash"
    state = output / f"{label}.state"
    screen = output / f"{label}.png"
    flash.write_bytes(image)
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    match = re.search(r"resets: (\d+) ", report)
    if not match or flash.read_bytes()[PERSISTENT] != image[PERSISTENT]:
        raise RuntimeError(f"{label}: reset count absent or Archive changed")
    ram = read_ram(cli, bundle, flash, state,
                   {"source": (0x200A74F0, 2), "grid": (0x200E6508, 2)})
    selected = output / f"{label}-selected.png"
    run(output / f"{label}-selected.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--keys", "down down down down wait=300",
        "--max-cycles", "300000000", "--screenshot", str(selected))
    if flash.read_bytes()[PERSISTENT] != image[PERSISTENT]:
        raise RuntimeError(f"{label}: Home navigation changed Archive")
    return {"guest_resets": int(match.group(1)),
            "screen_sha256": sha(screen.read_bytes()),
            "selected_screen_sha256": sha(selected.read_bytes()),
            "home_source": ram["source"].hex(), "home_grid": ram["grid"].hex(),
            "flash": str(flash)}


def reset_ram(output: Path, label: str, image: bytes, cli: Path,
              bundle: Path) -> dict:
    flash = output / f"{label}.flash"
    prior = output / f"{label}.state"
    steps = (("memory", "wait=2500 2nd toggle wait=500", 850000000, 0),
             ("reset-menu", "7 wait=500", 300000000, 0),
             ("confirm", "1 wait=500", 300000000, 0),
             ("cleared", "2 wait=1000", 600000000, 1),
             ("home", "enter wait=300", 300000000, 1))
    for step, keys, cycles, expected_resets in steps:
        state = output / f"{label}-{step}.state"
        screen = output / f"{label}-{step}.png"
        report = run(output / f"{label}-{step}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(prior),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(state), "--screenshot", str(screen))
        if (f"resets: {expected_resets} " not in report or
                flash.read_bytes()[PERSISTENT] != image[PERSISTENT]):
            raise RuntimeError(f"{label}/{step}: reset count or Archive changed")
        prior = state
    ram = read_ram(cli, bundle, flash, prior,
                   {"source": (0x200A74F0, 2), "grid": (0x200E6508, 2)})
    selected = output / f"{label}-reset-selected.png"
    run(output / f"{label}-reset-selected.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(prior),
        "--keys", "down down down down wait=300",
        "--max-cycles", "300000000", "--screenshot", str(selected))
    if flash.read_bytes()[PERSISTENT] != image[PERSISTENT]:
        raise RuntimeError(f"{label}: post-reset navigation changed Archive")
    return {"home_screen_sha256": sha(screen.read_bytes()),
            "home_source": ram["source"].hex(), "home_grid": ram["grid"].hex(),
            "selected_screen_sha256": sha(selected.read_bytes()),
            "one_guest_reset": True, "persistent_flash_unchanged": True}


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned EVJRNL2 source differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if not cli.is_file():
        raise RuntimeError("OS 7.1 emulator CLI unavailable")
    output = Path(tempfile.mkdtemp(prefix="terminal-distinct-fallback-", dir=ROOT / ".build"))
    cases = {}
    geometry = None
    stub, _ = compile_payload(ROOT / "payload/archive_gc_stack_relocator.S",
                              output / "strict-e-stub", ("EVO_GC_STUB_GCFIXE=1",))
    if len(stub) > 72:
        raise RuntimeError("strict E stub exceeds 72-byte slot")
    baseline = bytearray(source)
    old_c = next(r for r in entries(source) if r.name == "GCFIXC" and r.status == 255)
    baseline[16 + old_c.header + 4] = 0
    cases["c-retired-no-new-e"] = cold(output, "c-retired-no-new-e",
                                        bytes(baseline), cli, bundle)
    for label, retire in (("c-and-e-active", False), ("c-retired-e-active", True)):
        image, geometry = append_fallback(source, stub, retire_c=retire)
        cases[label] = cold(output, label, image, cli, bundle)
        cases[label]["reset_ram"] = reset_ram(output, label, image, cli, bundle)
    if (cases["c-retired-no-new-e"]["home_source"] != "1100" or
            cases["c-retired-no-new-e"]["home_grid"] != "1100" or
            cases["c-retired-no-new-e"]["selected_screen_sha256"] ==
            cases["c-retired-e-active"]["selected_screen_sha256"] or
            cases["c-and-e-active"]["selected_screen_sha256"] !=
            cases["c-retired-e-active"]["selected_screen_sha256"] or
            any(cases[key]["home_source"] != "1100" or
                cases[key]["home_grid"] != "1100" or
                cases[key]["guest_resets"] != 0 for key in
                ("c-and-e-active", "c-retired-e-active")) or
            any(cases[key]["reset_ram"]["home_source"] != "1100" or
                cases[key]["reset_ram"]["home_grid"] != "1100" or
                cases[key]["reset_ram"]["selected_screen_sha256"] !=
                cases[key]["selected_screen_sha256"] for key in
                ("c-and-e-active", "c-retired-e-active"))):
        raise RuntimeError("independent resident Home selection differs")
    result = {"scope": "host-seeded disposable selector control; no guest install",
              "source_sha256": SOURCE_SHA256, "geometry": geometry,
              "cases": cases, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
