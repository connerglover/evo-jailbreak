"""Bound readiness and marker gates for the queued prompt handoff in guest RAM.

The assembly is source-built, but installed only with a debugger RAM patch.
This is not a transferable Archive record or physical hardware test.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_launcher_capacity import read_ram
from probe_systick_chain import connect
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS
from validate_v7_e_prompt_queue_guest import SOURCE, STATE, SOURCE_SHA256, PROTECTED


PRE_FLASH = ROOT / ".build/v7-E-reset-status-h814d3_h/status-0000000c.flash"
PRE_STATE = ROOT / ".build/v7-E-reset-status-h814d3_h/status-0000000c-sent.state"
PRE_FLASH_SHA256 = "a1f74080e7e402ed20a1d18f859744f97bcd651ccebf48bad0afba22ac40fd3b"
PRE_STATE_SHA256 = "c32d65cb550b8aca4c3a623fa10b5fe0239e3dc71a0c54637744b0bbc10e2310"
PRE_RESTORED_SHA256 = "d381872c094d8db3c1647a0ce1eac9e3181150ae982840dd44ade81d293e0423"
PRECLEAR_STATE = ROOT / ".build/reset-prompt-trace/writer-0000000c-before.state"
PRECLEAR_STATE_SHA256 = "49e08e2a1322d33c3696faca80577b670b40afc002cb784d6762b9887e1dfe0a"
WRAPPER_RAM = 0x20140C00
FLAG_RAM = 0x20140E80
VECTOR_RAM = 0x2014003C
OLD_VECTOR = 0x20140801


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def patch(cli: Path, bundle: Path, flash: Path, start: Path, saved: Path,
          code: bytes, override: tuple[int, int] | None = None) -> None:
    process, sock = connect(cli, bundle, flash, start, saved)
    try:
        with sock:
            old = rsp_packet(sock, f"m{VECTOR_RAM:x},4")
            spare = bytes.fromhex(rsp_packet(sock, f"m{WRAPPER_RAM:x},100"))
            flag = rsp_packet(sock, f"m{FLAG_RAM:x},1")
            if (old != OLD_VECTOR.to_bytes(4, "little").hex() or
                    set(spare) != {0} or flag != "00"):
                raise RuntimeError("guest vector, scratch, or flag differs")
            writes = [(WRAPPER_RAM, code),
                      (VECTOR_RAM, (WRAPPER_RAM | 1).to_bytes(4, "little"))]
            if override is not None:
                writes.append((override[0], override[1].to_bytes(4, "little")))
            for address, data in writes:
                if rsp_packet(sock, f"M{address:x},{len(data):x}:{data.hex()}") != "OK":
                    raise RuntimeError(f"guest RAM write failed at {address:#x}")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not saved.is_file():
            raise RuntimeError("patched guest state was not saved")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> dict:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256 or not STATE.is_file():
        raise RuntimeError("post-reset source differs")
    if (digest(PRE_FLASH.read_bytes()) != PRE_FLASH_SHA256 or
            digest(PRE_STATE.read_bytes()) != PRE_STATE_SHA256 or
            digest(PRECLEAR_STATE.read_bytes()) != PRECLEAR_STATE_SHA256):
        raise RuntimeError("pre-reset source differs")
    marker = [item for item in entries(source)
              if item.name == "EVRST" and item.status == 255]
    if len(marker) != 1 or b"# EVRST reset once 0" not in source[
            16 + marker[0].data:16 + marker[0].header]:
        raise RuntimeError("post-reset marker is not consumed")
    before = bytearray(PRE_FLASH.read_bytes())
    marker_at = before.index(b"# EVRST reset once 0") + len(b"# EVRST reset once ")
    before[marker_at] = ord("1")
    if digest(before) != PRE_RESTORED_SHA256:
        raise RuntimeError("pre-reset active marker could not be reconstructed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-prompt-guard-", dir=ROOT / ".build"))
    code, disassembly = compile_payload(ROOT / "payload/reset_prompt_queue_guard.S",
                                        output / "build")
    (output / "disassembly.txt").write_text(disassembly, encoding="utf-8")
    if len(code) > 256 or "20140801" not in disassembly:
        raise RuntimeError("guard does not fit scratch or chain original vector")
    cases = {}
    for label, source_flash, start, override, expected_screen, expected_flag in (
        ("prompt", SOURCE, STATE, None, HOME_SHA256, 1),
        ("not_registered", SOURCE, STATE, (0x200A846C, 0), SCREENS["cleared"], 0),
        ("queue_absent", SOURCE, STATE, (0x20013280, 0), SCREENS["cleared"], 0),
        ("marker_unconsumed", output / "pre.flash", PRE_STATE, None, None, 0),
    ):
        if label == "marker_unconsumed":
            source_flash.write_bytes(before)
        flash = output / f"{label}.flash"
        shutil.copyfile(source_flash, flash)
        patched = output / f"{label}-patched.state"
        patch(cli, bundle, flash, start, patched, code, override)
        final = output / f"{label}-final.state"
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(patched),
                     "--keys", "wait=3000", "--max-cycles", "800000000",
                     "--save-state", str(final), "--screenshot", str(screen))
        flag = read_ram(cli, bundle, flash, final, {"flag": (FLAG_RAM, 1)})["flag"][0]
        actual = digest(screen.read_bytes())
        reset_count = 1 if "resets: 1 " in report else 0 if "resets: 0 " in report else -1
        if ((expected_screen is not None and actual != expected_screen) or
                flag != expected_flag or
                reset_count != (0 if label == "marker_unconsumed" else 1) or
                flash.read_bytes()[PROTECTED] != source_flash.read_bytes()[PROTECTED]):
            raise RuntimeError(f"{label} failed readiness or flash guard")
        cases[label] = {"screen_sha256": actual, "one_shot_flag": flag,
                        "reset_count": reset_count, "protected_flash_unchanged": True}
    # The marker is consumed immediately before the deferred status call.
    # Home is still built at this point, so the queue must not fire early.
    preclear_flash = output / "preclear.flash"
    shutil.copyfile(PRE_FLASH, preclear_flash)
    preclear_state = output / "preclear-patched.state"
    patch(cli, bundle, preclear_flash, PRECLEAR_STATE, preclear_state, code)
    preclear_stop = output / "preclear-stop.state"
    preclear = run(output / "preclear.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(preclear_flash), "--load-state",
                   str(preclear_state), "--break", "0038089c", "--break",
                   "0010a530", "--max-cycles", "900000000", "--save-state",
                   str(preclear_stop))
    preclear_flag = read_ram(cli, bundle, preclear_flash, preclear_stop,
                             {"flag": (FLAG_RAM, 1)})["flag"][0]
    if ("stop: breakpoint pc=0x0038089c" not in preclear or
            preclear_flag != 0 or
            preclear_flash.read_bytes()[PROTECTED] != PRE_FLASH.read_bytes()[PROTECTED]):
        raise RuntimeError("queued event fired before OS RAM clear")
    result = {
        "scope": "source-built guard in disposable RAM vector; no physical USB",
        "assembly_sha256": digest((ROOT / "payload/reset_prompt_queue_guard.S").read_bytes()),
        "code_bytes": len(code), "cases": cases,
        "prompt_reached_home_without_key": True,
        "readiness_and_unconsumed_marker_fail_closed": True,
        "marker_consumed_before_clear_enqueued_early": False,
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
