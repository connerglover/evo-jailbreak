"""Exercise checkpoint-first EVSA-last recovery on disposable emulator flash.

The GCFIXD runner and EVSA are host patched solely inside the disposable
fixture. This deliberately does not create a calculator-ready install package.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from archive_checkpoint_scan import entries
from probe_launcher_capacity import read_ram
from probe_resident_full_module_gate import (
    COMPLETE, ORDER, PACKAGE, SOURCE, build_guarded, digest, record,
)
from validate_archive_chain import host_chain
from validate_archive_wrap import run
from validate_resident_gated_order import reset_ram, record_bytes


def mark(image: bytes, name: str):
    return [item for item in entries(image) if item.name == name]


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    source = SOURCE.read_bytes()
    reference = COMPLETE.read_bytes()
    package = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    listed = {item["name"]: item for item in package["records"]}
    output = Path(tempfile.mkdtemp(prefix="resident-full-gate-validation-",
                                   dir=ROOT / ".build"))
    patched, gated_wrapper, build = build_guarded(output, source, package, reference)
    flash = output / "working.flash"
    flash.write_bytes(patched)
    expected_app = record_bytes(reference, record(reference, "GCFIXC"))
    observations = []
    pre_final = None
    for name in ORDER:
        wrapper = gated_wrapper if name == "EVSA" else Path(listed[name]["wrapper"])
        if name != "EVSA" and digest(wrapper.read_bytes()) != listed[name]["wrapper_sha256"]:
            raise RuntimeError(f"{name} transfer wrapper changed")
        before = flash.read_bytes()
        free = host_chain(before)[2]
        if before[16 + free - 6144:16 + free + 44] != b"\xff" * 6188:
            raise RuntimeError(f"stage target occupied before {name}")
        sent = output / f"send-{name}.state"
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(wrapper), name, str(sent), "--native-file")
        transferred = flash.read_bytes()
        saved = record(transferred, name)
        if name == "EVSA":
            if saved.length != build["gated_evsa_record_length"]:
                raise RuntimeError("gated EVSA record length changed")
        elif (saved.length != listed[name]["archive_length"] or
              digest(transferred[16 + saved.data:16 + saved.data + saved.length]) !=
              listed[name]["archive_data_sha256"] or
              digest(transferred[16 + saved.header:16 + saved.header + 44]) !=
              listed[name]["archive_header_sha256"]):
            raise RuntimeError(f"{name} Archive record changed")
        if transferred[16 + 0x380000:16 + 0x680000] != source[16 + 0x380000:16 + 0x680000]:
            raise RuntimeError("signed images changed during transfer")
        after, home = reset_ram(output, name, flash, sent, bundle, cli)
        ram = read_ram(cli, bundle, flash, home,
                       {"marker": (0x2014065c, 4), "checkpoint": (0x20140658, 4)})
        marker = int.from_bytes(ram["marker"], "little")
        checkpoint = int.from_bytes(ram["checkpoint"], "little")
        if checkpoint != 0x02002e0f:
            raise RuntimeError(f"checkpoint tag changed after {name}")
        if name != "EVSA":
            if (marker != 0x5f or
                after[16 + 0x380000:16 + 0x1000000] !=
                    transferred[16 + 0x380000:16 + 0x1000000] or
                mark(after, "GCFIXC")):
                raise RuntimeError(f"early callback wrote flash after {name}")
            if name == "EVSD":
                pre_final = bytes(after)
        else:
            active = mark(after, "GCFIXC")
            retired = mark(after, "GCFIXD")
            if (marker != 0x55 or len(active) != 1 or active[0].status != 255 or
                record_bytes(after, active[0]) != expected_app or
                len(retired) != 1 or retired[0].status != 0):
                raise RuntimeError("final callback failed to activate canonical GCFIXC")
            if after[16 + 0x380000:16 + 0x680000] != source[16 + 0x380000:16 + 0x680000]:
                raise RuntimeError("signed images changed during activation")
        observations.append({"after_transfer": name, "reset_ram": True,
                             "checkpoint_tag": f"0x{checkpoint:08x}",
                             "callback_marker": f"0x{marker:02x}",
                             "GCFIXC_active": name == "EVSA"})
    if pre_final is None:
        raise RuntimeError("pre-final fixture was not captured")
    rejected = []
    for scenario in ("damaged_EVSB", "occupied_target"):
        branch = output / f"{scenario}.flash"
        damaged = bytearray(pre_final)
        if scenario == "damaged_EVSB":
            saved = record(damaged, "EVSB")
            at = 16 + saved.data + 96
            damaged[at] ^= 1
        else:
            current_free = host_chain(damaged)[2]
            evsa_padded = (build["gated_evsa_record_length"] + 3) & ~3
            future_free = current_free - evsa_padded - 44
            at = 16 + future_free - 6144 + 3 * 256
            if damaged[at] != 255:
                raise RuntimeError("occupied-target control was not erased")
            damaged[at] = 0
        branch.write_bytes(damaged)
        sent = output / f"send-EVSA-{scenario}.state"
        run(output / f"send-EVSA-{scenario}.txt", str(sender), str(bundle),
            str(branch), str(gated_wrapper), "EVSA", str(sent), "--native-file")
        damaged = branch.read_bytes()
        after, home = reset_ram(output, scenario, branch, sent, bundle, cli)
        ram = read_ram(cli, bundle, branch, home,
                       {"marker": (0x2014065c, 4), "checkpoint": (0x20140658, 4)})
        marker = int.from_bytes(ram["marker"], "little")
        expected = 0x6b if scenario == "damaged_EVSB" else 0x6d
        if (marker != expected or
            after[16 + 0x380000:16 + 0x1000000] !=
                damaged[16 + 0x380000:16 + 0x1000000] or
            mark(after, "GCFIXC")):
            raise RuntimeError(f"{scenario} did not refuse before writing flash")
        rejected.append({"scenario": scenario, "callback_marker": f"0x{marker:02x}",
                         "archive_and_signed_flash_unchanged": True})
    result = {**build, "transfer_order": list(ORDER), "observations": observations,
              "rejected_controls": rejected,
              "canonical_GCFIXC_record": True, "signed_images_unchanged": True,
              "scope": "host-patched disposable emulator fixture only",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
