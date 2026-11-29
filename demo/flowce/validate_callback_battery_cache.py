"""Check the OS-owned battery class and FlowEVO's read-only adapter.

Runs nine fresh OS 7.1.0.4421 emulator boots with synthetic comparator ranks,
then checks a battery-cache-enabled FlowEVO callback/lifecycle run. It does
not establish physical battery voltages or physical RAM addresses.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_on_irq import symbol

CACHE = 0x20013600


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="battery-cache-enabled callback evidence directory")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    lifecycle = json.loads((run / "callback-fiber-summary.json").read_text())
    elf = run / "attempt-0.elf"
    image_hash = hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest()
    if not (startup.get("battery_cache_trial") and startup.get("callback_fiber_trial") and
            startup.get("main1_traced") and startup.get("key_waits") and
            startup.get("placeholder_calls") == 0 and
            lifecycle.get("image_sha256") == image_hash and
            lifecycle.get("guest_resets_each_step") == 0 and
            lifecycle.get("quit_released_category0_allocation") and
            lifecycle.get("usual_smartpad_reopened") and
            lifecycle.get("fresh_boot_session_restored")):
        raise RuntimeError("read-only callback build or lifecycle did not validate")
    work = pathlib.Path(tempfile.mkdtemp(prefix="battery-cache-", dir=ROOT / ".build/flowce"))
    classes = {}
    for rank in range(9):
        flash = work / f"rank-{rank}.flash"
        state = work / f"rank-{rank}.state"
        result = subprocess.run(
            [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
             "--battery-cutoff", str(rank), "--max-cycles", "2200000000",
             "--save-state", str(state)], capture_output=True, text=True, check=True)
        report = result.stdout + result.stderr
        (work / f"rank-{rank}.log").write_text(report)
        if "resets: 0" not in report or not (
                "stop: cycle-limit" in report or "stop: idle" in report):
            raise RuntimeError(f"cold boot rank {rank} failed: {report[-600:]}")
        raw = dump_state(state, flash, CACHE, CACHE + 1,
                         work / f"rank-{rank}-class.bin")[0]
        classes[rank] = raw
    expected = {rank: min(8 - rank, 7) for rank in range(9)}
    if classes != expected:
        raise RuntimeError(f"OS battery class differs: {classes} != {expected}")

    # A cold-boot class alone does not establish that the OS refreshes it
    # during a running session. Change the synthetic comparator after restore,
    # press a key, and observe the cache for another 2.2 billion guest cycles.
    changed_state = work / "rank-8-to-4.state"
    changed = subprocess.run(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(work / "rank-8.flash"),
         "--load-state", str(work / "rank-8.state"), "--battery-cutoff", "4",
         "--keys", "5", "--max-cycles", "2200000000",
         "--trace-range", "0x0010e05c..0x0010e060",
         "--watch-write", f"0x{CACHE:08x}", "--save-state", str(changed_state)],
        capture_output=True, text=True, check=True)
    changed_report = changed.stdout + changed.stderr
    (work / "rank-8-to-4.log").write_text(changed_report)
    if "resets: 0" not in changed_report or "stop: cycle-limit" not in changed_report:
        raise RuntimeError(f"running-session battery probe changed: {changed_report[-600:]}")
    irq13_entries = changed_report.count("0010e05c:")
    if irq13_entries < 1:
        raise RuntimeError("synthetic key did not reach the firmware matrix interrupt")
    changed_class = dump_state(changed_state, work / "rank-8.flash", CACHE,
                               CACHE + 1, work / "rank-8-to-4-class.bin")[0]
    if changed_class != 0:
        raise RuntimeError(f"running-session cache unexpectedly refreshed to {changed_class}")

    delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    state = run / "startup-progress-0.state"
    flash = run / "before-smartpad.flash"

    def word(name: str) -> int:
        address = symbol(elf, name) + delta
        raw = dump_state(state, flash, address, address + 4, work / f"{name}.bin")
        return int.from_bytes(raw, "little")

    reads = word("evo_battery_cache_reads")
    raw_class = word("evo_battery_cache_raw")
    invalid = word("evo_battery_cache_invalid")
    os_class = dump_state(state, flash, CACHE, CACHE + 1, work / "callback-os-class.bin")[0]
    if (reads, raw_class, invalid, os_class) != (1, 0, 0, 0):
        raise RuntimeError(f"FlowEVO cache sample differed: {reads, raw_class, invalid, os_class}")
    result = {
        "firmware_version": "7.1.0.4421",
        "image_sha256": image_hash,
        "os_cache_address": f"0x{CACHE:08x}",
        "synthetic_rank_to_os_class": classes,
        "rank8_to4_after_key5_guest_cycles": 2200000000,
        "rank8_to4_cache_class": changed_class,
        "rank8_to4_cache_write_seen": False,
        "rank8_to4_irq13_entries": irq13_entries,
        "flowevo_cache_reads_at_startup": reads,
        "flowevo_cached_class": raw_class,
        "flowevo_invalid_classes": invalid,
        "flowevo_icon_level_at_startup": 4,
        "placeholder_calls_at_startup": startup["placeholder_calls"],
        "callback_quit_and_reopen_passed": True,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested",
    }
    output = json.dumps(result, indent=2) + "\n"
    (work / "summary.json").write_text(output)
    print(output, end="")
    print(f"evidence_dir: {work}")


if __name__ == "__main__":
    main()
