"""Locate the native USB AppVar visibility boundary in disposable emulation."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import tempfile

import cbor2

from package_resident_bundle_transfer import load_client
from validate_archive_wrap import run
from validate_evop_ram_list_replace_general import active_payloads
from validate_evop_v2_appvar_import_trace import ROOT, FLASH, APPVAR
from validate_evop_v2_appvar_usb_cases import BUNDLE, CLI, export_ram, variant


CANCEL = ROOT / "target/release/emu_cancel_appvar_import.exe"


def visible(output: Path, label: str, flash: Path, state: Path) -> bool:
    client = load_client()
    listing = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", str(CLI), "run", str(BUNDLE),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(listing))
    matches = [row for row in client.cbor_loads(listing.read_bytes())["data"]
               if client.directory_display_name(row) == "EzDcSave"]
    if len(matches) > 1:
        raise AssertionError("duplicate AppVar names in directory")
    return bool(matches)


def main() -> None:
    if not all(path.is_file() for path in (FLASH, APPVAR, CANCEL, CLI)):
        raise FileNotFoundError("build cancel helper and set EVO_APPVAR_TRACE_FIXTURE")
    body = cbor2.loads(APPVAR.read_bytes())["data"]
    if len(body) != 492:
        raise AssertionError("unexpected synthetic fixture")
    larger = bytearray(body) + bytearray(1024 - len(body))
    larger[8:12] = (1020).to_bytes(4, "little")
    larger[16:20] = (996).to_bytes(4, "little")
    with tempfile.TemporaryDirectory(prefix="evop-appvar-boundary-", dir=ROOT / ".build") as raw:
        output = Path(raw)
        native = variant(output, "size1024", bytes(larger))
        total = len(native.read_bytes())
        source = FLASH.read_bytes()
        for label, cutoff, expected in (("mid-data", "900", False),
                                        ("before-z", str(total), False),
                                        ("after-z", "before-b", True)):
            flash = output / f"{label}.flash"
            state = output / f"{label}.state"
            shutil.copyfile(FLASH, flash)
            report = run(output / f"{label}-send.txt", str(CANCEL), str(flash),
                         str(native), str(state), cutoff)
            match = re.search(r"cancelled_after=(\d+) total=(\d+) finish=Ok\(\(\)\)", report)
            if not match:
                raise AssertionError(f"{label}: unexpected cancellation report {report!r}")
            sent, wire_total = map(int, match.groups())
            if wire_total < total or sent != (900 if label == "mid-data" else wire_total):
                raise AssertionError(f"{label}: cancellation progress differs: {report!r}")
            if visible(output, label, flash, state) != expected:
                raise AssertionError(f"{label}: unexpected AppVar visibility")
            if expected and export_ram(output, label, flash, state) != larger:
                raise AssertionError(f"{label}: post-Z AppVar data differs")
            current = flash.read_bytes()
            if current[16 + 0x380000:16 + 0x680000] != source[16 + 0x380000:16 + 0x680000] or \
                    active_payloads(current) != active_payloads(source):
                raise AssertionError(f"{label}: signed or active Archive payload changed")
            print(f"{label}: visible={expected}, signed and active Archive payloads unchanged")
    print("native USB transport boundary only; guest create rollback remains unverified")


if __name__ == "__main__":
    main()
