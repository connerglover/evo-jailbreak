"""Validate v6 USB preflight with guest read responses and fake exports.

The emulator source is copied to a disposable file. No physical USB port is
opened and no guest Python program, key, or Archive writer is used.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit
from preflight_resident_v6_usb import (
    BASELINE_INDEX, baseline, read_device,
)
from usb_client import load_client


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
SOURCE_SHA256 = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def guest_get(output: Path, flash: Path, uri: str, name: str) -> bytes:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    path = output / name
    result = subprocess.run(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--usb-get", uri, "--usb-out", str(path)], cwd=ROOT,
        capture_output=True, text=True, timeout=120)
    (output / f"{name}.txt").write_text(result.stdout + result.stderr,
                                         encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"guest USB read failed for {uri}")
    return path.read_bytes()


class FakeUsb:
    def __init__(self, info: str, directory: str, expected: dict,
                 *, corrupt: str | None = None, extra_line: str | None = None,
                 wrong_info: str | None = None, drift: bool = False):
        self.info = info
        self.directory = directory
        self.expected = expected
        self.corrupt = corrupt
        self.extra_line = extra_line
        self.wrong_info = wrong_info
        self.drift = drift
        self.calls = []
        self.directory_reads = 0

    def call(self, *args: str) -> str:
        self.calls.append(args)
        if args == ("--get-info",):
            return self.wrong_info or self.info
        if args == ("--list-files",):
            self.directory_reads += 1
            if self.drift and self.directory_reads == 2:
                return self.directory.replace("  Image7", "  Missing")
            return self.directory + (self.extra_line or "")
        if len(args) == 4 and args[0] == "--get-file":
            _, name, type_id, destination = args
            item = self.expected[name]
            if int(type_id) != item["type"]:
                raise RuntimeError("fake received wrong type")
            data = (BASELINE_INDEX.parent / item["filename"]).read_bytes()
            if name == self.corrupt:
                data = data[:-3] + bytes((data[-3] ^ 1,)) + data[-2:]
            Path(destination).write_bytes(data)
            return f"saved {name} type={type_id} to {destination} ({len(data)} bytes)\n"
        raise RuntimeError(f"preflight issued a write or unexpected USB command: {args}")


def expect_refusal(label: str, output: Path, fake: FakeUsb, expected: dict,
                   client: object, message: str) -> None:
    try:
        read_device(fake, output / label, expected, client)
    except RuntimeError as exc:
        if message not in str(exc):
            raise RuntimeError(f"{label}: wrong refusal: {exc}") from exc
    else:
        raise RuntimeError(f"{label}: ambiguous or damaged response passed")


def main() -> None:
    client = load_client()
    expected = baseline(BASELINE_INDEX, client)
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("guest source flash differs from pinned v6 fixture")
    audit(ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    output = Path(tempfile.mkdtemp(prefix="v6-readonly-usb-validation-",
                                   dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    raw_info = guest_get(output, flash, "hh01/sys/attributes", "info.cbor")
    raw_directory = guest_get(output, flash,
                              "hh01/inf/res?name=directory&gotohome=1",
                              "directory.cbor")
    if flash.read_bytes() != source:
        raise RuntimeError("guest USB reads changed the disposable flash fixture")
    info = client.parse_cbor_info(raw_info)
    info_text = "".join(f"  {key}: {value}\n" for key, value in sorted(info.items()))
    directory = client.cbor_loads(raw_directory, reject_duplicate_keys=True)
    directory_text = "".join(
        f"  {client.directory_display_name(row):20s} type={row.get('type', 0):2d}"
        f"  size={row.get('size', 0):8d}  {'ARC' if row.get('mem') else 'RAM'}\n"
        for row in directory["data"])
    successful = FakeUsb(info_text, directory_text, expected)
    result = read_device(successful, output / "matching", expected, client)
    if (len(result["visible_exports"]) != 13 or
            len(successful.calls) != 17 or
            [args[0] for args in successful.calls] !=
            ["--get-info", "--list-files"] + ["--get-file"] * 13 +
            ["--list-files", "--get-info"]):
        raise RuntimeError("matching preflight made unexpected USB calls")
    expect_refusal("tampered-export", output,
                   FakeUsb(info_text, directory_text, expected, corrupt="APPIMG"),
                   expected, client, "export differs")
    first_archive = next(line for line in directory_text.splitlines(True)
                         if line.rstrip().endswith("ARC"))
    expect_refusal("duplicate-directory", output,
                   FakeUsb(info_text, directory_text, expected,
                           extra_line=first_archive),
                   expected, client, "duplicate device directory")
    expect_refusal("missing-archive", output,
                   FakeUsb(info_text, directory_text.replace(first_archive, ""), expected),
                   expected, client, "visible Archive directory differs")
    expect_refusal("directory-drift", output,
                   FakeUsb(info_text, directory_text, expected, drift=True),
                   expected, client, "directory changed")
    expect_refusal("wrong-os", output,
                   FakeUsb(info_text, directory_text, expected,
                           wrong_info=info_text.replace("7.1.0.4421", "7.1.0.9999")),
                   expected, client, "OS version differs")
    expect_refusal("wrong-product", output,
                   FakeUsb(info_text, directory_text, expected,
                           wrong_info=info_text.replace("product: 23-", "product: 24-")),
                   expected, client, "not TI-84 Evo")
    expect_refusal("duplicate-identity", output,
                   FakeUsb(info_text, directory_text, expected,
                           wrong_info=info_text + "  pkg-version: 7.1.0.4421\n"),
                   expected, client, "ambiguous or malformed device-info")
    damaged = output / "damaged-baseline"
    shutil.copytree(BASELINE_INDEX.parent, damaged)
    path = damaged / "APPIMG.8xp2"
    data = path.read_bytes()
    path.write_bytes(data[:-3] + bytes((data[-3] ^ 1,)) + data[-2:])
    try:
        baseline(damaged / "sha256.json", client)
    except RuntimeError as exc:
        if "baseline export differs" not in str(exc):
            raise RuntimeError(f"damaged baseline produced wrong refusal: {exc}") from exc
    else:
        raise RuntimeError("damaged local baseline passed")
    summary = {"guest_info_and_directory_read_without_flash_change": True,
               "matching_exports": len(result["visible_exports"]),
               "allowed_usb_calls_only": True,
               "tampered_export_rejected": True,
               "duplicate_directory_rejected": True,
               "missing_archive_rejected": True,
               "directory_drift_rejected": True,
               "wrong_os_and_product_rejected": True,
               "duplicate_identity_rejected": True,
               "tampered_baseline_rejected": True,
               "evidence_dir": str(output),
               "scope": "disposable guest reads plus fake export transport; no physical port"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
