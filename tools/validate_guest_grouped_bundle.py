"""Guest-transfer four grouped modules, then host-wire the resident emulator runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries, python_source
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_dynamic_gc_stage import name_words
from build_grouped_stage_bundle import build as build_bundle
from build_segmented_app_installer import fnv1a
from probe_launcher_capacity import read_ram
from probe_two_stage_restart import RUNNER_RAM
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run

SOURCE = ROOT / ".build/two-stage-gc-restart-ezbusdwh/compacted.flash"


def render_finalizer(data: bytes, header: bytes, prefix_fnv: int,
                     retired_4k_fnv: int | None = None,
                     old_name: str = "GCFIXB") -> str:
    text = (ROOT / "payload/archive_resident_gc_finalize.c.in").read_text(encoding="utf-8")
    replacements = {
        "@DATA_FNV@": f"0x{fnv1a(data):08x}",
        "@OLD_PREFIX_FNV@": f"0x{prefix_fnv:08x}",
        "@RETIRED_4K_FNV@": f"0x{retired_4k_fnv or 0:08x}",
        "@HEADER_ASSIGNMENTS@": "\n".join(
            f"    wanted[{i}] = 0x{value:08x}u;"
            for i, value in enumerate(struct.unpack("<11I", header))),
    }
    for prefix, name in (("OLD", old_name), ("CHECK", "EVCKPA"),
                         ("NEW", "GCFIXC")):
        replacements.update({f"@{prefix}_WORD{i}@": f"0x{value:08x}"
                             for i, value in enumerate(name_words(name))})
    for key, value in replacements.items():
        if text.count(key) != 1:
            raise RuntimeError(f"finalizer placeholder {key} changed")
        text = text.replace(key, value)
    return text


def build_runner(output: Path, manifest: dict, data: bytes, header: bytes,
                 retired_4k_fnv: int | None = None,
                 old_name: str = "GCFIXB") -> bytes:
    template = (ROOT / "payload/archive_grouped_runner.c.in").read_text(encoding="utf-8")
    table = "\n".join(
        f'        ".word 0x{module["record_length"]:08x}, '
        f'0x{module["payload_bytes"]:08x}, '
        f'{module["payload_fnv"]}\\n\\t"'
        for module in manifest["modules"])
    source = (template.replace("@METADATA_ASM@", table)
              .replace("@FINALIZER_SOURCE@",
                       render_finalizer(data, header,
                                        int(manifest["old_prefix_fnv"], 16),
                                        retired_4k_fnv, old_name)))
    path = output / "grouped-runner.c"
    path.write_text(source, encoding="utf-8")
    native, _ = compile_payload(path, output / "native-grouped-runner",
                                ("EVO_ENABLE_FINALIZE=1",) +
                                (("EVO_ALLOW_RETIRED_GCFIXB4=1",)
                                 if retired_4k_fnv is not None else ()))
    if len(native) > 4096 or len(native) % 4:
        raise RuntimeError("grouped resident runner exceeds the 4 KiB slot")
    return native


def patch_runner(flash: bytearray, runner: bytes) -> None:
    hook = next(e for e in entries(flash)
                if e.name == "GCFIXB" and e.status == 255 and e.length == 12288)
    slot = 16 + hook.data + 8192
    flash[slot:slot + 4096] = b"\xff" * 4096
    flash[slot:slot + len(runner)] = runner


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="guest-grouped-bundle-", dir=ROOT / ".build"))
    before = SOURCE.read_bytes()
    manifest = build_bundle(before, output / "bundle")
    data = (output / "bundle/GCFIXC.data.bin").read_bytes()
    header = (output / "bundle/GCFIXC.header.bin").read_bytes()
    runner = build_runner(output, manifest, data, header)
    flash = output / "working.flash"
    neutral_source = output / "neutral.c"
    neutral_source.write_text(
        "#include <stdint.h>\nuint32_t evo_entry(void *a, uint32_t b, uint32_t c)"
        " {(void)a;(void)b;(void)c;return 85u;}\n", encoding="ascii")
    neutral, _ = compile_payload(neutral_source, output / "native-neutral")
    quiet = bytearray(before)
    patch_runner(quiet, neutral)
    flash.write_bytes(quiet)
    expected_names = []
    for module in manifest["modules"]:
        name = module["name"]
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            module["file"], name, str(output / f"send-{name}.state"), "--archive")
        current = flash.read_bytes()
        match = [e for e in entries(current) if e.name == name and e.status == 255]
        if (len(match) != 1 or match[0].length != module["record_length"] or
                python_source(current, match[0]) != Path(module["file"]).read_bytes() or
                current[16 + 0x380000:16 + 0x680000] !=
                before[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{name} guest transfer differs from bundle")
        expected_names.append(name)
    transferred = bytearray(flash.read_bytes())
    if len(entries(transferred)) >= 64:
        raise RuntimeError("bundle exceeded current Archive scan bound")
    patch_runner(transferred, runner)  # host-only boot-record upgrade boundary
    (output / "transferred.flash").write_bytes(transferred)
    flash.write_bytes(transferred)
    free = host_chain(transferred)[2]
    target = free - 6144
    if transferred[16 + target:16 + free] != b"\xff" * 6144:
        raise RuntimeError("staging area was touched during module transfers")
    state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    old = [e for e in entries(after) if e.name == "GCFIXB"]
    new = [e for e in entries(after) if e.name == "GCFIXC" and e.status == 255]
    ram = read_ram(cli, bundle, flash, state,
                   {"marker": (0x2014065c, 4), "checkpoint": (0x20140658, 4)})
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
            after[16 + target:16 + free] != data or
            len(old) != 1 or old[0].status != 0 or len(new) != 1 or
            after[16 + free:16 + free + 44] != header or
            int.from_bytes(ram["marker"], "little") != 0x55 or
            int.from_bytes(ram["checkpoint"], "little") != 0x02002e0f or
            after[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest-transferred grouped bundle did not commit")
    result = {"output": str(output), "modules_guest_transferred": expected_names,
              "archive_records_before": len(entries(before)),
              "archive_records_after_transfer": len(entries(transferred)),
              "resident_runner_bytes": len(runner),
              "data_match": True, "new_record_active": True,
              "old_record_retired": True, "home_screen_match": True,
              "resets": 0,
              "host_only_step": "copy runner into active GCFIXB extension",
              "scope": "disposable emulator; not a calculator-side package"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
