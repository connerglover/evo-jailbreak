"""Exercise the transferable prompt hook on pinned, disposable E/C guest flash.

Emulator only. This installs guarded Archive stages through the guest Python
transfer path, then asks the resident one-use reset program to clear RAM.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_resident_reset_once import build as build_reset
from build_v7_prompt_queue_hook_guest import SOURCE, SOURCE_SHA256, build as build_hook
from validate_archive_wrap import HOME_SHA256, run
from validate_gd11_recovery_writer import native_result
from validate_v7_physical_e_reset_handoff import PROTECTED, digest, run_python


def users(image: bytes) -> Counter[str]:
    excluded = {"GCFIXB", "GCFIXC", "GCFIXD", "GCFIXE", "EVSA", "EVSB",
                "EVSC", "EVSD", "EVCKPA", "EVRST"}
    return Counter(digest(image[16 + item.data:16 + item.header + 44])
                   for item in entries(image)
                   if item.status == 255 and item.name not in excluded)


def main() -> dict:
    original = SOURCE.read_bytes()
    if digest(original) != SOURCE_SHA256 or sum(users(original).values()) != 13:
        raise RuntimeError("pinned source or 13 user records changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-prompt-hook-install-", dir=ROOT / ".build"))
    package = output / "package"
    manifest = build_hook(package)
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    signed = slice(16 + 0x380000, 16 + 0x680000)
    signed_bytes = original[signed]
    stage_results = []
    for item in manifest["stages"]:
        index = item["index"]
        program = ROOT / item["program"]
        if digest(program.read_bytes()) != item["program_sha256"]:
            raise RuntimeError(f"stage {index} program changed")
        report, _ = run_python(output, f"stage-{index:02}", flash, program,
                               sender, cli, bundle)
        code = native_result(output / f"stage-{index:02}-run.png")
        if "resets: 0 " not in report or code != 42:
            raise RuntimeError(f"stage {index}: reset/result={report[-300:]}/{code}")
        if flash.read_bytes()[signed] != signed_bytes or users(flash.read_bytes()) != users(original):
            raise RuntimeError(f"stage {index} changed signed or user Archive")
        stage_results.append({"index": index, "native": code})
        print(f"stage {index}: NATIVE {code}", flush=True)
    installed = flash.read_bytes()
    active = [item for item in entries(installed)
              if item.name == "GCFIXC" and item.status == 255]
    if (len(active) != 1 or active[0].length != 6400 or
            digest(installed[16 + active[0].data:16 + active[0].header]) !=
            manifest["new_data_sha256"]):
        raise RuntimeError("new guarded GCFIXC record is not uniquely active")
    reset = output / "RSTONCE.py"
    built = build_reset(reset, flash, package)
    report, state = run_python(output, "reset", flash, reset, sender, cli, bundle)
    if "resets: 1 " not in report:
        raise RuntimeError("resident request failed to clear RAM once")
    # No external keys after the native request. The resident hook must queue
    # the acknowledgement from its guarded SysTick chain.
    home = output / "home.png"
    idle = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(state),
               "--keys", "wait=3000", "--max-cycles", "800000000",
               "--screenshot", str(home), "--save-state", str(output / "home.state"))
    if digest(home.read_bytes()) != HOME_SHA256:
        raise RuntimeError("resident helper did not reach Home without external keys")
    if ("resets: 1 " not in idle or flash.read_bytes()[signed] != signed_bytes or
            users(flash.read_bytes()) != users(original)):
        raise RuntimeError("reset count, marker transition, or protected users differ")
    replay_flash = output / "replay.flash"
    shutil.copyfile(flash, replay_flash)
    replay_before = replay_flash.read_bytes()
    replay, _ = run_python(output, "replay", replay_flash, reset, sender, cli, bundle)
    if ("resets: 0 " not in replay or
            native_result(output / "replay-run.png") != 49 or
            replay_flash.read_bytes()[PROTECTED] != replay_before[PROTECTED]):
        raise RuntimeError("consumed one-use marker allowed replay")
    cold_flash = output / "cold.flash"
    shutil.copyfile(flash, cold_flash)
    cold_screen = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--keys", "wait=300",
               "--max-cycles", "700000000", "--screenshot", str(cold_screen))
    if ("resets: 0 " not in cold or
            digest(cold_screen.read_bytes()) != HOME_SHA256 or
            cold_flash.read_bytes()[PROTECTED] != flash.read_bytes()[PROTECTED]):
        raise RuntimeError("ordinary cold boot received a false prompt event")
    result = {"scope": "emulator guest only; no hardware/COM port", "output": str(output),
              "source_sha256": SOURCE_SHA256, "installed_sha256": digest(installed),
              "stages": stage_results, "home_sha256": digest(home.read_bytes()),
              "reset_count": 1, "replay_native": 49,
              "cold_home_sha256": digest(cold_screen.read_bytes()),
              "reset_build": built}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
