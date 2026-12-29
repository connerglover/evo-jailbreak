"""Check the EVOMENU archive package and USB guards without a calculator."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_evo_program import parse_transfer_source
from evo_sdk import menu, send_info, update_info
from package_resident_bundle_transfer import load_client


class FakeUsb:
    initial: bytes | None = None
    mode = "normal"
    last = None

    def __init__(self, port: str, journal_dir: Path):
        self.journal_dir = journal_dir
        self.wrapper = self.initial
        self.writes = 0
        self.__class__.last = self

    def record(self, event: dict) -> None:
        pass

    def call(self, *args: str) -> str:
        if args[0] == "--get-info":
            return "pkg-version: 0" if self.mode == "wrong-os" else "pkg-version: 7.1.0.4421"
        if args[0] == "--list-files":
            return "EVOMENU type=15 size=500 ARC\n" if self.wrapper else ""
        if args[0] == "--get-file":
            Path(args[3]).write_bytes(self.wrapper)
            return "exported"
        if args[0] == "--send-file":
            self.writes += 1
            self.wrapper = Path(args[1]).read_bytes()
            return "sent"
        raise AssertionError(args)


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="evop-menu-usb-", dir=ROOT / ".build"))
    info = menu(output)
    client = load_client()
    raw = Path(info["file"]).read_bytes()
    parsed = client.cbor_loads(raw[:-2])
    if (info["calculator_variable_name"] != "EVOMENU" or
            parsed["metaData"]["type"] != 15 or
            parsed["metaData"]["flags"] != 1 or
            parsed["data"] != client.build_appvar("EVOMENU", (output / "EVOMENU.py").read_text()) or
            parse_transfer_source((output / "EVOMENU.py").read_text()) !=
            (output / "EVOMENU.evop").read_bytes()):
        raise RuntimeError("EVOMENU package does not match the built carrier")
    FakeUsb.last = None
    if send_info(info, "FAKE", usb_factory=FakeUsb)["mode"] != \
            "offline package verification" or FakeUsb.last:
        raise RuntimeError("offline menu package opened USB")
    FakeUsb.mode = "wrong-os"
    FakeUsb.initial = None
    try:
        send_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("wrong OS was accepted")
    if FakeUsb.last.writes:
        raise RuntimeError("wrong OS wrote Archive")
    FakeUsb.mode = "normal"
    FakeUsb.initial = None
    sent = send_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    if sent["mode"] != "transferred and exported" or FakeUsb.last.writes != 1:
        raise RuntimeError("menu send did not verify one exported variable")
    FakeUsb.initial = raw
    unchanged = update_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    if unchanged["mode"] != "already installed" or FakeUsb.last.writes:
        raise RuntimeError("identical menu update wrote Archive")
    FakeUsb.initial = None
    try:
        update_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("menu update accepted a missing carrier")
    if FakeUsb.last.writes:
        raise RuntimeError("missing menu update wrote Archive")
    result = {"archive_wrapper": True, "wrong_os_refused": True,
              "send_export_verified": True, "identical_update_skipped": True,
              "missing_update_refused": True,
              "scope": "fake USB; no calculator connection"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
