"""Check the opt-in OS battery service in a guest callback run.

The fixed firmware address and observed level are specific to OS 7.1.0.4421
in the emulator. This does not certify the call on physical hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    lifecycle = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("battery_trial") and startup.get("callback_fiber_trial") and
            startup.get("main1_traced") and startup.get("key_waits") and
            startup.get("placeholder_calls") == 0):
        raise RuntimeError("battery-enabled callback main1 did not reach the key wait")
    if not (lifecycle.get("guest_resets_each_step") == 0 and
            lifecycle.get("quit_released_category0_allocation") and
            lifecycle.get("usual_smartpad_reopened") and
            lifecycle.get("fresh_boot_session_restored")):
        raise RuntimeError("callback lifecycle validation is incomplete")

    flash = run / "before-smartpad.flash"
    state = run / "startup-progress-0.state"
    linked_entry = int(startup["linked_address"], 16)
    candidates = [candidate for candidate in run.glob("attempt-*.elf")
                  if symbol(candidate, "evo_entry") == linked_entry]
    if len(candidates) != 1:
        raise RuntimeError("could not identify the linked ELF for this Archive image")
    elf = candidates[0]
    binary = elf.with_suffix(".bin")
    image_hash = hashlib.sha256(binary.read_bytes()).hexdigest()
    if lifecycle.get("image_sha256") != image_hash:
        raise RuntimeError("lifecycle result belongs to a different native image")
    image = flash.read_bytes()
    # EVOFLASH header is 16 bytes. Pin the executable entry and the two stock
    # calls against the provisioned flash, never the ZIP bundle's raw offsets.
    firmware = {0x001051d0: "70b50820", 0x00104da2: "00f015fa",
                0x00104e58: "00f0baf9"}
    for address, expected in firmware.items():
        if image[16 + address:20 + address].hex() != expected:
            raise RuntimeError(f"firmware byte mismatch at {address:#x}")

    delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)

    def word(name: str) -> int:
        address = symbol(elf, name) + delta
        raw = dump_state(state, flash, address, address + 4, run / f"battery-{name}.bin")
        return int.from_bytes(raw, "little")

    reads = word("evo_battery_reads")
    raw_level = word("evo_battery_raw")
    if reads != 1 or raw_level != 5:
        raise RuntimeError(f"unexpected emulator battery sample: reads={reads}, raw={raw_level}")
    result = {
        "firmware_version": "7.1.0.4421",
        "image_sha256": image_hash,
        "firmware_entry": "0x001051d0",
        "firmware_callers": ["0x00104da2", "0x00104e58"],
        "battery_reads_at_startup": reads,
        "raw_battery_level": raw_level,
        "flowce_icon_level": min(raw_level, 4),
        "placeholder_calls_at_startup": startup["placeholder_calls"],
        "callback_quit_and_reopen_passed": True,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested",
    }
    output = json.dumps(result, indent=2) + "\n"
    (run / "callback-battery-summary.json").write_text(output)
    print(output, end="")


if __name__ == "__main__":
    main()
