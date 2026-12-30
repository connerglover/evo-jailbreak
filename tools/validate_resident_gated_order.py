"""Test checkpoint-first, EVSA-last resident recovery through repeated Reset RAM.

The preinstalled GCFIXD callback processes EVSA first. Holding EVSA until the
other three grouped modules exist should keep unheaded staging erased while
later Archive transfers are still needed. Disposable emulator only.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


SOURCE = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
PACKAGE = ROOT / ".build/resident-bundle-usb-v3"
COMPLETE = ROOT / ".build/resident-bundle-wrappers-4yeuj4cb/working.flash"
ORDER = ("EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def named(image: bytes, name: str):
    return [e for e in entries(image) if e.name == name]


def record_bytes(image: bytes, entry) -> bytes:
    return image[16 + entry.data:16 + entry.header + 44]


def reset_ram(output: Path, label: str, flash: Path, sent: Path,
              bundle: Path, cli: Path) -> tuple[bytes, Path]:
    folder = output / f"reset-{label}"
    folder.mkdir()
    stages = (
        ("memory", sent, "wait=2500 2nd toggle wait=500", 850000000, 0),
        ("reset_menu", folder / "memory.state", "7 wait=500", 300000000, 0),
        ("confirm", folder / "reset_menu.state", "1 wait=500", 300000000, 0),
        ("cleared", folder / "confirm.state", "2 wait=1000", 600000000, 1),
        ("home", folder / "cleared.state", "enter wait=300", 300000000, 1),
    )
    for stage, previous, keys, cycles, resets in stages:
        state, screen = folder / f"{stage}.state", folder / f"{stage}.png"
        report = run(folder / f"{stage}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(previous),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(state), "--screenshot", str(screen))
        expected = HOME_SHA256 if stage == "home" else SCREENS[stage]
        if (f"resets: {resets} " not in report or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"Reset RAM after {label} changed {stage}")
    return flash.read_bytes(), folder / "home.state"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    packages = {item["name"]: item for item in manifest["records"]}
    if set(packages) != set(ORDER):
        raise RuntimeError("package records differ from gated-order trial")
    output = Path(tempfile.mkdtemp(prefix="resident-gated-order-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    original = flash.read_bytes()
    old = named(original, "GCFIXD")
    if len(old) != 1 or old[0].status != 255 or old[0].length != 12288:
        raise RuntimeError("source lacks active GCFIXD")
    if (digest(original[16 + old[0].data:16 + old[0].header]) !=
            manifest["source_hook_data_sha256"] or
            digest(original[16 + old[0].header:16 + old[0].header + 44]) !=
            manifest["source_hook_header_sha256"]):
        raise RuntimeError("source GCFIXD differs from package")
    reference = COMPLETE.read_bytes()
    wanted = named(reference, "GCFIXC")
    if len(wanted) != 1 or wanted[0].status != 255:
        raise RuntimeError("independent completed reference lacks GCFIXC")
    expected_app = record_bytes(reference, wanted[0])
    observations = []
    for name in ORDER:
        item = packages[name]
        wrapper = Path(item["wrapper"])
        if digest(wrapper.read_bytes()) != item["wrapper_sha256"]:
            raise RuntimeError(f"{name} wrapper changed")
        before = flash.read_bytes()
        free = host_chain(before)[2]
        if (before[16 + free - 6144:16 + free + 44] !=
                b"\xff" * (6144 + 44)):
            raise RuntimeError(f"stage target occupied before {name} transfer")
        sent = output / f"send-{name}.state"
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(wrapper), name, str(sent), "--native-file")
        transferred = flash.read_bytes()
        match = named(transferred, name)
        if (len(match) != 1 or match[0].status != 255 or
                match[0].length != item["archive_length"] or
                digest(transferred[16 + match[0].data:
                                   16 + match[0].data + match[0].length]) !=
                item["archive_data_sha256"] or
                digest(transferred[16 + match[0].header:16 + match[0].header + 44]) !=
                item["archive_header_sha256"] or
                transferred[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{name} guest Archive transfer changed")
        free = host_chain(transferred)[2]
        if (transferred[16 + free - 6144:16 + free + 44] !=
                b"\xff" * (6144 + 44) or
                any(e.name == "GCFIXC" for e in entries(transferred))):
            raise RuntimeError(f"resident runner staged before all modules after {name}")
        after, home_state = reset_ram(output, name, flash, sent, bundle, cli)
        ram = read_ram(cli, bundle, flash, home_state,
                       {"marker": (0x2014065c, 4),
                        "checkpoint": (0x20140658, 4)})
        marker = int.from_bytes(ram["marker"], "little")
        checkpoint = int.from_bytes(ram["checkpoint"], "little")
        if checkpoint != 0x02002e0f:
            raise RuntimeError(f"checkpoint selection after {name} changed")
        if name != "EVSA":
            if (after[16 + 0x380000:16 + 0x1000000] !=
                    transferred[16 + 0x380000:16 + 0x1000000] or
                    any(e.name == "GCFIXC" for e in entries(after)) or
                    marker != 0x5f):
                raise RuntimeError(f"missing-EVSA gate wrote during Reset RAM after {name}")
        else:
            active = named(after, "GCFIXC")
            retired = named(after, "GCFIXD")
            if (len(active) != 1 or active[0].status != 255 or
                    record_bytes(after, active[0]) != expected_app or
                    len(retired) != 1 or retired[0].status != 0 or
                    marker != 0x55 or
                    after[16 + 0x380000:16 + 0x680000] !=
                    original[16 + 0x380000:16 + 0x680000]):
                raise RuntimeError("final Reset RAM did not commit canonical GCFIXC")
            for earlier in ORDER:
                saved = named(after, earlier)
                expected = packages[earlier]
                if (len(saved) != 1 or saved[0].status != 255 or
                        digest(after[16 + saved[0].data:
                                     16 + saved[0].data + saved[0].length]) !=
                        expected["archive_data_sha256"]):
                    raise RuntimeError(f"{earlier} changed during final callback")
        observations.append({"after_transfer": name, "reset_ram": True,
                             "checkpoint_tag": f"0x{checkpoint:08x}",
                             "callback_marker": f"0x{marker:02x}",
                             "GCFIXC_active": name == "EVSA",
                             "unheaded_stage_writes_before_final": False})
    result = {"order": list(ORDER), "observations": observations,
              "final_GCFIXC_record_matches_independent_control": True,
              "original_signed_images_unchanged": True,
              "scope": "disposable emulator; host-selected order, no hardware package",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
