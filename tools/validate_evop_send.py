"""Check EVOP USB send guards without opening a serial port."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from evo_sdk import build, init, send


class FakeUsb:
    mode = "fresh"
    last = None

    def __init__(self, port, journal_dir):
        self.port = port
        self.journal_dir = journal_dir
        self.writes = 0
        self.wrapper = None
        self.__class__.last = self

    def record(self, event):
        pass

    def call(self, *args):
        if args[0] == "--get-info":
            return "pkg-version: 7.1.0.4421" if self.mode != "wrong-os" else "pkg-version: 0"
        if args[0] == "--list-files":
            return "SDKPKG type=15 size=500 ARC\n" if self.mode == "duplicate" or self.wrapper else ""
        if args[0] == "--send-file":
            self.writes += 1
            self.wrapper = Path(args[1]).read_bytes()
            return "sent"
        if args[0] == "--get-file":
            Path(args[3]).write_bytes(self.wrapper)
            return "exported"
        raise AssertionError(args)


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="evop-send-check-", dir=ROOT / ".build"))
    project = output / "SDKPKG"
    init(project, "SDKPKG")
    build(project, linked=True)
    offline = send(project, "FAKE", usb_factory=FakeUsb)
    if offline["mode"] != "offline package verification" or FakeUsb.last:
        raise RuntimeError("offline send opened USB")
    for mode in ("wrong-os", "duplicate"):
        FakeUsb.mode = mode
        try:
            send(project, "FAKE", transfer=True, usb_factory=FakeUsb)
        except RuntimeError:
            pass
        else:
            raise RuntimeError(f"{mode} was accepted")
        if FakeUsb.last.writes:
            raise RuntimeError(f"{mode} wrote Archive")
    FakeUsb.mode = "fresh"
    complete = send(project, "FAKE", transfer=True, usb_factory=FakeUsb)
    if complete["mode"] != "transferred and exported" or FakeUsb.last.writes != 1:
        raise RuntimeError("fresh transfer did not verify one exported wrapper")
    result = {"offline_no_usb": True, "wrong_os_refused": True,
              "duplicate_refused": True, "single_transfer_export_verified": True,
              "scope": "fake USB; no calculator connection"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
