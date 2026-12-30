"""Drive the concrete DesktopUsb methods with disposable guest USB and keys.

The guest CLI cannot keep its USB session live across commands, so only RAM
directory deletion is modeled by the bridge. Transfer, key navigation, result
screens, Archive writes, and wrapper exports are real emulator operations.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from usb_client import load_client
from validate_archive_wrap import run
from validate_resident_v7_controller import INFO, IDENTITY
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
INSTALLED_D = ROOT / ".build/guest-resident-upgrade-kaawjczu/working.flash"
INSTALLED_C = ROOT / ".build/resident-v7-wrappers-zttau9r0/working.flash"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class GuestDesktop(v7.DesktopUsb):
    def __init__(self, output: Path, source: Path):
        super().__init__("GUEST-ONLY", output)
        self.bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
        self.sender = ROOT / "target/release/evo-jailbreak.exe"
        self.cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
        self.flash = output / "working.flash"
        shutil.copyfile(source, self.flash)
        self.source = source.read_bytes()
        self.state: Path | None = None
        self.screen: Path | None = None
        self.ram_name: str | None = None
        self.counter = 0
        self.operations: list[str] = []
        self.skip_next_export_write = False
        self.client = load_client()

    def info(self) -> str:
        # The bridge exercises guest USB/key paths but does not emulate serial
        # system-info formatting or the owner's 13 archived baseline exports.
        return INFO

    def verify_visible_backup(self, extra: tuple[str, ...], manifest: dict) -> bool:
        if extra:
            raise RuntimeError("read-only guest probe expected no wrapper prefix")
        return True

    def guest_run(self, script: str) -> None:
        if self.state is None:
            raise RuntimeError("guest has no transferred program state")
        self.counter += 1
        path = self.journal_dir / f"step-{self.counter}"
        next_state = path.with_suffix(".state")
        next_screen = path.with_suffix(".png")
        report = run(path.with_suffix(".txt"), str(self.cli), "run",
                     str(self.bundle), "--flash-file", str(self.flash),
                     "--load-state", str(self.state), "--keys", script,
                     "--max-cycles", "650000000", "--save-state",
                     str(next_state), "--screenshot", str(next_screen))
        if "resets: 0 " not in report:
            raise RuntimeError("guest adapter key path reset")
        self.state, self.screen = next_state, next_screen

    def guest_export(self, name: str, path: Path) -> None:
        directory = self.journal_dir / f"directory-{self.counter}.cbor"
        run(self.journal_dir / f"directory-{self.counter}.txt", str(self.cli),
            "run", str(self.bundle), "--flash-file", str(self.flash),
            "--usb-get", "hh01/inf/res?name=directory", "--usb-out",
            str(directory))
        rows = self.client.cbor_loads(directory.read_bytes(),
                                      reject_duplicate_keys=True)["data"]
        selected = [row for row in rows if
                    self.client.directory_display_name(row) == name and
                    row.get("type") == 15 and row.get("mem")]
        if len(selected) != 1:
            raise RuntimeError(f"guest export {name} was absent or ambiguous")
        raw = path.with_suffix(".cbor")
        run(self.journal_dir / f"export-{name}.txt", str(self.cli), "run",
            str(self.bundle), "--flash-file", str(self.flash), "--usb-get",
            "hh01/xfr/" + self.client.variable_resource_name(selected[0]),
            "--usb-out", str(raw))
        body = raw.read_bytes()
        path.write_bytes(body + self.client.evo_checksum(body).to_bytes(2, "big"))

    def call(self, *args: str) -> str:
        self.operations.append(args[0])
        if args[0] == "--list-files":
            archive = [f"  {item.name} type=15 size={item.length} ARC"
                       for item in entries(self.flash.read_bytes())
                       if item.type_id == 17 and item.status == 255]
            ram = [f"  {self.ram_name} type=15 size=100 RAM"] if self.ram_name else []
            return "\n".join(archive + ram) + "\n"
        if args[0] == "--keys" and args[1:] == ("0x1F", "0x01", "0x09"):
            self.guest_run("prgm down enter wait=300")
            return ""
        if args[0] == "--key" and args[1:] == ("0x35",):
            self.guest_run("yequ wait=900")
            return ""
        if args[0] == "--screenshot":
            if self.screen is None:
                raise RuntimeError("guest screenshot requested before screen")
            shutil.copyfile(self.screen, args[1])
            return ""
        if args[0] == "--delete-file":
            if args[1:] != (self.ram_name, "15"):
                raise RuntimeError("guest cleanup targeted wrong variable")
            self.ram_name = None
            return ""
        if args[0] == "--get-file":
            if args[2] != "15":
                raise RuntimeError("guest export type differs")
            if not self.skip_next_export_write:
                self.guest_export(args[1], Path(args[3]))
            else:
                self.skip_next_export_write = False
            return ""
        if len(args) == 2 and Path(args[0]).is_file():
            program, name = Path(args[0]), args[1]
            self.counter += 1
            state = self.journal_dir / f"sent-{self.counter}.state"
            run(self.journal_dir / f"sent-{self.counter}.txt", str(self.sender),
                str(self.bundle), str(self.flash), str(program), name,
                str(state))
            self.state, self.ram_name = state, name
            self.screen = None
            return ""
        raise RuntimeError(f"unmapped guest desktop operation: {args}")


def main() -> None:
    v7.package()
    audit(ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    output = Path(tempfile.mkdtemp(prefix="v7-desktop-guest-", dir=ROOT / ".build"))
    fresh_dir = output / "fresh"
    fresh_dir.mkdir()
    fresh = GuestDesktop(fresh_dir, SOURCE)
    probe_journal = v7.Journal(fresh_dir / "probe.jsonl")
    gcres = v7.read_only_probe(fresh, probe_journal, "gcres", IDENTITY)
    if gcres["result"] != list(v7.EXPECTED_GCRES):
        raise RuntimeError("concrete read-only gate differs")
    try:
        v7.read_only_probe(fresh, probe_journal, "gdnext", IDENTITY)
    except RuntimeError as exc:
        if "RAM Python directory is not empty" not in str(exc):
            raise
    else:
        raise RuntimeError("second probe ran before RAM cleanup")
    fresh.cleanup("GCRES")
    gdnext = v7.read_only_probe(fresh, probe_journal, "gdnext", IDENTITY)
    if gdnext["result"] != 64:
        raise RuntimeError("concrete GDNEXT result differs")
    fresh.cleanup("GDNEXT")
    if fresh.ram_name is not None or fresh.flash.read_bytes()[PERSISTENT] != fresh.source[PERSISTENT]:
        raise RuntimeError("read-only gate did not clean RAM name or changed flash")
    probe_events = probe_journal.events()
    expected_events = tuple((row["event"], row["hash"], row["sha256"])
                            for row in probe_events[1:3])
    controller = v7.Controller(fresh, probe_journal, v7.package(), IDENTITY)
    fresh_gcres = controller.manual_stage_zero("gcres", expected_events)
    if fresh_gcres["next"] != "preflight" or fresh.ram_name != "GCRES":
        raise RuntimeError("fresh stage-zero GCRES did not stop for manual cleanup")
    fresh.cleanup("GCRES")
    preflight = controller.manual_stage_zero("preflight", expected_events)
    if preflight["stage"] != 0 or fresh.ram_name != "GDNEXT":
        raise RuntimeError("guest stage-zero preflight did not leave GDNEXT in RAM")
    fresh.cleanup("GDNEXT")  # Guest bridge models the owner's manual removal.
    first_preflight = next(row for row in probe_journal.events()
                           if row["event"] == "stage_zero_preflight_ok")
    controller.manual_stage_zero("preflight", expected_events)
    second_preflight = [row for row in probe_journal.events()
                        if row["event"] == "stage_zero_preflight_ok"][-1]
    if (first_preflight["screenshot"] == second_preflight["screenshot"] or
            digest(Path(first_preflight["screenshot"]).read_bytes()) !=
            first_preflight["sha256"]):
        raise RuntimeError("repeated preflight overwrote prior screenshot")
    fresh.cleanup("GDNEXT")
    stage = v7.package()["by_index"][0]
    written = controller.manual_stage_zero("write", expected_events)
    if written["state"] != "awaiting_manual_GD00_cleanup" or fresh.ram_name != "GD00":
        raise RuntimeError("guest stage-zero writer did not stop after one stage")
    fresh.cleanup("GD00")
    postflight = controller.manual_stage_zero("postflight", expected_events)
    if postflight["GDNEXT"] != 65 or fresh.ram_name != "GDNEXT":
        raise RuntimeError("concrete stage-zero GDNEXT 65 postflight differed")
    manual_events = probe_journal.events()
    before = next(row for row in manual_events if row["event"] == "stage_zero_preflight_ok")
    after = next(row for row in manual_events if row["event"] == "stage_zero_postflight_observed")
    if (before["screenshot"] == after["screenshot"] or
            digest(Path(before["screenshot"]).read_bytes()) != before["sha256"] or
            digest(Path(after["screenshot"]).read_bytes()) != after["sha256"]):
        raise RuntimeError("preflight screenshot was overwritten by postflight")
    fresh.cleanup("GDNEXT")
    image = fresh.flash.read_bytes()
    lo = 16 + int(stage["target_vma"], 16)
    if (digest(image[lo:lo + stage["bytes"]]) != stage["content_sha256"] or
            image[SIGNED] != fresh.source[SIGNED] or fresh.ram_name is not None):
        raise RuntimeError("first guarded stage escaped its target or cleanup failed")
    installed_dir = output / "installed-d"
    installed_dir.mkdir()
    installed = GuestDesktop(installed_dir, INSTALLED_D)
    if not installed.gcdpost() or installed.ram_name is not None:
        raise RuntimeError("concrete GCDPOST or cleanup differed")
    completed_dir = output / "completed-c"
    completed_dir.mkdir()
    completed = GuestDesktop(completed_dir, INSTALLED_C)
    if not completed.gccpost() or completed.ram_name is not None:
        raise RuntimeError("concrete GCCPOST or cleanup differed")
    item = v7.package()["wrappers"]["records"][0]
    if not completed.verify_export(item, completed.client):
        raise RuntimeError("actual guest USB EVCKPA export differed")
    completed.skip_next_export_write = True
    try:
        completed.verify_export(item, completed.client)
    except RuntimeError as exc:
        if "export missing after USB success" not in str(exc):
            raise
    else:
        raise RuntimeError("stale export was accepted after successful no-write response")
    result = {"fresh_gcres_and_gdnext": True, "guest_file_manager_and_run_keys": True,
              "stage_zero_fresh_gcres_and_distinct_screenshots": True,
              "repeated_preflight_kept_prior_capture": True,
              "stage_zero_result_and_gdnext_65": True,
              "gcdpost_and_gccpost_screens": True,
              "ram_cleanup_calls": True, "guest_evckpa_export_verified": True,
              "stale_export_refused": True,
              "archive_and_signed_images_preserved_outside_stage": True,
              "physical_port_access": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
