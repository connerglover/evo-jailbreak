"""Resume a first banked save after a staged chunk, then check GC and Reset RAM."""

from __future__ import annotations

from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from evo_sdk import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import run
from validate_evop_archive_replace import compact
from validate_evop_ram_list_replace_general import active_payloads
from validate_evop_save import check, expected_record
from validate_evop_save_blob import FIRST, root, reset_ram, launch_after_reset


def assert_blob(image: bytes) -> None:
    for chunk in range(4):
        check(image, f"BLBA{chr(65 + chunk)}A", 1,
              FIRST[chunk * 255:(chunk + 1) * 255])
    check(image, "BLBMA", 1, root(0, FIRST))


def green(screen, label: str) -> None:
    if screen.getpixel((100, 100)) != (0, 255, 0):
        raise AssertionError(f"{label}: saved blob did not read back")


def main() -> None:
    installed = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    with tempfile.TemporaryDirectory(prefix="evop-blob-initial-resume-", dir=ROOT / ".build") as raw:
        output = Path(raw)
        flash = output / "working.flash"
        shutil.copyfile(installed, flash)
        project = output / "project"
        shutil.copytree(ROOT / "sdk/examples/archive_blob_save_project", project)
        if build(project, linked=True)["libraries"] != ["archive_blob_save"]:
            raise AssertionError("SDK did not link the banked save library")
        run(output / "send.txt", str(sender), str(bundle), str(flash),
            str(project / "build/BLBAPP.py"), "BLBAPP",
            str(output / "sent.state"), "--archive")
        before = flash.read_bytes()
        original = active_payloads(before)
        free = entries(before)[-1].data - 44
        data, header, _ = expected_record("BLBAAA", 1, FIRST[:255])
        start = free - len(data)
        if before[16 + start:16 + free + 44] != b"\xff" * (len(data) + 44):
            raise AssertionError("the staged Archive target is not erased")
        interrupted = bytearray(before)
        interrupted[16 + start:16 + free] = data
        interrupted[16 + free:16 + free + 44] = header
        flash.write_bytes(interrupted)
        check(bytes(interrupted), "BLBAAA", 1, FIRST[:255])
        home = boot(output, "home", cli, bundle, flash)
        green(launch(output, "resume", cli, bundle, flash, home,
                     "down down down down enter wait=300"), "first-bank resume")
        saved = flash.read_bytes()
        assert_blob(saved)
        old_names = {name for name, _ in original}
        if [item for item in active_payloads(saved) if item[0] in old_names] != original or \
                saved[16 + 0x380000:16 + 0x680000] != before[16 + 0x380000:16 + 0x680000]:
            raise AssertionError("resumed save changed old Archive payloads or signed images")
        cold = boot(output, "cold", cli, bundle, flash)
        green(launch(output, "cold-open", cli, bundle, flash, cold,
                     "down down down down enter wait=300"), "cold boot")
        compact(output, "resume-gc", cli, bundle, flash,
                output / "cold-open.state")
        assert_blob(flash.read_bytes())
        gc_home = boot(output, "gc-home", cli, bundle, flash)
        green(launch(output, "gc-open", cli, bundle, flash, gc_home,
                     "down down down down enter wait=300"), "GarbageCollect")
        reset_home = reset_ram(output, cli, bundle, flash)
        green(launch_after_reset(output, "reset-open", cli, bundle, flash,
                                 reset_home, "down down down down enter wait=300"),
              "Reset RAM")
        assert_blob(flash.read_bytes())
        print("first-bank staged chunk resumed; cold boot, GC, Reset RAM passed")
        print("original active Archive payloads and signed images preserved; emulator only")


if __name__ == "__main__":
    main()
