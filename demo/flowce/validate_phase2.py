"""Install, execute, reject damage, and remove the two-part Evo image in guest."""

from __future__ import annotations

import pathlib
import sys
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import json
import os
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_shell import checked
from validate_launcher_hook import check_firmware, read_word
from pack_module import package

BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
EMU = ROOT.parent / "ti84evo-emu"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"
BUILD = ROOT / ".build/flowce/phase2"
HEADER = 16


def main() -> None:
    for path in (BUNDLE, MPY):
        if not path.is_file():
            raise RuntimeError(f"missing {path}")
    check_firmware(BUNDLE)
    checked([sys.executable, str(ROOT / "demo/flowce/build_phase2.py")], ROOT)
    manifest = json.loads((BUILD / "manifest.json").read_text())
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    native_sender = str(EMU / "target/release/send_native.exe")
    out = pathlib.Path(tempfile.mkdtemp(prefix="phase2-", dir=ROOT / ".build/flowce"))
    flash = out / "calc.flash"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    for name in ("EV2DATA", "EV2CODE"):
        checked([native_sender, str(BUNDLE), str(flash),
                 str(BUILD / f"{name}.8mp2"), str(out / f"{name}.state")], ROOT)
    sent = out / "sent.state"
    checked([sender, str(BUNDLE), str(flash), str(BUILD / "EV2LOAD.py"),
             "EV2LOAD", str(sent)], ROOT)
    code = (BUILD / "sample.text").read_bytes()
    stored = flash.read_bytes()
    hits = []
    start = HEADER
    while True:
        at = stored.find(code, start)
        if at < 0:
            break
        if (at - HEADER) % 4 == 0:
            hits.append(at - HEADER)
        start = at + 1
    if len(hits) != 1:
        raise RuntimeError(f"expected one aligned archived code copy, found {hits}")
    code_addr = hits[0]

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int, trace_range: str | None = None) -> tuple[pathlib.Path, str]:
        state = out / f"{label}.state"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state),
                   "--screenshot", str(out / f"{label}.png")]
        if trace_range:
            command += ["--trace-range", trace_range]
        report = checked(command, ROOT)
        (out / f"{label}.txt").write_text(report, encoding="utf-8")
        if "resets: 0" not in report or "stop: cycle-limit" not in report:
            raise RuntimeError(f"guest failed during {label}: {report[-500:]}")
        return state, report

    def word(state: pathlib.Path, address: int) -> int:
        return read_word(cli, BUNDLE, flash, state, address)[0]

    listing, _ = step("listing", sent,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, _ = step("install", listing, "enter wait=500", 250_000_000)
    if word(installed, 0x200a75e0) != 0x2009c7a0 or word(installed, 0x2009c7ac) != code_addr | 1:
        raise RuntimeError("guest loader did not find aligned code and install SmartPad")
    if word(installed, 0x200ab000) != 7 or word(installed, 0x200ab090) != 0:
        raise RuntimeError("initialized or zero data invalid")
    if word(installed, 0x200ab000 + manifest["relocation"]["ram_offset"]) != (
            code_addr + manifest["relocation"]["code_offset"]) | 1:
        raise RuntimeError("RAM to code relocation invalid")
    if word(installed, 0x200ab004) != 12:
        raise RuntimeError("constructor did not run")
    prompt, _ = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    pad, trace = step("smartpad", home, "down down down right right enter wait=300",
                      300_000_000, f"{code_addr:08x}..{code_addr + len(code):08x}")
    if f"N {code_addr:08x}:" not in trace or word(pad, 0x2009c798) != 42:
        raise RuntimeError("C++ callback failed to execute from archive")
    if word(pad, 0x200ab008) != 4:
        raise RuntimeError("allocator did not account for four bytes")
    left, _ = step("leave", pad, "yequ wait=300", 120_000_000)
    listing, _ = step("listing-again", left,
                      "right right right down down enter wait=300", 300_000_000)
    cleanup, _ = step("cleanup", listing, "enter wait=500", 180_000_000)
    if (word(cleanup, 0x200a75e0), word(cleanup, 0x200abffc)) != (0x00674390, 0):
        raise RuntimeError("cleanup did not restore SmartPad and zero arena")

    # Corrupt the data part's claimed code digest, with a fresh archive. This
    # leaves a syntactically valid module whose image must be rejected.
    bad_flash = out / "bad.flash"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(bad_flash)], ROOT)
    import ast
    raw = bytearray(ast.literal_eval((BUILD / "EV2DATA.py").read_text(encoding="ascii").split("=", 1)[1]))
    part_length = 64 + manifest["data_bytes"]
    for offset in (0, part_length + 1, 2 * part_length + 3, 3 * part_length + 6):
        raw[offset + 12] ^= 1
    bad_source = out / "EV2DATA.py"
    bad_source.write_text(f"PART={bytes(raw)!r}\n", encoding="ascii")
    bad_mpy = out / "EV2DATA.mpy"
    checked([str(MPY), "-mcache-lookup-bc", "-msmall-int-bits=31", "-s",
             "EV2DATA.py", "-o", str(bad_mpy), str(bad_source)], ROOT)
    bad_pkg = out / "EV2DATA.8mp2"
    bad_pkg.write_bytes(package("EV2DATA", bad_mpy.read_bytes()))
    for pkg in (bad_pkg, BUILD / "EV2CODE.8mp2"):
        checked([native_sender, str(BUNDLE), str(bad_flash), str(pkg),
                 str(out / f"bad-{pkg.name}.state")], ROOT)
    bad_sent = out / "bad-sent.state"
    checked([sender, str(BUNDLE), str(bad_flash), str(BUILD / "EV2LOAD.py"),
             "EV2LOAD", str(bad_sent)], ROOT)
    # Reuse the same step helper with the damaged flash.
    flash = bad_flash
    listing, _ = step("bad-listing", bad_sent,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    rejected, _ = step("bad-install", listing, "enter wait=500", 250_000_000)
    if word(rejected, 0x200a75e0) != 0x00674390 or word(rejected, 0x200abffc):
        raise RuntimeError("damaged image changed launcher state")
    summary = {"code_address": f"0x{code_addr:08x}", "sample_marker": 42,
               "valid_install_and_cleanup": True, "damaged_rejected": True,
               "hardware": "pending", "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
