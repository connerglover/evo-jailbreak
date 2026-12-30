"""Exercise the v7 desktop controller without opening a physical USB port."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import identity, parse_info
import run_resident_v7_usb as v7


GUEST_STAGES = ROOT / ".build/guest-resident-upgrade-kaawjczu/summary.json"
GUEST_WRAPPERS = ROOT / ".build/resident-v7-wrappers-zttau9r0/summary.json"
GUEST_GC = ROOT / ".build/resident-gc-final-gc-agldw8gg/summary.json"
GUEST_HOVER = ROOT / ".build/gc-hover-icon-s4vxojtv/summary.json"
GUEST_GATE = ROOT / ".build/v7-readonly-gate-7auh3r6m/summary.json"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


INFO = """  bsp-version: 7.1.0
  id: 123456789
  pkg-version: 7.1.0.4421
  product: 23-42
  total-flash: 16777216
  total-ram: 1048576
"""
IDENTITY = digest(json.dumps(identity(parse_info(INFO)), sort_keys=True).encode())


class FakeUsb:
    def __init__(self, metadata: dict):
        self.metadata = metadata
        self.info_text = INFO
        self.status = 64
        self.gcres_lines = v7.EXPECTED_GCRES
        self.archive: dict[str, bytes] = {}
        self.calls = []
        self.fail_stage: int | None = None
        self.advance_before_fail = False
        self.fail_wrapper: str | None = None
        self.save_before_fail = False
        self.postflight_ok = True
        self.backup_ok = True
        self.activated = False
        self.drift_after_info: int | None = None
        self.info_calls = 0

    def info(self) -> str:
        self.calls.append("info")
        self.info_calls += 1
        if self.drift_after_info == self.info_calls:
            return self.info_text.replace("id: 123456789", "id: 123456788")
        return self.info_text

    def gdnext(self) -> int:
        self.calls.append("gdnext")
        return self.status

    def gcres(self):
        self.calls.append("gcres")
        return self.gcres_lines

    def stage(self, index: int, path: Path) -> str:
        self.calls.append(f"stage:{index}")
        expected = self.metadata["by_index"][index]
        if digest(path.read_bytes()) != expected["program_sha256"]:
            raise RuntimeError("fake received changed stage")
        indices = self.metadata["indices"]
        following = indices[indices.index(index) + 1] if index != indices[-1] else None
        if self.fail_stage == index:
            self.fail_stage = None
            if self.advance_before_fail:
                self.status = 128 if following is None else 64 + following
            raise TimeoutError("simulated uncertain stage run")
        self.status = 128 if following is None else 64 + following
        return "NATIVE 42"

    def gcdpost(self) -> bool:
        self.calls.append("gcdpost")
        return self.postflight_ok

    def gccpost(self) -> bool:
        self.calls.append("gccpost")
        return self.activated

    def archive_names(self) -> set[str]:
        self.calls.append("archive_names")
        return set(self.archive)

    def verify_visible_backup(self, extra: tuple[str, ...], manifest: dict) -> bool:
        self.calls.append("backup:" + ",".join(extra))
        return self.backup_ok and set(extra) == set(self.archive)

    def transfer_wrapper(self, name: str, path: Path) -> None:
        self.calls.append(f"transfer:{name}")
        data = path.read_bytes()
        if self.fail_wrapper == name:
            self.fail_wrapper = None
            if self.save_before_fail:
                self.archive[name] = data
            raise TimeoutError("simulated uncertain transfer")
        self.archive[name] = data

    def verify_export(self, item: dict, client) -> bool:
        self.calls.append(f"verify_export:{item['name']}")
        raw = self.archive[item["name"]]
        wrapper = v7.checked_path(v7.BUNDLE, item["wrapper"],
                                  r"(?:EVCKPA|EVSB|EVSC|EVSD|EVSA)\.8py2")
        return raw == wrapper.read_bytes() and digest(raw) == item["wrapper_sha256"]


class BackupDesktop(v7.DesktopUsb):
    """Exercise the real baseline exporter with copied reviewed files."""

    def __init__(self, output: Path, wrappers: dict):
        super().__init__("FAKE-NO-PORT", output)
        self.expected = v7.baseline(v7.BASELINE_INDEX, v7.load_client())
        self.wrappers = {item["name"]: item for item in wrappers["records"]}
        self.extra: tuple[str, ...] = ()
        self.skip_export = False

    def call(self, *args: str) -> str:
        if args == ("--get-info",):
            return INFO
        if args == ("--list-files",):
            archive = [f"  {name} type={item['type']} size={item['size']} ARC"
                       for name, item in sorted(self.expected.items())]
            archive.extend(f"  {name} type=15 size={self.wrappers[name]['archive_length'] - 8} ARC"
                           for name in self.extra)
            return "\n".join(archive) + "\n"
        if len(args) == 4 and args[0] == "--get-file":
            _, name, kind, destination = args
            if int(kind) != self.expected[name]["type"]:
                raise RuntimeError("backup requested wrong type")
            if not self.skip_export:
                Path(destination).write_bytes((v7.BASELINE_INDEX.parent /
                                               self.expected[name]["filename"]).read_bytes())
            self.skip_export = False
            return ""
        raise RuntimeError(f"backup attempted unexpected USB command: {args}")


def refusal(label: str, callback, expected: str) -> None:
    try:
        callback()
    except (RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        if expected not in str(exc):
            raise RuntimeError(f"{label}: wrong refusal: {exc}") from exc
    else:
        raise RuntimeError(f"{label}: invalid state was accepted")


def main() -> None:
    metadata = v7.package()
    with tempfile.TemporaryDirectory(prefix="v7-controller-test-", dir=ROOT / ".build") as tmp:
        output = Path(tmp)
        fake = FakeUsb(metadata)
        journal = v7.Journal(output / "first.jsonl")
        controller = v7.Controller(fake, journal, metadata, IDENTITY)
        assert controller.stages(fresh=True) == 65
        for _ in range(40):
            status = controller.stages(fresh=False)
        assert status == 128
        pending = controller.wrappers()
        assert pending["state"] == "awaiting_reset_and_gccpost"
        refusal("premature completion", controller.finalize, "GCFIXC postflight differs")
        fake.activated = True  # The separate guest OS Reset RAM callback occurred.
        assert controller.finalize()["state"] == "complete"
        assert controller.wrappers()["state"] == "awaiting_reset_and_gccpost"
        if (len([call for call in fake.calls if call.startswith("stage:")]) != 41 or
                len([call for call in fake.calls if call.startswith("transfer:")]) != 5 or
                len([call for call in fake.calls if call == "gcres"]) != 1):
            raise RuntimeError("normal staged flow issued wrong calls")
        records = [json.loads(row) for row in journal.path.read_text().splitlines()]
        if (len([row for row in records if row["event"] == "stage_boundary_ok"]) != 41 or
                len([row for row in records if row["event"] == "wrapper_boundary_ok"]) != 5 or
                not any(row["event"] == "gcfixd_postflight_ok" for row in records)):
            raise RuntimeError("journal omitted stage or wrapper postflight")
        fresh_journal = v7.Controller(FakeUsb(metadata),
                                      v7.Journal(output / "lost.jsonl"), metadata, IDENTITY)
        refusal("missing resume journal", lambda: fresh_journal.stages(fresh=False),
                "requires the existing device-bound")
        corrupt_path = output / "corrupt.jsonl"
        corrupt_path.write_text(journal.path.read_text().replace(
            '"gcfixc_postflight_ok"', '"unreviewed_completion"', 1))
        refusal("corrupt journal", lambda: v7.Controller(
            FakeUsb(metadata), v7.Journal(corrupt_path), metadata, IDENTITY),
                "journal is corrupt")
        refusal("other device journal", lambda: v7.Controller(
            FakeUsb(metadata), v7.Journal(journal.path), metadata, "0" * 64),
                "bound to another package or device")
        wrong = FakeUsb(metadata)
        wrong.info_text = INFO.replace("7.1.0.4421", "7.1.0.9999")
        refusal("wrong OS", lambda: v7.Controller(wrong, v7.Journal(output / "os.jsonl"),
                                                   metadata, IDENTITY).gate(fresh=True),
                "OS version differs")
        wrong.info_text = INFO.replace("product: 23-42", "product: 24-42")
        refusal("wrong product", lambda: v7.Controller(wrong, v7.Journal(output / "product.jsonl"),
                                                        metadata, IDENTITY).gate(fresh=True),
                "not TI-84 Evo")
        wrong.info_text = INFO.replace("id: 123456789", "id: 123456788")
        refusal("wrong identity", lambda: v7.Controller(wrong, v7.Journal(output / "id.jsonl"),
                                                         metadata, IDENTITY).gate(fresh=True),
                "device identity differs")
        wrong.info_text = INFO
        wrong.gcres_lines = ("GCSPACE 16517352 0",)
        refusal("occupied target", lambda: v7.Controller(wrong, v7.Journal(output / "span.jsonl"),
                                                          metadata, IDENTITY).gate(fresh=True),
                "GCRES layout")
        backup_bad = FakeUsb(metadata)
        backup_bad.backup_ok = False
        refusal("backup changed", lambda: v7.Controller(
            backup_bad, v7.Journal(output / "backup.jsonl"), metadata,
            IDENTITY).stages(fresh=True), "visible Archive backup differs")
        if any(call.startswith("stage:") for call in backup_bad.calls):
            raise RuntimeError("stage ran despite changed backup")
        refusal("multi-stage invocation", lambda: v7.Controller(
            FakeUsb(metadata), v7.Journal(output / "many.jsonl"), metadata,
            IDENTITY).stages(fresh=True, limit=2), "one guarded stage")
        backup_dir = output / "concrete-backup"
        backup_dir.mkdir()
        concrete_backup = BackupDesktop(backup_dir, metadata["wrappers"])
        if not concrete_backup.verify_visible_backup((), metadata["wrappers"]):
            raise RuntimeError("concrete 13-file backup refused")
        concrete_backup.extra = ("EVCKPA",)
        if not concrete_backup.verify_visible_backup(("EVCKPA",), metadata["wrappers"]):
            raise RuntimeError("concrete wrapper-prefix backup refused")
        concrete_backup.skip_export = True
        refusal("stale baseline export", lambda: concrete_backup.verify_visible_backup(
            ("EVCKPA",), metadata["wrappers"]), "was not written")
        drifted = FakeUsb(metadata)
        drifted.drift_after_info = 2
        refusal("identity drift before writer", lambda: v7.Controller(
            drifted, v7.Journal(output / "drift.jsonl"), metadata,
            IDENTITY).stages(fresh=True), "device identity differs")
        if any(call.startswith("stage:") for call in drifted.calls):
            raise RuntimeError("stage ran after identity changed")
        ambiguous = FakeUsb(metadata)
        ambiguous.fail_stage = 0
        running = v7.Controller(ambiguous, v7.Journal(output / "ambiguous-stage.jsonl"),
                                metadata, IDENTITY)
        refusal("uncertain stage", lambda: running.stages(fresh=True), "ambiguous")
        refusal("same-stage retry", lambda: running.stages(fresh=False),
                "did not advance")
        ambiguous.status = 65  # Guest has proven stage zero complete on a later probe.
        assert running.stages(fresh=False) == 66
        for _ in range(39):
            status = running.stages(fresh=False)
        assert status == 128
        if "stage:0" in ambiguous.calls[ambiguous.calls.index("stage:0") + 1:]:
            raise RuntimeError("ambiguous stage was rerun")
        transferred = FakeUsb(metadata)
        transferred.status = 128
        transferred.fail_wrapper = "EVCKPA"
        transferred.save_before_fail = True
        resumed = v7.Controller(transferred, v7.Journal(output / "ambiguous-wrapper.jsonl"),
                                metadata, IDENTITY)
        resumed.journal.record("gcfixd_postflight_ok")
        refusal("uncertain wrapper", resumed.wrappers, "transfer ambiguous")
        assert resumed.wrappers()["state"] == "awaiting_reset_and_gccpost"
        if transferred.calls.count("transfer:EVCKPA") != 1:
            raise RuntimeError("completed ambiguous wrapper was transferred twice")
        absent = FakeUsb(metadata)
        absent.status = 128
        absent.fail_wrapper = "EVCKPA"
        stalled = v7.Controller(absent, v7.Journal(output / "absent-wrapper.jsonl"),
                                metadata, IDENTITY)
        stalled.journal.record("gcfixd_postflight_ok")
        refusal("absent uncertain wrapper", stalled.wrappers, "transfer ambiguous")
        refusal("unsafe absent retry", stalled.wrappers, "ambiguous and absent")
        mixed = FakeUsb(metadata)
        mixed.status = 128
        mixed.archive["EVSC"] = (v7.BUNDLE / "EVSC.8py2").read_bytes()
        ordered = v7.Controller(mixed, v7.Journal(output / "order.jsonl"),
                                metadata, IDENTITY)
        ordered.journal.record("gcfixd_postflight_ok")
        refusal("out of order", ordered.wrappers,
                "complete prefix")
        broken = FakeUsb(metadata)
        broken.status = 128
        broken.archive["EVCKPA"] = b"wrong"
        damaged = v7.Controller(broken, v7.Journal(output / "export.jsonl"),
                                metadata, IDENTITY)
        damaged.journal.record("gcfixd_postflight_ok")
        refusal("changed export", damaged.wrappers,
                "wrapper differs")
        original_zip = v7.ZIP
        v7.ZIP = output / "wrong.zip"
        v7.ZIP.write_bytes(b"wrong")
        try:
            refusal("damaged package", v7.package, "File is not a zip file")
        finally:
            v7.ZIP = original_zip
        disabled = subprocess.run([sys.executable, str(ROOT / "tools/run_resident_v7_usb.py"),
                                   "--install"], cwd=ROOT, capture_output=True, text=True)
        if disabled.returncode == 0 or "physical writer mode remains disabled" not in disabled.stderr:
            raise RuntimeError("physical write mode was reachable")
        stage_guest = json.loads(GUEST_STAGES.read_text())
        wrapper_guest = json.loads(GUEST_WRAPPERS.read_text())
        gc_guest = json.loads(GUEST_GC.read_text())
        hover_guest = json.loads(GUEST_HOVER.read_text())
        gate_guest = json.loads(GUEST_GATE.read_text())
        if (not stage_guest["signed_images_unchanged"] or
                wrapper_guest["transfer_order"] != list(v7.ORDER) or
                any(not (row["reset_ram"] and row["apps_list"]) for row in
                    wrapper_guest["observations"]) or
                not gc_guest["apps_list_before_and_after_gc"] or
                hover_guest["changed_icon_pixels"] != 1080 or
                gate_guest["case_results"]["matching"]["GDNEXT"]["decoded_value"] != 64 or
                not gate_guest["case_results"]["matching"]["GCRES"][
                    "signed_images_and_archive_unchanged"]):
            raise RuntimeError("pinned guest installation evidence differs")
        result = {"package_hashes_and_order": True, "current_os_and_identity_refusals": True,
                  "gcres_and_gdnext_gate": True, "stage_journal_and_postflight": True,
                  "durable_bound_journal_corruption_and_missing_resume_refused": True,
                  "reviewed_visible_archive_backup_rechecked": True,
                  "one_stage_per_invocation": True,
                  "ambiguous_stage_no_auto_retry": True,
                  "ambiguous_wrapper_export_resume": True,
                  "absent_or_changed_wrapper_refused": True,
                  "supervised_reset_then_gccpost_required": True,
                  "guest_stage_wrapper_gc_icon_evidence_checked": True,
                  "physical_write_mode_disabled": True,
                  "scope": "offline and fake transport plus pinned disposable guest evidence"}
        evidence = ROOT / ".build/resident-v7-controller-validation.json"
        evidence.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
