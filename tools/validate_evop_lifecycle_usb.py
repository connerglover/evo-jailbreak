"""Check guarded EVOP update/removal without connecting a calculator."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from evo_sdk import build, init, package, remove, restore, update
from package_resident_bundle_transfer import archived_wrapper, load_client


class FakeUsb:
    initial_wrapper: bytes | None = None
    mode = "normal"
    last = None

    def __init__(self, port: str, journal_dir: Path):
        self.port = port
        self.journal_dir = journal_dir
        self.wrapper = self.initial_wrapper
        self.writes = 0
        self.deletes = 0
        self.__class__.last = self

    def record(self, event: dict) -> None:
        pass

    def call(self, *args: str) -> str:
        if args[0] == "--get-info":
            return "pkg-version: 0" if self.mode == "wrong-os" else "pkg-version: 7.1.0.4421"
        if args[0] == "--list-files":
            return "SDKPKG type=15 size=500 ARC\n" if self.wrapper else ""
        if args[0] == "--get-file":
            Path(args[3]).write_bytes(self.wrapper)
            return "exported"
        if args[0] == "--send-file":
            self.writes += 1
            if self.mode == "uncertain-transfer":
                raise RuntimeError("transfer result unknown")
            self.wrapper = Path(args[1]).read_bytes()
            return "sent"
        if args[0] == "--delete-file":
            self.deletes += 1
            self.wrapper = None
            return "deleted"
        raise AssertionError(args)


def refused(project: Path, *, mode: str, initial: bytes | None) -> None:
    FakeUsb.mode = mode
    FakeUsb.initial_wrapper = initial
    try:
        update(project, "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError(f"{mode} update was accepted")
    if FakeUsb.last.writes or FakeUsb.last.deletes:
        raise RuntimeError(f"{mode} changed a variable")


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="evop-lifecycle-usb-", dir=ROOT / ".build"))
    project = output / "SDKPKG"
    init(project, "SDKPKG")
    build(project, linked=True)
    old_bytes = Path(package(project)["file"]).read_bytes()
    source = project / "src/main.c"
    source.write_text(source.read_text().replace("0x07ffu", "0x07e0u"))
    build(project, linked=True)
    new_bytes = Path(package(project)["file"]).read_bytes()
    if old_bytes == new_bytes:
        raise RuntimeError("update fixture did not change the program")
    FakeUsb.last = None
    if update(project, "FAKE", usb_factory=FakeUsb)["mode"] != \
            "offline update package verification" or FakeUsb.last:
        raise RuntimeError("offline update opened USB")
    if remove(project, "FAKE", usb_factory=FakeUsb)["mode"] != \
            "offline remove plan" or FakeUsb.last:
        raise RuntimeError("offline remove opened USB")
    refused(project, mode="wrong-os", initial=old_bytes)
    refused(project, mode="normal", initial=None)
    client = load_client()
    other = archived_wrapper(client, "SDKPKG", b"print('not EVOP')\n")
    refused(project, mode="normal", initial=other)
    FakeUsb.mode = "normal"
    FakeUsb.initial_wrapper = new_bytes
    unchanged = update(project, "FAKE", transfer=True, usb_factory=FakeUsb)
    if unchanged["mode"] != "already installed" or FakeUsb.last.writes:
        raise RuntimeError("identical update wrote Archive")
    FakeUsb.initial_wrapper = old_bytes
    replaced = update(project, "FAKE", transfer=True, usb_factory=FakeUsb)
    if (replaced["mode"] != "updated and exported" or
            FakeUsb.last.writes != 1 or FakeUsb.last.wrapper != new_bytes or
            Path(replaced["backup"]).read_bytes() != old_bytes or
            not (Path(replaced["journal"]) / "SDKPKG-after.8py2").is_file()):
        raise RuntimeError("replacement or backup verification failed")
    FakeUsb.mode = "uncertain-transfer"
    FakeUsb.initial_wrapper = old_bytes
    try:
        update(project, "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("uncertain transfer was accepted")
    if FakeUsb.last.writes != 1 or FakeUsb.last.wrapper != old_bytes:
        raise RuntimeError("uncertain transfer was retried or old data changed")
    FakeUsb.mode = "normal"
    FakeUsb.initial_wrapper = new_bytes
    removed = remove(project, "FAKE", delete=True, usb_factory=FakeUsb)
    if (removed["mode"] != "removed" or FakeUsb.last.deletes != 1 or
            FakeUsb.last.wrapper is not None or
            Path(removed["backup"]).read_bytes() != new_bytes):
        raise RuntimeError("removal did not retain a verified backup")
    saved = Path(removed["backup"])
    FakeUsb.last = None
    if (restore(saved, "SDKPKG", "FAKE", usb_factory=FakeUsb)["mode"] !=
            "offline backup verification" or FakeUsb.last):
        raise RuntimeError("offline restore opened USB")
    FakeUsb.initial_wrapper = None
    restored = restore(saved, "SDKPKG", "FAKE", transfer=True,
                       usb_factory=FakeUsb)
    if (restored["mode"] != "restored and exported" or
            restored["previous_backup"] is not None or
            FakeUsb.last.wrapper != new_bytes or FakeUsb.last.writes != 1):
        raise RuntimeError("removed carrier was not restored")
    FakeUsb.initial_wrapper = old_bytes
    restored = restore(saved, "SDKPKG", "FAKE", transfer=True,
                       usb_factory=FakeUsb)
    if (restored["mode"] != "restored and exported" or
            Path(restored["previous_backup"]).read_bytes() != old_bytes or
            FakeUsb.last.wrapper != new_bytes):
        raise RuntimeError("restore did not preserve and replace current carrier")
    FakeUsb.initial_wrapper = new_bytes
    unchanged = restore(saved, "SDKPKG", "FAKE", transfer=True,
                        usb_factory=FakeUsb)
    if unchanged["mode"] != "already restored" or FakeUsb.last.writes:
        raise RuntimeError("identical restore wrote Archive")
    invalid = output / "damaged.8py2"
    invalid.write_bytes(new_bytes[:-1] + bytes((new_bytes[-1] ^ 1,)))
    FakeUsb.last = None
    for backup_file, expected_name in ((invalid, "SDKPKG"), (saved, "WRONG")):
        try:
            restore(backup_file, expected_name, "FAKE", transfer=True,
                    usb_factory=FakeUsb)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("invalid restore backup was accepted")
    if FakeUsb.last is not None:
        raise RuntimeError("invalid backup opened USB")
    FakeUsb.mode = "uncertain-transfer"
    FakeUsb.initial_wrapper = old_bytes
    try:
        restore(saved, "SDKPKG", "FAKE", transfer=True, usb_factory=FakeUsb)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("uncertain restore was accepted")
    if FakeUsb.last.writes != 1 or FakeUsb.last.wrapper != old_bytes:
        raise RuntimeError("uncertain restore was retried or old data changed")
    result = {"offline_no_usb": True, "prewrite_guards": True,
              "idempotent_update": True, "replacement_backup_and_export": True,
              "uncertain_transfer_not_retried": True,
              "remove_backed_up_and_verified": True,
              "restore_backup_and_export": True,
              "scope": "fake USB; no calculator connection"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
