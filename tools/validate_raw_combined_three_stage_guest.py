"""Host-seeded Archive carrier trial for three real combined stage/journal entries.

The source flash, carrier records and journal are disposable emulator fixtures.
Only the three guarded stage payloads execute in the guest. Nothing is sent to
hardware; the controller is not a released installer.
"""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_combined_checkpoint_journal import _build_record, _token, action, binding, build_record, SLOTS_AT
from build_combined_hook_stages import build as build_stages, validate as validate_stages
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_raw_archive_payload_loader_guest import PAYLOAD_MARKER
from probe_archive_sha256_preflight_guest import sha_source
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import (
    HOOK, HOOK_DATA_SHA256, HOOK_HEADER_SHA256, sha,
)
from validate_combined_journal_archive_guest import INNER_AT, os_record
from validate_combined_journal_first_guest import immutable_layout
from validate_combined_journal_single_entry_guest import combined_payload
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED, inner, model_header


SOURCE_SIZE = 16500
EXPECTED_SCREENS = {
    "valid": "faaa58aceafd67d5a5cf50d34cf7dba3fcb38f7aaf2c37511fbca7d206c61721",  # NATIVE 42
    "mutated_first": "5108db952c55810526c2a8747203b53f0f91b647e749ec7bb50c1ec811a26db7",  # NATIVE 45
    "mutated_second": "5108db952c55810526c2a8747203b53f0f91b647e749ec7bb50c1ec811a26db7",  # NATIVE 45
    "mutated_third": "5108db952c55810526c2a8747203b53f0f91b647e749ec7bb50c1ec811a26db7",  # NATIVE 45
    "corrupt_slot": "f650e2d9ede2eafe6bd52ad67f7c5eaef54727a25c0f960995c55b426f08f630",  # NATIVE 49
}


def carrier(name: str, payload: bytes) -> tuple[bytes, bytes, int]:
    prefix = b"# Fixed-size raw combined stage carrier\n" + PAYLOAD_MARKER
    source = prefix + bytes_literal(payload).encode("ascii")[2:-1] + b"'\n"
    if len(source) + 2 > SOURCE_SIZE:
        raise RuntimeError("combined payload exceeds fixed carrier size")
    source += b"#" * (SOURCE_SIZE - len(source) - 1) + b"\n"
    for extra in range(4):
        try:
            data, header = encode(name, source + b"#" * extra)
            at = data.find(PAYLOAD_MARKER) + len(PAYLOAD_MARKER)
            if at < len(PAYLOAD_MARKER):
                raise RuntimeError("carrier literal missing")
            return data, header, at
        except RuntimeError:
            continue
    raise RuntimeError("fixed carrier alignment differs")


def append(flash: bytearray, free: int, data: bytes, header: bytes) -> int:
    address = free - len(data)
    if flash[16 + address:16 + free + 44] != b"\xff" * (len(data) + 44):
        raise RuntimeError("host-seeded Archive span occupied")
    flash[16 + address:16 + free + 44] = data + header
    return address - 44


def scoped_layout(flash: bytes, journal_data: int,
                  carrier_names: tuple[str, ...] = ("COMBA", "COMBB", "COMBC")):
    layout = immutable_layout(flash, journal_data)
    carriers = tuple((row.data, row.length, row.name) for row in entries(flash)
                     if row.name in (*carrier_names, "COMBHS"))
    names = {name for _, _, name in carriers}
    if (len(carriers) != len(names) or names not in
            (set(carrier_names), set(carrier_names) | {"COMBHS"})):
        raise RuntimeError("exact carrier set missing")
    spans = tuple(span for span in layout.required_spans
                  if (span[0], span[1]) not in {(a, n) for a, n, _ in carriers})
    return replace(layout, required_spans=spans,
                   excluded_installer_payloads=carriers)


