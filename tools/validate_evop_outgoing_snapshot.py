"""Check immutable EVOP send/update snapshots with a fake USB transport."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from evo_sdk import build, init, package, send_info, update_info


class FakeUsb:
    initial: bytes | None = None
    original: Path | None = None
    replacement: bytes | None = None
    listing_mode = "normal"
    last = None

    def __init__(self, port: str, journal_dir: Path):
        self.journal_dir = journal_dir
        self.wrapper = self.initial
        self.writes = 0
        self.sent_path: Path | None = None
        self.__class__.last = self

    def record(self, event: dict) -> None:
        pass

    def call(self, *args: str) -> str:
        if args[0] == "--get-info":
            return "pkg-version: 7.1.0.4421"
        if args[0] == "--list-files":
            if self.listing_mode == "ambiguous" or (self.listing_mode == "duplicate-after" and
                                                    self.writes):
                return ("SDKPKG type=15 size=500 ARC\n"
                        "SDKPKG type=15 size=500 RAM\n")
            return "SDKPKG type=15 size=500 ARC\n" if self.wrapper else ""
        if args[0] == "--send-file":
            self.writes += 1
            assert self.original is not None and self.replacement is not None
            self.original.write_bytes(self.replacement)
            self.sent_path = Path(args[1])
            self.wrapper = self.sent_path.read_bytes()
            return "sent"
        if args[0] == "--get-file":
            assert self.wrapper is not None
            Path(args[3]).write_bytes(self.wrapper)
            return "exported"
        raise AssertionError(args)


def configure(original: Path, replacement: bytes, *, initial: bytes | None = None,
              listing_mode: str = "normal") -> None:
    FakeUsb.original = original
    FakeUsb.replacement = replacement
    FakeUsb.initial = initial
    FakeUsb.listing_mode = listing_mode
    FakeUsb.last = None


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="evop-outgoing-snapshot-",
                                   dir=ROOT / ".build"))
    project = output / "SDKPKG"
    init(project, "SDKPKG")
    build(project, linked=True)
    old = Path(package(project)["file"]).read_bytes()
    source = project / "src/main.c"
    source.write_text(source.read_text().replace("0x07ffu", "0x07e0u"),
                      encoding="utf-8")
    build(project, linked=True)
    info = package(project)
    carrier = Path(info["file"])
    new = carrier.read_bytes()
    if old == new:
        raise RuntimeError("fixture did not create distinct EVOP carriers")

    configure(carrier, old)
    carrier.write_bytes(old)
    try:
        send_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("changed outgoing file was accepted")
    if FakeUsb.last.writes:
        raise RuntimeError("changed outgoing file reached USB")

    carrier.write_bytes(new)
    configure(carrier, old)
    sent = send_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    if (sent["mode"] != "transferred and exported" or
            FakeUsb.last.wrapper != new or FakeUsb.last.writes != 1 or
            FakeUsb.last.sent_path == carrier or carrier.read_bytes() != old or
            (Path(sent["journal"]) / "SDKPKG-outgoing.8py2").read_bytes() != new):
        raise RuntimeError("send did not use its verified journal snapshot")

    carrier.write_bytes(new)
    configure(carrier, old, initial=old)
    updated = update_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    if (updated["mode"] != "updated and exported" or
            FakeUsb.last.wrapper != new or FakeUsb.last.writes != 1 or
            FakeUsb.last.sent_path == carrier or
            Path(updated["backup"]).read_bytes() != old or
            (Path(updated["journal"]) / "SDKPKG-outgoing.8py2").read_bytes() != new):
        raise RuntimeError("update did not preserve old and new carrier bytes")

    carrier.write_bytes(new)
    configure(carrier, old, listing_mode="ambiguous")
    try:
        send_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("ambiguous directory was accepted")
    if FakeUsb.last.writes:
        raise RuntimeError("ambiguous directory reached USB")

    carrier.write_bytes(new)
    configure(carrier, old, listing_mode="duplicate-after")
    try:
        send_info(info, "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("ambiguous post-send directory was accepted")
    if FakeUsb.last.writes != 1:
        raise RuntimeError("ambiguous post-send result retried")

    result = {"changed_package_refused_before_write": True,
              "send_uses_verified_snapshot": True,
              "update_uses_verified_snapshot_and_backup": True,
              "ambiguous_directory_refused": True,
              "ambiguous_post_send_not_retried": True,
              "scope": "fake USB only; no calculator connection"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
