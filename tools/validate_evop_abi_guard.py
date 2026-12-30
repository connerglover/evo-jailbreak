"""Check v1 optional-service bounds on a source-built disposable EVOP runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_evo_program import build as build_program
from probe_evop_runner import boot, launch
from probe_gc_boot_app import fixture
from validate_archive_wrap import HOME_SHA256, run


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-abi-guard-", dir=ROOT / ".build"))
    runner, _ = compile_payload(ROOT / "payload/evo_program_runner.c", output / "runner")
    if (len(runner) != 736 or digest(runner) !=
            "d85c0aa263ac51e35ffa1ddd29db67601c21fd77e661886decbf9cdac38369c7"):
        raise RuntimeError("default runner changed bytes")
    fixture_dir = output / "fixture"
    fixture_dir.mkdir()
    flash, _ = fixture(fixture_dir, runner=True)
    before = flash.read_bytes()
    source = ROOT / "sdk/examples/abi_guard.c"
    carrier = output / "ABIGRD.py"
    built = build_program(source, output / "ABIGRD.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "ABIGRD", str(output / "sent.state"), "--archive")
    after = flash.read_bytes()
    signed = slice(16 + 0x380000, 16 + 0x680000)
    if after[signed] != before[signed]:
        raise RuntimeError("carrier transfer changed signed images")
    home = boot(output, "home", cli, bundle, flash)
    screen = launch(output, "open", cli, bundle, flash, home,
                    "down down down down enter wait=300")
    if screen.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError("v1 optional-service bounds or null check failed")
    launch(output, "exit", cli, bundle, flash, output / "open.state",
           "yequ wait=300")
    if digest((output / "exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("ABI probe did not return Home")
    legacy = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "COLTOG.evop", legacy)
    run(output / "send-legacy.txt", str(sender), str(bundle), str(flash),
        str(legacy), "COLTOG", str(output / "legacy-sent.state"), "--archive")
    legacy_home = boot(output, "legacy-home", cli, bundle, flash)
    legacy_screen = launch(output, "legacy-open", cli, bundle, flash,
                           legacy_home, "down down down down enter wait=300")
    if (legacy_screen.getpixel((10, 10)) != (0, 0, 165) or
            legacy_screen.getpixel((150, 80)) != (0, 255, 255)):
        raise RuntimeError("existing EVOP program no longer opens")
    launch(output, "legacy-exit", cli, bundle, flash,
           output / "legacy-open.state", "yequ wait=300")
    if digest((output / "legacy-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("existing EVOP program no longer exits")
    result = {
        "runner_bytes": len(runner),
        "runner_sha256": digest(runner),
        "carrier_sha256": digest(carrier.read_bytes()),
        "synthetic_bad_magic_short_read_short_write_refused": True,
        "current_runner_null_services_refused": True,
        "home_exit": True,
        "existing_color_toggle_opens_and_exits": True,
        "signed_images_unchanged": True,
        "scope": "disposable emulator, current null-service runner; no hardware",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
