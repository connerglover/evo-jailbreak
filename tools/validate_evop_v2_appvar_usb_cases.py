"""Compare native USB AppVar duplicate and size behavior in disposable emulator RAM."""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import tempfile

import cbor2

from package_resident_bundle_transfer import load_client
from validate_archive_wrap import run
from validate_evop_ram_list_replace_general import active_payloads
from validate_evop_v2_appvar_import_trace import ROOT, FIXTURE, FLASH, APPVAR


BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
TRANSFER = ROOT / "target/release/emu_ram_appvar_transfer.exe"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def import_ram(output: Path, label: str, flash: Path, native: Path,
               previous: Path | None = None) -> Path:
    state = output / f"{label}.state"
    args = [str(TRANSFER), str(BUNDLE), str(flash), str(native), str(state)]
    if previous:
        args.append(str(previous))
    report = run(output / f"{label}-send.txt", *args)
    if "sent EzDcSave type=8 to guest RAM" not in report:
        raise RuntimeError(f"{label}: native transfer did not report success")
    return state


def export_ram(output: Path, label: str, flash: Path, state: Path) -> bytes:
    client = load_client()
    listing = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", str(CLI), "run", str(BUNDLE),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(listing))
    matches = [row for row in client.cbor_loads(listing.read_bytes())["data"]
               if client.directory_display_name(row) == "EzDcSave"]
    if len(matches) != 1 or matches[0]["type"] != 8:
        raise AssertionError(f"{label}: expected exactly one type-8 AppVar")
    exported = output / f"{label}-export.cbor"
    run(output / f"{label}-export.txt", str(CLI), "run", str(BUNDLE),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/xfr/" + client.variable_resource_name(matches[0]),
        "--usb-out", str(exported))
    value = client.cbor_loads(exported.read_bytes())
    if value["metaData"]["type"] != 8 or value["metaData"]["flags"] != 0:
        raise AssertionError(f"{label}: exported variable is not RAM type 8")
    return value["data"]


def variant(output: Path, label: str, data: bytes) -> Path:
    native = cbor2.loads(APPVAR.read_bytes())
    native["size"] = len(data)
    native["data"] = data
    path = output / f"{label}.8xv2"
    path.write_bytes(cbor2.dumps(native))
    return path


def main() -> None:
    if not all(path.is_file() for path in (FLASH, APPVAR, CLI, TRANSFER)):
        raise FileNotFoundError("build transfer helper and set EVO_APPVAR_TRACE_FIXTURE")
    initial = APPVAR.read_bytes()
    body = cbor2.loads(initial)["data"]
    if len(body) != 492 or body[200] != 0:
        raise AssertionError("expected synthetic 492-byte control AppVar")
    with tempfile.TemporaryDirectory(prefix="evop-appvar-usb-cases-", dir=ROOT / ".build") as raw:
        output = Path(raw)
        flash = output / "duplicate.flash"
        shutil.copyfile(FLASH, flash)
        first = import_ram(output, "first", flash, APPVAR)
        if export_ram(output, "first", flash, first) != body:
            raise AssertionError("initial RAM AppVar differs")
        baseline = flash.read_bytes()
        changed = bytearray(body)
        changed[200] = 0xa5
        second = import_ram(output, "duplicate", flash,
                            variant(output, "duplicate", bytes(changed)), first)
        if export_ram(output, "duplicate", flash, second) != changed:
            raise AssertionError("duplicate replacement differs")
        if flash.read_bytes() != baseline:
            raise AssertionError("RAM duplicate transfer changed flash")
        print("duplicate: one RAM type-8 AppVar, byte 200 replaced, flash unchanged")

        flash = output / "size.flash"
        shutil.copyfile(FLASH, flash)
        source = flash.read_bytes()
        larger = bytearray(body) + bytearray(1024 - len(body))
        larger[8:12] = (1020).to_bytes(4, "little")
        larger[16:20] = (996).to_bytes(4, "little")
        state = import_ram(output, "size1024", flash,
                           variant(output, "size1024", bytes(larger)))
        if export_ram(output, "size1024", flash, state) != larger:
            raise AssertionError("1024-byte AppVar differs")
        current = flash.read_bytes()
        if current[16 + 0x380000:16 + 0x680000] != source[16 + 0x380000:16 + 0x680000] or \
                active_payloads(current) != active_payloads(source):
            raise AssertionError("1024-byte transfer changed signed or active Archive payloads")
        print("size: 1024-byte RAM type-8 AppVar exported intact; signed/active Archive payloads unchanged")
        print("fixture", sha(initial), "emulator only")


if __name__ == "__main__":
    main()
