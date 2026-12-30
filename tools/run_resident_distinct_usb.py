"""Resume the measured GCFIXD upgrade through guarded USB stages.

Plan mode is offline. --install requires the connected OS, the exact package,
an empty RAM Python directory, readable progress output, and Home File Manager
screens. A writer is never retried after an ambiguous transfer or run result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from PIL import Image, ImageChops

from audit_launcher_registry import ROOT
from resident_status_ocr import decode
from usb_client import CLIENT, CLIENT_SHA256, CONTROL, UsbTransport, ensure_client


PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v5"
STATUS = PACKAGE / "GDNEXT.py"
PACKAGES = {
    "resident-distinct-postgc-candidate-v4": {
        "manifest": "0e837a5d219d52f20c88217212bcd0889c3cb944a4709d249463c11bd1ded485",
        "data": "7d744b0321eae6f51b21a4034fe4c82d7b6fde3905f215d4423769272fbf6fe1",
        "status": "3ab6cc9a592d96b044f80b9876540bd27c403a9bf79534c2b8c92f7c14c636f9",
        "postflight": "9fa1fffd02b82170266b2dc81cb700f109f7b22a184ddb94f92b652a5ff7af17",
        "relocation": None,
    },
    "resident-distinct-postgc-candidate-v5": {
        "manifest": "ea84a09dc8a8292759ebd8ea7c8e37b4a84bbde8e4adb75db38a76be982f8638",
        "data": "2e6c9576fe55e867205272c892ec424f83224a5d1b60ff51b5976654454d0007",
        "status": "68fd3af5a1a14eb3d0179d4e4e7c793221c572320d92c51aa309063a81a4388c",
        "postflight": "a809870fe6678b8ca826985d624d507b45266bf347bb664dd1b73d35b7f85323",
        "relocation": {"runner_bytes": 736, "exec_ram": "0x20173000",
                       "previous_slot_sha256":
                       "60a17d81cbeb74493ae0417f5e76295a45edca1c1bc832aae56ea04818df82a0"},
    },
    "resident-distinct-postgc-candidate-v6": {
        "manifest": "507c1930d3a0298fa99b77d4634d5e52c049bef5c6024e75eee7a9edf7bc4d10",
        "data": "df2cf617ef33ed36441798b5027422dc090c3582a8fdf556f4cda4c9f01ab7cb",
        "status": "3469bf78a5b98ba8924932824cf7ac5626f8428ee4b953de8f1d17b7ea602598",
        "postflight": "73025fa8c0197eedd7f156b1aebc8302908ed869888b27f345dda8a622594fd1",
        "relocation": {"runner_bytes": 736, "exec_ram": "0x20173000",
                       "previous_slot_sha256":
                       "60a17d81cbeb74493ae0417f5e76295a45edca1c1bc832aae56ea04818df82a0"},
        "hardware_enabled": False,
    },
}
FILE_MANAGER_REFERENCE = CONTROL / "before-gb1a.png"
NATIVE42_REFERENCE = CONTROL / "after-gb1a.png"
POSTFLIGHT_REFERENCE = ROOT / ".build/resident-bundle-postflight-1kj2fwji/installed.png"
REFERENCE_SHA256 = {
    "file_manager": "972e2c782a88b9257548d29e40e1e265d8c8a2e970df961bcc610961c8a9db93",
    "native42": "198847ed5563a924442f7e76bdedf14c257fcc54240937c33cb37563c508fa84",
    "postflight": "902fbcbc2401df25f5a42ab661dc80347fac26305053b7b72da1dfa6c9985f75",
}
EXPECTED_SOURCE_FNV = "0x3b3f6da3"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package_profile(package: Path) -> dict:
    try:
        return PACKAGES[package.name]
    except KeyError as exc:
        raise RuntimeError(f"unsupported resident package: {package.name}") from exc


def text_mask(image: Image.Image, box: tuple[int, int, int, int]) -> bytes:
    left, top, right, bottom = box
    return bytes(int(max(image.getpixel((x, y))) < 120)
                 for y in range(top, bottom) for x in range(left, right))


def stage_file(package: Path, declared: str) -> Path:
    """Resolve a manifest stage inside the selected package directory."""
    package_profile(package)
    parts = declared.replace("\\", "/").split("/")
    if (len(parts) != 3 or parts[:2] !=
            [".build", package.name] or
            not re.fullmatch(r"stage-\d\d-(?:data|header-tail|header-magic|retire)\.py",
                             parts[2])):
        raise RuntimeError(f"unsafe or unexpected stage path: {declared}")
    return package / parts[2]


def load_package(package: Path) -> tuple[dict, dict[int, dict], list[int]]:
    profile = package_profile(package)
    if sha256(package / "manifest.json") != profile["manifest"]:
        raise RuntimeError("resident package manifest differs from pinned bytes")
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("target_name") != "GCFIXD" or
            manifest.get("source_record_fnv") != EXPECTED_SOURCE_FNV or
            manifest.get("target_data_sha256") != profile["data"] or
            manifest.get("evop_relocation") != profile["relocation"] or
            manifest.get("target_data_vma") != 16505064 or
            manifest.get("target_header_vma") != 16517352 or
            sha256(package / "GCFIXD.data.bin") != manifest["target_data_sha256"] or
            sha256(package / "GCFIXD.header.bin") != manifest["target_header_sha256"]):
        raise RuntimeError("resident package differs from the measured layout")
    stages = manifest["stages"]
    by_index = {stage["index"]: stage for stage in stages}
    order = [stage["index"] for stage in stages]
    if (len(stages) != 41 or len(by_index) != len(stages) or
            order != sorted(order) or order[0] != 0 or order[-3:] != [48, 49, 50] or
            [by_index[i]["label"] for i in (48, 49, 50)] !=
            ["header-tail", "header-magic", "retire-old-GCFIXB"]):
        raise RuntimeError("resident package stage order changed")
    for stage in stages:
        program = stage_file(package, stage["program"])
        if sha256(program) != stage["program_sha256"]:
            raise RuntimeError(f"stage {stage['index']} hash changed")
    if (sha256(package / "GDNEXT.py") != profile["status"] or
            sha256(package / "GCDPOST.py") != profile["postflight"]):
        raise RuntimeError("read-only status or postflight changed")
    return manifest, by_index, order


class Usb(UsbTransport):
    def __init__(self, port: str, journal_dir: Path, package: Path = PACKAGE):
        super().__init__(port, journal_dir)
        self.package = package

    def screenshot(self, path: Path) -> Image.Image:
        try:
            self.call("--screenshot", str(path))
        except subprocess.TimeoutExpired:
            # A screenshot is read-only; a writer is never repeated here.
            time.sleep(5)
            self.call("--screenshot", str(path))
        return Image.open(path).convert("RGB")

    def ram_python_names(self) -> list[str]:
        names = []
        for line in self.call("--list-files").splitlines():
            if re.search(r"type=\s*15\s+size=\s*\d+\s+RAM$", line):
                names.append(line.split()[0])
        return names

    def run_program(self, program: Path, name: str, label: str) -> Path:
        if self.ram_python_names():
            raise RuntimeError("RAM Python directory is not empty; inspect before retrying")
        self.record({"event": "before_transfer", "label": label,
                     "program": str(program), "sha256": sha256(program)})
        self.call(str(program), name)
        if self.ram_python_names() != [name]:
            raise RuntimeError(f"{label}: transfer did not leave one RAM program")
        self.call("--keys", "0x1F", "0x01", "0x09")  # PRGM, Down, Enter
        time.sleep(3)
        selected = self.screenshot(self.journal_dir / f"{label}-selected.png")
        reference = Image.open(FILE_MANAGER_REFERENCE).convert("RGB")
        if (ImageChops.difference(selected.crop((0, 0, 125, 23)),
                                 reference.crop((0, 0, 125, 23))).getbbox() is not None or
                selected.getpixel((5, 40)) != reference.getpixel((5, 40))):
            raise RuntimeError(f"{label}: Python File Manager selection changed")
        self.record({"event": "before_run", "label": label})
        self.call("--key", "0x35")  # Y= Run softkey
        time.sleep(2)
        path = self.journal_dir / f"{label}-result.png"
        self.screenshot(path)
        self.record({"event": "result_captured", "label": label,
                     "screenshot": str(path), "sha256": sha256(path)})
        return path

    def cleanup(self, name: str) -> None:
        self.call("--delete-file", name, "15")
        if self.ram_python_names():
            raise RuntimeError(f"{name}: RAM Python cleanup did not complete")

    def probe(self, label: str) -> int:
        result = self.run_program(self.package / "GDNEXT.py", "GDNEXT", label)
        value = decode(result)
        self.record({"event": "progress", "label": label, "value": value})
        self.cleanup("GDNEXT")
        if value not in (128,) and not 64 <= value <= 114:
            raise RuntimeError(f"progress probe stopped at {value}; inspect {result}")
        return value

    def native42(self, result: Path) -> None:
        actual = Image.open(result).convert("RGB")
        reference = Image.open(NATIVE42_REFERENCE).convert("RGB")
        if text_mask(actual, (0, 100, 120, 112)) != \
                text_mask(reference, (0, 100, 120, 112)):
            raise RuntimeError(f"native result differs from NATIVE 42: {result}")


def next_stage(value: int, by_index: dict[int, dict]) -> int | None:
    if value == 128:
        return None
    index = value - 64
    if index not in by_index:
        raise RuntimeError(f"progress returned unsupported stage {index}")
    return index


def hardware_preflight(usb: Usb) -> int:
    if sha256(ensure_client()) != CLIENT_SHA256:
        raise RuntimeError("local serial client differs from reviewed bytes")
    for label, path in (("file_manager", FILE_MANAGER_REFERENCE),
                        ("native42", NATIVE42_REFERENCE),
                        ("postflight", POSTFLIGHT_REFERENCE)):
        if not path.is_file() or sha256(path) != REFERENCE_SHA256[label]:
            raise RuntimeError(f"{label} hardware screen reference differs")
    if "pkg-version: 7.1.0.4421" not in usb.call("--get-info"):
        raise RuntimeError("connected calculator OS differs from the pinned version")
    return usb.probe("initial-status")


def install(usb: Usb, by_index: dict[int, dict], order: list[int],
            max_stages: int | None) -> None:
    value = hardware_preflight(usb)
    completed = 0
    while (index := next_stage(value, by_index)) is not None:
        if max_stages is not None and completed >= max_stages:
            return
        stage = by_index[index]
        name = f"GD{index:02d}"
        result = usb.run_program(stage_file(usb.package, stage["program"]),
                                 name, f"stage-{index:02d}")
        usb.native42(result)
        usb.record({"event": "native42", "stage": index})
        usb.cleanup(name)
        following = order[order.index(index) + 1] if index != order[-1] else None
        value = usb.probe(f"after-stage-{index:02d}")
        if value != (128 if following is None else 64 + following):
            raise RuntimeError(f"stage {index} did not advance to the expected state")
        completed += 1
    result = usb.run_program(usb.package / "GCDPOST.py", "GCDPOST", "postflight")
    actual = Image.open(result).convert("RGB")
    reference = Image.open(POSTFLIGHT_REFERENCE).convert("RGB")
    if text_mask(actual, (0, 100, 320, 112)) != \
            text_mask(reference, (0, 100, 320, 112)):
        raise RuntimeError(f"postflight differs from installed control: {result}")
    usb.record({"event": "postflight_ok", "screenshot": str(result)})
    usb.cleanup("GCDPOST")
    print(f"GCFIXD stages and postflight complete: {usb.journal_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--port", default=os.environ.get("EVO_USB_SERIAL", "COM4"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--probe", action="store_true",
                      help="transfer and run only GDNEXT; no Archive flash writes")
    mode.add_argument("--install", action="store_true",
                      help="run guarded physical stages; default only verifies the local package")
    parser.add_argument("--max-stages", type=int,
                        help="stop after this many successful stages; next run probes and resumes")
    args = parser.parse_args()
    if args.max_stages is not None and args.max_stages < 1:
        parser.error("--max-stages must be positive")
    if args.max_stages is not None and not args.install:
        parser.error("--max-stages requires --install")
    manifest, by_index, order = load_package(args.package)
    if (args.install or args.probe) and not package_profile(args.package).get(
            "hardware_enabled", True):
        parser.error("v6 hardware use awaits a fresh device preflight and backup review")
    if not args.install and not args.probe:
        print(json.dumps({"package": str(args.package), "stages": len(order),
                          "first": order[0], "last": order[-1],
                          "source_record_fnv": manifest["source_record_fnv"],
                          "mode": "offline package verification"}, indent=2))
        return
    journal_dir = Path(tempfile.mkdtemp(prefix="resident-install-", dir=CONTROL))
    usb = Usb(args.port, journal_dir, args.package.resolve())
    print(f"Hardware journal: {journal_dir}", flush=True)
    if args.probe:
        value = hardware_preflight(usb)
        print(json.dumps({"mode": "Archive-read-only hardware preflight",
                          "progress": value,
                          "next_stage": next_stage(value, by_index),
                          "journal": str(journal_dir)}, indent=2))
        return
    install(usb, by_index, order, args.max_stages)


if __name__ == "__main__":
    main()
