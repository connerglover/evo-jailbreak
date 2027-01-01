"""GC relocation control for a saved host-seeded structural first-Home flash."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from probe_terminal_distinct_fallback import cold
from validate_evop_home18_persistent_guest import guest_run
from validate_resident_stage_gc import active_hashes
from validate_terminal_fallback_guest_install import GC_KEYS, sha


SIGNED = slice(16 + 0x380000, 16 + 0x680000)
MARKER = 0x2014065c


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path,
                        help="host-seeded-preterminal.flash from the first-Home probe")
    args = parser.parse_args()
    source = args.fixture.read_bytes()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="terminal-structural-gc-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    working = output / "working.flash"
    shutil.copyfile(args.fixture, working)
    before_active = active_hashes(source)
    home, _ = guest_run(output, "gc-cold", cli, bundle, working)
    menu, menu_screen = guest_run(output, "gc-menu", cli, bundle, working,
                                   home, keys=GC_KEYS, cycles=2400000000)
    _, done_screen = guest_run(output, "gc-done", cli, bundle, working,
                               menu, keys="down enter wait=1000",
                               cycles=1000000000)
    compacted = working.read_bytes()
    if active_hashes(compacted) != before_active or compacted[SIGNED] != source[SIGNED]:
        raise RuntimeError("GC changed an active Archive record or signed image")
    result = cold(output, "post-gc", compacted, cli, bundle)
    ram = read_ram(cli, bundle, output / "post-gc.flash",
                   output / "post-gc.state", {"marker": (MARKER, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    if result["guest_resets"] != 0 or marker == 0xee:
        raise RuntimeError("GC did not cause clean structural refusal")
    report = {"scope": "host-seeded terminal intent followed by guest OS GC; no writer",
              "output": str(output), "fixture_sha256": sha(source),
              "gc_menu_screen_sha256": sha(menu_screen.read_bytes()),
              "gc_done_screen_sha256": sha(done_screen.read_bytes()),
              "active_archive_payloads_unchanged": True,
              "signed_image_unchanged": True,
              "post_gc": result, "post_gc_marker": marker}
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    main()