def fixture(output: Path, source: bytes, hook_data: bytes, hook_header: bytes,
            carrier_names: tuple[str, ...] = ("COMBA", "COMBB", "COMBC"),
            *, compact_header_loop: bool = False):
    stage_count = 43
    if not 3 <= len(carrier_names) <= 41 or len(set(carrier_names)) != len(carrier_names):
        raise ValueError("3..41 unique raw carriers required")
    flash = bytearray(source)
    free = entries(source)[-1].data - 44
    carrier_rows = []
    for name in carrier_names:
        data, header, _ = carrier(name, b"\xff" * 3000)
        start = free - len(data)
        free = append(flash, free, data, header)
        carrier_rows.append((name, start, len(data), header))
    blank_inner, inner_header = _build_record(b"\xff" * 32, stage_count)
    blank_inner = bytearray(blank_inner)
    blank_inner[48:52] = b"\xff" * 4
    provisional, jheader = os_record(bytes(blank_inner), inner_header)
    journal_data = free - len(provisional)
    free = append(flash, free, provisional, jheader)
    preliminary_flash = bytes(flash)
    layout = scoped_layout(preliminary_flash, journal_data, carrier_names)
    try:
        validate_stages(preliminary_flash, hook_data, hook_header,
                        replace(layout, excluded_installer_payloads=()), 256)
    except ValueError as exc:
        if "required spans must cover every other Archive payload" not in str(exc):
            raise
    else:
        raise RuntimeError("default all-payload guard unexpectedly accepted carriers")
    preliminary = build_stages(output / "provisional-stages", preliminary_flash,
                               hook_data, hook_header, layout,
                               compact_header_loop=compact_header_loop)
    digest, targets = binding(preliminary, hook_data, hook_header)
    final_inner, final_model_header = build_record(preliminary, hook_data, hook_header)
    final_data, final_header = os_record(final_inner, final_model_header)
    if final_header != jheader or len(final_data) != len(provisional):
        raise RuntimeError("journal two-pass geometry differs")
    flash[16 + journal_data:16 + journal_data + len(final_data)] = final_data
    manifest = build_stages(output / "final-stages", bytes(flash), hook_data,
                            hook_header, scoped_layout(bytes(flash), journal_data, carrier_names),
                            compact_header_loop=compact_header_loop)
    if binding(manifest, hook_data, hook_header)[0] != digest:
        raise RuntimeError("journal binding changed between passes")
    if [row["source_sha256"] for row in manifest["stages"][:len(carrier_names)]] != [
            row["source_sha256"] for row in preliminary["stages"][:len(carrier_names)]]:
        raise RuntimeError("combined stages changed between passes")
    payloads = []
    records = []
    offsets = []
    for index, (name, address, length, header) in enumerate(carrier_rows):
        slot = journal_data + INNER_AT + SLOTS_AT + index * 8
        build_dir = output / f"combined-{index}"
        build_dir.mkdir()
        payload = combined_payload(build_dir, Path(manifest["stages"][index]["source"]),
                                   slot, _token(digest, index),
                                   journal_data + len(final_data), journal_data, digest)
        if len(payload) > 4096:
            raise RuntimeError("combined stage exceeds validated scratch")
        data, actual_header, offset = carrier(name, payload)
        if len(data) != length or actual_header != header:
            raise RuntimeError("carrier geometry changed after payload build")
        flash[16 + address:16 + address + length] = data
        payloads.append(payload)
        records.append((address, data + header))
        offsets.append(offset)
    final_flash = bytes(flash)
    # Body replacement cannot change binding or stage assembly. Every header,
    # user payload and immutable journal span remains bound by the stage.
    final_layout = scoped_layout(final_flash, journal_data, carrier_names)
    validate_stages(final_flash, hook_data, hook_header, final_layout, 256)
    final_manifest = build_stages(output / "installed-carrier-stages", final_flash,
                                  hook_data, hook_header, final_layout,
                                  compact_header_loop=compact_header_loop)
    if (binding(final_manifest, hook_data, hook_header)[0] != digest or
            [row["source_sha256"] for row in final_manifest["stages"][:len(carrier_names)]] !=
            [row["source_sha256"] for row in manifest["stages"][:len(carrier_names)]]):
        raise RuntimeError("final carrier bodies changed journal binding or stage guards")
    return final_flash, final_manifest, journal_data, digest, targets, records, offsets, payloads


def run_case(output: Path, label: str, before: bytes, program: Path,
             cli: Path, sender: Path, bundle: Path,
             *, sent_state: Path | None = None) -> tuple[bytes, str, str]:
    flash = output / f"{label}.flash"
    flash.write_bytes(before)
    state = sent_state or output / f"{label}-sent.state"
    if sent_state is None:
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), program.stem, str(state))
        if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{label}: transfer changed persistent flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--screenshot", str(screen))
    return flash.read_bytes(), report, hashlib.sha256(screen.read_bytes()).hexdigest()


