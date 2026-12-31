"""Disabled one-use RAM-only GDNEXT cleanup and GDBK23 transfer.

No screenshot, key press, Python run, Archive writer, or replay is available.
The operator must verify the resulting screen and exports separately.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import parse_directory
from plan_v7_gd19_dual_dispatch import BASELINE_NAMES, sha
from resident_status_ocr import decode as decode_status
import reconcile_gd23_ambiguous_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_resident_v7_usb as v7
import verify_gd23_assisted_readback as assisted
from usb_client import UsbTransport


PHYSICAL_TRANSFER_ENABLED = True
ARM_TOKEN = "GD23-GDBK23-RAM-ONLY-9ecc7f845c067fe2-bb3fda60ec503dec-0f97a1b34f858735"
OUTPUT = ROOT / ".build/usb-control/gd23-assisted-gdbk23-transfer-2026-12-30-a"
LOCK = original.PHYSICAL_LOCK.parent / "GD23-assisted-gdbk23-transfer-one-use-lock.json"
ARM_MANIFEST = ROOT / "tools/gd23_assisted_gdbk_transfer_arm.json"
FAKE_VALIDATOR = ROOT / "tools/validate_gd23_assisted_gdbk_transfer_fake.py"
PROGRAM = ROOT / ".build/v7-next-block-probe-23-offline/GDBK23.py"
PROGRAM_SHA256 = "de13d7c13e13b9f6c3cae13f6f2b161ff506d3443802f2f060f112a62ce9df12"
OLD_RAM = ("GDNEXT", 15, 5560, "RAM")
NEW_RAM = ("GDBK23", 15, PROGRAM.stat().st_size - 20, "RAM")
OWNER_STATUS = ROOT / ".build/usb-control/gd23-assisted-status-2026-12-30-a/owner-GDNEXT88.png"
OWNER_STATUS_SHA256 = "0f97a1b34f858735a60f50f3fc8962b82579e096dc81531d3a4a44d57a276782"
PASSIVE = ROOT / ".build/usb-control/gd23-assisted-preflight-2026-12-30-a"
PASSIVE_INFO_SHA256 = "1f788b0fd48e93a2a5e2b456415632a11119321bbec70fdc73530b037926515c"
PASSIVE_DIRECTORY_SHA256 = "5686156ecbf9177818dcf73e3baf8b3fad13972ba05bb86ad5397bae1683a684"


def normalized_source_sha256() -> str:
    source = Path(__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
    source, count = re.subn(r'^ARM_TOKEN = "[^"\n]+"$',
                            'ARM_TOKEN = "<REVIEWED_TOKEN>"', source,
                            count=1, flags=re.MULTILINE)
    if count != 1:
        raise RuntimeError("GD23 assisted transfer arm line differs")
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def verify_arm_manifest() -> dict:
    arm = json.loads(ARM_MANIFEST.read_text(encoding="utf-8"))
    validator = sha(FAKE_VALIDATOR.read_bytes().replace(b"\r\n", b"\n"))
    source = sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))
    normalized = normalized_source_sha256()
    token = ("GD23-GDBK23-RAM-ONLY-" + normalized[:16] + "-" +
             validator[:16] + "-" + OWNER_STATUS_SHA256[:16])
    if (arm.get("kind") != "GD23_assisted_GDBK23_transfer_arm_v1" or
            arm.get("armed_source_sha256") != source or
            arm.get("normalized_source_sha256") != normalized or
            arm.get("fake_validator_sha256") != validator or
            arm.get("owner_status_sha256") != OWNER_STATUS_SHA256 or
            arm.get("passive_info_sha256") != PASSIVE_INFO_SHA256 or
            arm.get("passive_directory_sha256") != PASSIVE_DIRECTORY_SHA256 or
            arm.get("program_sha256") != PROGRAM_SHA256 or
            arm.get("failed_auto_claim_sha256") != assisted.FAILED_CLAIM_SHA or
            arm.get("arm_token") != ARM_TOKEN or ARM_TOKEN != token):
        raise RuntimeError("GD23 assisted transfer reviewed arm manifest differs")
    return arm


def reviewed_input() -> tuple:
    """Bind owner status and passive directory without treating them as a block readback."""
    if (sha(OWNER_STATUS.read_bytes()) != OWNER_STATUS_SHA256 or
            decode_status(OWNER_STATUS) != 88 or
            sha((PASSIVE / "device-info.txt").read_bytes()) != PASSIVE_INFO_SHA256 or
            sha((PASSIVE / "directory.txt").read_bytes()) != PASSIVE_DIRECTORY_SHA256 or
            v7.checked_identity((PASSIVE / "device-info.txt").read_text(encoding="utf-8")) !=
            v7.DEVICE_IDENTITY_SHA256):
        raise RuntimeError("reviewed owner GDNEXT88 or passive identity differs")
    rows = parse_directory((PASSIVE / "directory.txt").read_text(encoding="utf-8"))
    clean = parse_directory(assisted.CLEAN_DIRECTORY.read_text(encoding="utf-8"))
    _directory(rows, clean, [OLD_RAM])
    if rows != tuple(sorted((*clean, OLD_RAM))):
        raise RuntimeError("reviewed passive directory differs beyond GDNEXT RAM")
    return rows


def _directory(rows: tuple, clean: tuple, python_ram: list[tuple]) -> None:
    if ({(n, t, s) for n, t, s, loc in rows if loc == "ARC"} !=
            {(n, t, s) for n, t, s, loc in clean if loc == "ARC"} or
            [row for row in rows if row[1] == 15 and row[3] == "RAM"] != python_ram):
        raise RuntimeError("GD23 assisted transfer Archive or Python RAM directory differs")


def _exports(transport, evidence: Path, label: str, baseline: dict[str, bytes]) -> dict:
    found = {}
    for name in BASELINE_NAMES:
        path = evidence / f"{label}-{name}.bin"
        transport.call("--get-file", name,
                       str(next(row[1] for row in
                                parse_directory((evidence / "before-directory.txt").read_text())
                                if row[0] == name and row[3] == "ARC")), str(path))
        if not path.is_file() or path.read_bytes() != baseline[name]:
            raise RuntimeError(f"GD23 assisted {label} export {name} differs")
        found[name] = sha(path.read_bytes())
    return found


def enter_once(*, port: str, arm_token: str, output: Path, lock: Path,
               transport_factory=UsbTransport, testing_guest: bool = False) -> dict:
    if testing_guest:
        if (port != "GUEST-NO-PORT" or output == OUTPUT or lock == LOCK or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(original.PHYSICAL_LOCK.parent.resolve()) or
                lock.resolve().is_relative_to(original.PHYSICAL_LOCK.parent.resolve())):
            raise RuntimeError("disposable GD23 transfer paths or port differ")
    elif (not PHYSICAL_TRANSFER_ENABLED or port != "COM4" or arm_token != ARM_TOKEN or
          output != OUTPUT or lock != LOCK or transport_factory is not UsbTransport):
        raise RuntimeError("physical GD23 assisted transfer remains disabled")
    verify_arm_manifest()
    contract, baseline = assisted.static_preflight()
    reviewed = reviewed_input()
    if (contract["block_probe_sha256"] != PROGRAM_SHA256 or
            sha(PROGRAM.read_bytes()) != PROGRAM_SHA256 or
            NEW_RAM[2] != 4403):
        raise RuntimeError("source-built GDBK23 RAM container differs")
    if output.exists() or lock.exists() or OUTPUT.exists() or LOCK.exists():
        raise RuntimeError("one-use GD23 transfer output or lock exists; no replay")
    if not output.parent.is_dir() or not lock.parent.is_dir():
        raise RuntimeError("GD23 transfer output/lock parent missing")
    clean = parse_directory(assisted.CLEAN_DIRECTORY.read_text(encoding="utf-8"))
    recovery.create_once(lock, {"kind": "GD23_assisted_GDBK23_one_use_lock_v1",
                                "failed_auto_claim_sha256": assisted.FAILED_CLAIM_SHA,
                                "owner_status_sha256": OWNER_STATUS_SHA256,
                                "passive_directory_sha256": PASSIVE_DIRECTORY_SHA256,
                                "program_sha256": PROGRAM_SHA256,
                                "testing_guest": testing_guest})
    output.mkdir(exist_ok=False)
    recovery.sync_directory(output.parent)
    transport = transport_factory(port, output)
    before_info = transport.call("--get-info")
    identity = v7.checked_identity(before_info)
    before_text = transport.call("--list-files")
    before = parse_directory(before_text)
    _directory(before, clean, [OLD_RAM])
    if before != reviewed:
        raise RuntimeError("fresh GD23 directory differs from reviewed passive snapshot")
    (output / "before-info.txt").write_text(before_info, encoding="utf-8")
    (output / "before-directory.txt").write_text(before_text, encoding="utf-8")
    exports_before = _exports(transport, output, "before", baseline)
    if (v7.checked_identity(transport.call("--get-info")) != identity or
            parse_directory(transport.call("--list-files")) != before):
        raise RuntimeError("GD23 transfer preflight changed during 13 exports")
    recovery.create_once(output / "claim.json", {
        "kind": "GD23_assisted_GDBK23_transfer_claim_v1",
        "failed_auto_claim_sha256": assisted.FAILED_CLAIM_SHA,
        "source_writer_claim_sha256": original.CLAIM_SHA,
        "owner_status_sha256": OWNER_STATUS_SHA256,
        "passive_directory_sha256": PASSIVE_DIRECTORY_SHA256,
        "lock_sha256": sha(lock.read_bytes()),
        "identity_sha256": identity,
        "before_directory_sha256": sha(before_text.encode()),
        "exports_before": exports_before,
        "program_sha256": PROGRAM_SHA256})
    # After this claim, every timeout or mismatch is ambiguous; never retry.
    transport.call("--delete-file", "GDNEXT", "15")
    cleaned_text = transport.call("--list-files")
    cleaned = parse_directory(cleaned_text)
    if cleaned != tuple(row for row in before if row != OLD_RAM):
        raise RuntimeError("exact-name GDNEXT RAM cleanup changed another row")
    (output / "cleaned-directory.txt").write_text(cleaned_text, encoding="utf-8")
    transport.call(str(PROGRAM), "GDBK23")
    after_text = transport.call("--list-files")
    after = parse_directory(after_text)
    _directory(after, clean, [NEW_RAM])
    if after != tuple(sorted((*cleaned, NEW_RAM))):
        raise RuntimeError("GDBK23 transfer changed more than one RAM row")
    after_info = transport.call("--get-info")
    if v7.checked_identity(after_info) != identity:
        raise RuntimeError("device identity changed after GDBK23 transfer")
    (output / "after-info.txt").write_text(after_info, encoding="utf-8")
    (output / "after-directory.txt").write_text(after_text, encoding="utf-8")
    exports_after = _exports(transport, output, "after", baseline)
    if exports_after != exports_before:
        raise RuntimeError("13 user Archive exports changed during RAM-only transfer")
    result = {"kind": "GD23_assisted_GDBK23_transfer_only_v1",
              "state": "AWAITING_OWNER_Y_EQUALS",
              "identity_sha256": identity,
              "before_directory_sha256": sha(before_text.encode()),
              "cleaned_directory_sha256": sha(cleaned_text.encode()),
              "after_directory_sha256": sha(after_text.encode()),
              "program_sha256": PROGRAM_SHA256,
              "owner_status_sha256": OWNER_STATUS_SHA256,
              "RAM_cleanup": "GDNEXT type=15 only",
              "RAM_transfer": "GDBK23 type=15 only",
              "archive_exports_before_after": 13,
              "writer_or_probe_run_used": False,
              "physical_run": not testing_guest}
    recovery.create_once(output / "receipt.json", result)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args(argv)
    if args.port is None and args.arm_token is None:
        verify_arm_manifest()
        print(json.dumps({"physical_transfer_enabled": PHYSICAL_TRANSFER_ENABLED,
                          "program_sha256": PROGRAM_SHA256,
                          "normalized_source_sha256": normalized_source_sha256(),
                          "output_exists": OUTPUT.exists(), "lock_exists": LOCK.exists(),
                          "scope": "status only; no port opened"}, indent=2))
        return
    if not PHYSICAL_TRANSFER_ENABLED:
        parser.error("physical GD23 assisted transfer remains disabled")
    if args.port != "COM4" or args.arm_token != ARM_TOKEN:
        parser.error("exact reviewed COM4 port and token required")
    print(json.dumps(enter_once(port=args.port, arm_token=args.arm_token,
                                output=OUTPUT, lock=LOCK), indent=2))


if __name__ == "__main__":
    main()
