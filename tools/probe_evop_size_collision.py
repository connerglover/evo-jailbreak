"""Compare Y= exit for two EVOP load sizes on disposable resident flash."""

from __future__ import annotations

import json
import argparse
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=SOURCE)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-size-collision-", dir=ROOT / ".build"))
    results = {}
    for label, size in (("below", 3000), ("above", 4600)):
        trial = output / label
        trial.mkdir()
        flash = trial / "working.flash"
        shutil.copyfile(args.installed_flash, flash)
        source = trial / "program.c"
        source.write_text(
            '#include "evo_program.h"\n'
            f'static volatile unsigned char pad[{size}];\n'
            'int32_t evo_entry(const evo_program_api_v1 *api, '
            'const uint8_t *event, void *out) {\n'
            ' (void)out; if (!api || !event) return -1;\n'
            f' if (event[0]) {{ pad[{size - 1}] = 1; '
            'evo_fill_rect(api, 0, 0, 320, 240, 0x001f); return 0; }\n'
            ' return evo_key_token(event) == 0xe0c8u ? 1 : 0;\n}\n',
            encoding="ascii")
        built = build_program(source, trial / "program.evop", trial / "SIZEPROB.py",
                              linked=True)
        run(trial / "send.txt", str(sender), str(bundle), str(flash),
            str(trial / "SIZEPROB.py"), "SIZEPROB", str(trial / "sent.state"),
            "--archive")
        home = boot(trial, "home", cli, bundle, flash)
        launch(trial, "open", cli, bundle, flash, home,
               "down down down down enter wait=300")
        try:
            launch(trial, "exit", cli, bundle, flash, trial / "open.state",
                   "yequ wait=300")
            exited = True
        except RuntimeError as exc:
            if str(exc) != "exit: guest reset":
                raise
            exited = False
        results[label] = {"image_bytes": built["code_bytes"],
                          "exit_without_reset": exited,
                          "report": (trial / "exit.txt").read_text().strip()}
    summary = {"trials": results, "evidence_dir": str(output),
               "scope": "disposable emulator; no Archive writes by program"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
