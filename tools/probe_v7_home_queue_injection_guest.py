"""Try bounded automatic Home App navigation through the OS queue in guest RAM.

The patch is disposable RAM only. This does not install a controller or write a
completion marker, and the tested state begins at Home after a Reset RAM.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_launcher_capacity import read_ram
from probe_systick_chain import connect
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_app_installer import EVO_COLOR_SHA256


FLASH = ROOT / ".build/v7-prompt-hook-install-tocdwyr5/working.flash"
STATE = ROOT / ".build/v7-prompt-hook-install-tocdwyr5/reset-run.state"
FLASH_SHA = "8bff5634a5adfeda142650b845ebea41458ca981c6351fffc5d27e579745d8bd"
STATE_SHA = "0930e11ea9d80d0cb1964a086be6329c391df1721a6714eaa7c81311fcbcb89a"
VECTOR = 0x2014003C
PROBE = 0x20140C00
FLAG = 0x20140F80


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> dict:
    if digest(FLASH) != FLASH_SHA or digest(STATE) != STATE_SHA:
        raise RuntimeError("pinned post-reset Home guest fixture differs")
    if digest(ROOT / ".build/v7-prompt-hook-install-tocdwyr5/home.png") != HOME_SHA256:
        raise RuntimeError("pinned starting Home screen differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-home-queue-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(FLASH, flash)
    code, disasm = compile_payload(ROOT / "payload/reset_prompt_home_queue_probe.S",
                                   output / "build")
    (output / "disassembly.txt").write_text(disasm)
    if len(code) > 256:
        raise RuntimeError("probe exceeds guarded RAM scratch")
    patched = output / "patched.state"
    process, sock = connect(cli, bundle, flash, STATE, patched)
    try:
        with sock:
            vector = bytes.fromhex(rsp_packet(sock, f"m{VECTOR:x},4"))
            scratch = bytes.fromhex(rsp_packet(sock, f"m{PROBE:x},100"))
            flag = bytes.fromhex(rsp_packet(sock, f"m{FLAG:x},1"))
            if (vector != (0x20140801).to_bytes(4, "little") or
                    set(scratch) != {0} or flag != b"\0"):
                raise RuntimeError("Home vector or probe scratch differs")
            for address, raw in ((PROBE, code),
                                 (VECTOR, (PROBE | 1).to_bytes(4, "little"))):
                if rsp_packet(sock, f"M{address:x},{len(raw):x}:{raw.hex()}") != "OK":
                    raise RuntimeError(f"guest RAM patch failed at {address:#x}")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not patched.is_file():
            raise RuntimeError("guest did not save patched state")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    cases = {}
    for label, source_state in (("auto", patched), ("repeat", None)):
        state = output / f"{label}.state"
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state",
                     str(source_state or output / "auto.state"),
                     "--keys", "wait=300", "--max-cycles", "300000000",
                     "--save-state", str(state), "--screenshot", str(screen))
        observed = read_ram(cli, bundle, flash, state,
                            {"flag": (FLAG, 1), "vector": (VECTOR, 4)})
        cases[label] = {"stop": report.splitlines()[0],
                        "reset_count": 1 if "resets: 1 " in report else -1,
                        "screen_sha256": digest(screen),
                        "flag": observed["flag"][0],
                        "vector": f"0x{int.from_bytes(observed['vector'], 'little'):08x}"}
    if (cases["auto"]["screen_sha256"] != EVO_COLOR_SHA256 or
            cases["repeat"]["screen_sha256"] != EVO_COLOR_SHA256 or
            any(case["flag"] != 1 or case["reset_count"] != 1 or
                case["vector"] != f"0x{PROBE | 1:08x}"
                for case in cases.values()) or
            flash.read_bytes() != FLASH.read_bytes()):
        raise RuntimeError("automatic one-shot Home App queue did not hold")
    result = {"scope": "disposable guest RAM patch; no hardware or transferable installer",
              "output": str(output), "probe_bytes": len(code), "cases": cases,
              "initial_home_sha256": HOME_SHA256,
              "persistent_flash_unchanged": True,
              "limit": "no completion marker write or archived-controller resume"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
