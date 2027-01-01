"""Check the guest stage-41 terminal gap on a separate emulator copy.

The input is the saved slot-41 guest flash, before terminal token or new C
magic. This check does not resume the installer or write its input image.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import action
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_terminal_distinct_fallback import cold, reset_ram
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_two_stage_resume_guest import inner, model_header


PLAN = ROOT / ".build/fallback-combined-v2-plan-2idhyswl"
FALLBACK_SELECTED_SHA = "84f137678f0df1e8a612244e8148645d433b2c2ddc334442567191e66f2d0505"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def main(installed: Path, *, plan_dir: Path = PLAN) -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source differs")
    image = (installed / "slot-41.flash").read_bytes()
    manifest = json.loads((plan_dir / "stages/manifest.json").read_text("utf-8"))
    plan = json.loads((plan_dir / "summary.json").read_text("utf-8"))
    hook_dir = plan_dir if (plan_dir / "GCFIXC.data.bin").is_file() else HOOK
    hook_data = (hook_dir / "GCFIXC.data.bin").read_bytes()
    hook_header = (hook_dir / "GCFIXC.header.bin").read_bytes()
    journal, = (item for item in entries(image)
                if item.name == "EVJOUR" and item.status == 255)
    old_c = [item for item in entries(image)
             if item.name == "GCFIXC"]
    live_e = [item for item in entries(image)
              if item.name == "GCFIXE" and item.status == 255]
    head = plan["replacement_c"]["header"]
    if (len(old_c) != 1 or old_c[0].status != 0 or len(live_e) != 1 or
            image[16 + head:16 + head + 4] != b"\xff" * 4 or
            image[SIGNED] != source[SIGNED]):
        raise RuntimeError("stage-41 gap record status or magic differs")
    journal_head = image[16 + journal.header:16 + journal.header + 44]
    progress, state = action(inner(image, journal.data), model_header(journal_head),
                             manifest, hook_data, hook_header, image)
    if (progress.completed, progress.pending, state) != (42, "terminal-erased", "erased"):
        raise RuntimeError("stage-41 journal or terminal target differs")
    output = Path(tempfile.mkdtemp(prefix="fallback-combined-v2-handoff-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    boot = cold(output, "stage41-gap", image, cli, bundle)
    reset = reset_ram(output, "stage41-gap", image, cli, bundle)
    if (boot["guest_resets"] != 0 or boot["home_source"] != "1100" or
            boot["home_grid"] != "1100" or
            boot["selected_screen_sha256"] != FALLBACK_SELECTED_SHA or
            reset["selected_screen_sha256"] != FALLBACK_SELECTED_SHA or
            (output / "stage41-gap.flash").read_bytes()[PERSISTENT] != image[PERSISTENT]):
        raise RuntimeError("fallback E did not take over Home at terminal gap")
    result = {"scope": "guest stage41 terminal gap fallback handoff; emulator only",
              "source_slot41": str(installed / "slot-41.flash"),
              "host_plan": str(plan_dir),
              "old_c_retired": True, "new_c_magic_erased": True,
              "fallback_e_active": True, "journal_terminal_erased": True,
              "fallback_cold": boot, "fallback_reset_ram": reset,
              "persistent_unchanged": True, "signed_unchanged": True,
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed", type=Path)
    parser.add_argument("--plan", type=Path, default=PLAN)
    args = parser.parse_args()
    main(args.installed, plan_dir=args.plan)