def three_carrier_controller(records: list[tuple[int, bytes]],
                             offsets: list[int], sizes: list[int],
                             journal_data: int, digest: bytes) -> str:
    if (len(records), len(offsets), len(sizes)) != (3, 3, 3):
        raise RuntimeError("three raw carriers required")
    # Reuse the validated SHA-256 implementation, extending its immutable
    # inline parameter table by exactly one address, size and digest tuple.
    source = sha_source(records[:2])
    address, record = records[2]
    values = [address, len(record)] + [
        int.from_bytes(hashlib.sha256(record).digest()[i:i + 4], "big")
        for i in range(0, 32, 4)]
    extra = "\\n".join("    .word " + ",".join(f"0x{x:08x}" for x in values[i:i + 4])
                      for i in range(0, len(values), 4))
    if source.count("2:\\n") != 1 or source.count("m<2") != 1:
        raise RuntimeError("SHA controller template differs")
    source = source.replace("2:\\n", extra + "\\n2:\\n").replace("m<2", "m<3")
    words = [tuple(int.from_bytes(raw[-44 + at:-44 + at + 4], "little")
                   for at in (28, 32, 36, 40)) for _, raw in records]
    identities = "\n".join(
        "if (header[3]==17u && *(const volatile uint8_t *)(cursor+4u)==255u && "
        + " && ".join(f"header[{7+i}]==0x{value:08x}u" for i, value in enumerate(row))
        + f") ++found[{index}];"
        for index, row in enumerate(words))
    chain = f'''
    /* One active copy of each exact name in a valid Archive chain. */
    uint32_t cursor=0x00ffffd4u, found[3]={{0u,0u,0u}}, free_at=0u;
    for (uint32_t n=0u; n<128u; ++n) {{
        const volatile uint32_t *header=(const volatile uint32_t *)cursor;
        if (header[0]==0xffffffffu) {{ free_at=cursor; break; }}
        uint32_t length=header[4], padded=(length+3u)&~3u;
        if (header[0]!=0x23455432u || !length ||
            cursor<0x0068002cu || padded>cursor-0x0068002cu) return 91;
        {identities}
        cursor-=padded+44u;
    }}
    if (!free_at || found[0]!=1u || found[1]!=1u || found[2]!=1u) return 91;
'''
    marker = "    const uint32_t *params = table + 64;\n"
    if source.count(marker) != 1:
        raise RuntimeError("SHA source parameter marker differs")
    source = source.replace(marker, marker + chain)
    slots = []
    for index in range(3):
        slot = journal_data + INNER_AT + SLOTS_AT + index * 8
        token = _token(digest, index)
        lo, hi = int.from_bytes(token[:4], "little"), int.from_bytes(token[4:], "little")
        slots.append(f"if (*(const volatile uint32_t *)0x{slot:08x}u!=0x{lo:08x}u || "
                     f"*(const volatile uint32_t *)0x{slot+4:08x}u!=0x{hi:08x}u) return 99;")
    execute = f'''
    volatile uint8_t *code=(volatile uint8_t *)0x20173000u;
    for (uint32_t m=0u; m<3u; ++m) {{
        uint32_t count=m==0u ? {sizes[0]}u : (m==1u ? {sizes[1]}u : {sizes[2]}u);
        uint32_t at=m==0u ? {offsets[0]}u : (m==1u ? {offsets[1]}u : {offsets[2]}u);
        const volatile uint8_t *hex=(const volatile uint8_t *)(params[m*10]+at);
        if (count>4096u) return 95;
        for (uint32_t i=0u; i<count; ++i) {{
            if (hex[0]!=92u || hex[1]!='x') return 91;
            uint32_t hi=hex[2], lo=hex[3];
            hi=hi>='0'&&hi<='9' ? hi-'0' : hi>='a'&&hi<='f' ? hi-'a'+10u : 256u;
            lo=lo>='0'&&lo<='9' ? lo-'0' : lo>='a'&&lo<='f' ? lo-'a'+10u : 256u;
            if (hi>15u || lo>15u) return 91;
            code[i]=(uint8_t)((hi<<4)|lo);
            hex+=4;
        }}
        __asm volatile("dsb\\n\\tisb" ::: "memory");
        uint32_t result=((uint32_t (*)(void))0x20173001u)();
        if (result!=85u) return 99;
        if (m==0u) {{ {slots[0]} }}
        else if (m==1u) {{ {slots[1]} }}
        else {{ {slots[2]} }}
    }}
    return 85;
}}
'''
    tail = "    return 85;\n}\n"
    if source.count(tail) != 1:
        raise RuntimeError("SHA source tail differs")
    return source.replace(tail, execute)


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source differs")
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if (len(hook_data) != 14080 or len(hook_header) != 44 or
            sha(hook_data) != HOOK_DATA_SHA256 or
            sha(hook_header) != HOOK_HEADER_SHA256):
        raise RuntimeError("pinned GCFIXC hook differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="raw-combined-three-stage-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    (seeded, manifest, journal_data, digest, targets,
     records, offsets, payloads) = fixture(output, source, hook_data, hook_header)
    controller = three_carrier_controller(records, offsets, [len(p) for p in payloads],
                                          journal_data, digest)
    native = output / "raw-combined-controller.c"
    native.write_text(controller, encoding="ascii")
    code, _ = compile_payload(native, output / "controller-build")
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    program = output / "RAWCOMB.py"
    program.write_text(loader.replace("__PAYLOAD_BYTES__", bytes_literal(code)),
                       encoding="ascii")
    expected = bytearray(seeded)
    for index, (address, wanted) in enumerate(targets[:3]):
        expected[16 + address:16 + address + len(wanted)] = wanted
        slot = journal_data + INNER_AT + SLOTS_AT + index * 8
        expected[16 + slot:16 + slot + 8] = _token(digest, index)
    cases = {}
    for label in ("valid", "mutated_first", "mutated_second", "mutated_third",
                  "corrupt_slot", "shadow_first"):
        fixture_flash = bytearray(seeded)
        if label.startswith("mutated"):
            index = {"mutated_first": 0, "mutated_second": 1, "mutated_third": 2}[label]
            address, _ = records[index]
            at = address + offsets[index] + 3
            fixture_flash[16 + at] = ord("0") if fixture_flash[16 + at] != ord("0") else ord("1")
        if label == "corrupt_slot":
            fixture_flash[16 + journal_data + INNER_AT + SLOTS_AT] = 0
        if label == "shadow_first":
            free = entries(seeded)[-1].data - 44
            data, header, _ = carrier("COMBA", payloads[0])
            append(fixture_flash, free, data, header)
        before = bytes(fixture_flash)
        # The OS USB receive path refuses a duplicate active carrier before
        # this controller can run. Record that boundary accurately; a save
        # state from clean flash cannot be loaded with different flash bytes.
        if label == "shadow_first":
            flash_path = output / "shadow-first.flash"
            flash_path.write_bytes(before)
            transfer = subprocess.run((str(sender), str(bundle), str(flash_path),
                                       str(program), program.stem,
                                       str(output / "shadow-first-sent.state")),
                                      capture_output=True, text=True)
            transcript = transfer.stdout + transfer.stderr
            (output / "shadow-first-send.txt").write_text(transcript)
            if (transfer.returncode == 0 or 'Remote("BZ")' not in transcript or
                    flash_path.read_bytes()[PERSISTENT] != before[PERSISTENT]):
                raise RuntimeError("duplicate carrier transport refusal differs")
            cases[label] = {"result": "transport_refused_BZ; native scan not exercised",
                            "persistent_exact": True}
            continue
        after, report, screen = run_case(output, label, before, program,
                                         cli, sender, bundle)
        wanted = bytes(expected) if label == "valid" else before
        if ("resets: 0 " not in report or after[PERSISTENT] != wanted[PERSISTENT] or
                after[SIGNED] != source[SIGNED] or
                screen != EXPECTED_SCREENS[label]):
            raise RuntimeError(f"{label}: reset or unexpected persistent flash delta")
        if label == "valid":
            journal, = (row for row in entries(after)
                        if row.name == "EVJOUR" and row.status == 255)
            head = model_header(after[16 + journal.header:16 + journal.header + 44])
            progress_state, state_label = action(inner(after, journal_data), head,
                                                  manifest, hook_data, hook_header, after)
            if (progress_state.completed, state_label) != (3, "erased"):
                raise RuntimeError("three real stages did not commit journal progress")
        cases[label] = {"screen_sha256": screen,
                        "persistent_exact": True, "resets": 0}
    result = {"scope": "three real combined stages in host-seeded raw Archive carriers; emulator only",
              "output": str(output), "controller_bytes": len(code),
              "stage_bytes": [len(p) for p in payloads],
              "carrier_record_bytes": [len(record) for _, record in records],
              "stage_progress": 3, "cases": cases}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
