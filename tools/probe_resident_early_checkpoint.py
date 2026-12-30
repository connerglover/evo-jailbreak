"""Try checkpoint-first ordering on a disposable resident GCFIXD fixture.

This is a negative/safety experiment, not an installer package. It checks
whether the resident Home callback stages bytes before remaining Archive
module transfers can safely allocate their records.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


SOURCE = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
PACKAGE = ROOT / ".build/resident-bundle-usb-v3"
ORDER = ("EVCKPA", "EVSA", "EVSB", "EVSC", "EVSD")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reset_after_first_module(output: Path, flash: Path, sent: Path,
                             bundle: Path, cli: Path) -> dict:
    folder = output / "reset-after-EVSA"
    folder.mkdir()
    trial = folder / "working.flash"
    shutil.copyfile(flash, trial)
    before = trial.read_bytes()
    free = host_chain(before)[2]
    if before[16 + free - 6144:16 + free] != b"\xff" * 6144:
        raise RuntimeError("staging span was occupied before Reset RAM")
    stages = (
        ("memory", sent, "wait=2500 2nd toggle wait=500", 850000000, 0),
        ("reset_menu", folder / "memory.state", "7 wait=500", 300000000, 0),
        ("confirm", folder / "reset_menu.state", "1 wait=500", 300000000, 0),
        ("cleared", folder / "confirm.state", "2 wait=1000", 600000000, 1),
        ("home", folder / "cleared.state", "enter wait=300", 300000000, 1),
    )
    for label, previous, keys, cycles, resets in stages:
        state, screen = folder / f"{label}.state", folder / f"{label}.png"
        report = run(folder / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(trial), "--load-state", str(previous),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(state), "--screenshot", str(screen))
        expected = HOME_SHA256 if label == "home" else SCREENS[label]
        if (f"resets: {resets} " not in report or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"Reset RAM screen {label} changed")
    after = trial.read_bytes()
    written = sum(byte != 255 for byte in after[16 + free - 6144:16 + free])
    if (not written or
            after[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000] or
            any(e.name == "GCFIXC" for e in entries(after))):
        raise RuntimeError("early checkpoint callback did not stop safely after EVSA")
    return {"reset_ram_returned_home": True,
            "unheaded_staged_bytes_after_home": written,
            "staging_span": [free - 6144, free],
            "signed_images_unchanged": True}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    indexed = {item["name"]: item for item in manifest["records"]}
    output = Path(tempfile.mkdtemp(prefix="resident-early-checkpoint-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    source = flash.read_bytes()
    if (len([e for e in entries(source) if e.name == "GCFIXD" and e.status == 255]) != 1 or
            any(e.name in ORDER for e in entries(source))):
        raise RuntimeError("source is not checkpoint-free resident GCFIXD")
    observations = []
    reset_control = None
    for name in ORDER:
        item = indexed[name]
        wrapper = Path(item["wrapper"])
        if digest(wrapper.read_bytes()) != item["wrapper_sha256"]:
            raise RuntimeError(f"{name} wrapper differs")
        before = flash.read_bytes()
        if name == "EVSB":
            (output / "before-EVSB.flash").write_bytes(before)
        free = host_chain(before)[2]
        staged_non_erased = sum(byte != 255 for byte in
                                before[16 + free - 6144:16 + free])
        try:
            report = run(output / f"send-{name}.txt", str(sender), str(bundle),
                         str(flash), str(wrapper), name,
                         str(output / f"send-{name}.state"), "--native-file")
            error = None
        except RuntimeError as exc:
            report = (output / f"send-{name}.txt").read_text(encoding="utf-8") if \
                (output / f"send-{name}.txt").exists() else ""
            error = str(exc)
        after = flash.read_bytes()
        found = [e for e in entries(after) if e.name == name and e.status == 255]
        observation = {"name": name, "free_before": free,
                       "unheaded_staged_bytes_before": staged_non_erased,
                       "transfer_succeeded": error is None,
                       "record_active": len(found) == 1,
                       "signed_images_unchanged":
                           after[16 + 0x380000:16 + 0x680000] ==
                           source[16 + 0x380000:16 + 0x680000],
                       "report_tail": report.splitlines()[-1:] if report else [],
                       "error": error}
        observations.append(observation)
        if name == "EVSA" and error is None:
            reset_control = reset_after_first_module(
                output, flash, output / "send-EVSA.state", bundle, cli)
        if error:
            break
    if (len(observations) != 3 or
            [item["name"] for item in observations] != ["EVCKPA", "EVSA", "EVSB"] or
            any(not item["transfer_succeeded"] for item in observations[:2]) or
            observations[2]["transfer_succeeded"] or
            'Remote(\"FL\")' not in (observations[2]["error"] or "") or
            not reset_control or
            reset_control["unheaded_staged_bytes_after_home"] == 0):
        raise RuntimeError("early checkpoint trial no longer reproduces the transfer collision")
    before_failure = (output / "before-EVSB.flash").read_bytes()
    failed = flash.read_bytes()
    after_reset = (output / "reset-after-EVSA/working.flash").read_bytes()
    free = host_chain(before_failure)[2]
    stage_start = free - 6144
    staged_locations = [at for at in range(stage_start, free)
                        if after_reset[16 + at] != 255]
    failed_evbs = [e for e in entries(failed) if e.name == "EVSB"]
    preserved = ("GCFIXD", "EVCKPA", "EVSA")
    before_records = {e.name: e for e in entries(before_failure)
                      if e.name in preserved and e.status == 255}
    after_records = {e.name: e for e in entries(failed)
                     if e.name in preserved and e.status == 255}
    if (len(staged_locations) != reset_control["unheaded_staged_bytes_after_home"] or
            any(failed[16 + at] != after_reset[16 + at]
                for at in staged_locations) or
            len(failed_evbs) != 1 or failed_evbs[0].status != 0 or
            failed_evbs[0].data >= stage_start or
            set(before_records) != set(after_records) or
            any(before_failure[16 + item.data:16 + item.header + 44] !=
                failed[16 + item.data:16 + item.header + 44]
                for item in before_records.values()) or
            failed[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("failed EVSB transfer did not preserve the observed stage collision")
    result = {"transfer_order": list(ORDER), "observations": observations,
              "reset_after_EVSA": reset_control,
              "collision": {"staged_bytes_retained_after_FL": len(staged_locations),
                            "EVSB_record_retired": True,
                            "older_active_records_unchanged": True,
                            "EVSB_data_span_overlaps_staging": True},
              "scope": "disposable emulator negative control; checkpoint-first order is unsafe",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
