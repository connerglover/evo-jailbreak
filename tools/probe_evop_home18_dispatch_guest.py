"""Launch two registered EVOP carriers from a RAM-only aliased Home grid."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_evo_program import build as build_program
from build_evop_registry import build as build_registry
from evo_sdk import package_carrier
from probe_evop_home_18_guest import SOURCE, SOURCE_SHA, patch as patch_grid
from probe_evop_home18_latch_guest import inject
from probe_evop_runner import boot, launch
from validate_archive_wrap import run
from validate_resident_stage_gc import active_hashes


def send(output: Path, label: str, sender: Path, bundle: Path,
         flash: Path, file: Path, name: str, mode: str) -> None:
    run(output / f"send-{label}.txt", str(sender), str(bundle), str(flash),
        str(file), name, str(output / f"send-{label}.state"), mode)


def main() -> None:
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA:
        raise RuntimeError("saved final guest fixture changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-home18-dispatch-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    for name, example in (("COLTOG", "color_toggle.c"),
                          ("NEWTEST", "green_panel.c")):
        build_program(ROOT / "sdk/examples" / example,
                      output / f"{name}.evop", output / f"{name}.py")
        send(output, name, sender, bundle, flash, output / f"{name}.py",
             name, "--archive")
    guest_source = output / "program_menu_guest.c"
    guest_source.write_text("#define EVO_HOME18_GUEST 1\n" +
                            (ROOT / "sdk/examples/program_menu.c").read_text())
    build_program(guest_source, output / "EVOMENU.evop",
                  output / "EVOMENU.py", linked=True)
    package_carrier("EVOMENU", output)
    send(output, "EVOMENU", sender, bundle, flash,
         output / "EVOMENU.8py2", "EVOMENU", "--native-file")
    config = {"programs": [
        {"name": "COLTOG", "title": "COLOR TOGGLE", "icon": "CTICON",
         "selected_rgb565": "0x07ff", "idle_rgb565": "0x035a",
         "evop": "COLTOG.evop"},
        {"name": "NEWTEST", "title": "GREEN PANEL", "icon": "GPICON",
         "selected_rgb565": "0x07e0", "idle_rgb565": "0x03e0",
         "evop": "NEWTEST.evop"}]}
    (output / "registry.json").write_text(json.dumps(config) + "\n")
    build_registry(output / "registry.json", output)
    send(output, "EVOREG", sender, bundle, flash,
         output / "EVOREG.8py2", "EVOREG", "--native-file")
    before = flash.read_bytes()
    home = boot(output, "home", cli, bundle, flash)
    grid = output / "grid.state"
    patch_grid(cli, bundle, flash, home, grid)
    code, _ = compile_payload(ROOT / "payload/evop_home18_latch_guest.S",
                              output / "latch-build")
    runner, _ = compile_payload(ROOT / "payload/evo_program_runner.c",
                                output / "runner-build", ("EVO_HOME18_GUEST=1",))
    patched = output / "patched.state"
    inject(cli, bundle, flash, grid, patched, code, runner)
    screenshots = {}
    for label, keys, coordinate, expected in (
            ("first", "down down down down wait=300 enter wait=300", (150, 80), (0, 255, 255)),
            ("second", "down down down down right wait=300 enter wait=300", (10, 10), (0, 255, 0))):
        screen = launch(output, label, cli, bundle, flash, patched, keys)
        if screen.getpixel(coordinate) != expected:
            raise RuntimeError(f"{label}: tile did not dispatch its registered carrier")
        screenshots[label] = hashlib.sha256((output / f"{label}.png").read_bytes()).hexdigest()
    if (screenshots["first"] == screenshots["second"] or
            active_hashes(flash.read_bytes()) != active_hashes(before) or
            flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("dispatch changed Archive/signed content or merged identities")
    summary = {"tile0_program": "COLTOG", "tile1_program": "NEWTEST",
               "latch_bytes": len(code), "guest_runner_bytes": len(runner),
               "screens": screenshots, "active_archive_and_signed_unchanged": True,
               "scope": "RAM-only Home alias and SysTick latch; no GC/Reset persistence",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
