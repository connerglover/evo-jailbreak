"""Host-seeded, pre-GC first-Home three-stage resume control on OS 7.1.

COMBHS is deliberately excluded from the stage binding to break the E ->
journal -> carrier -> E hash cycle. Its full-record SHA table catches isolated
carrier corruption, but joint manifest/carrier tampering is NOT authenticated.
This is an emulator experiment, never a hardware installer or release format.
"""

from __future__ import annotations

from dataclasses import replace
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import tempfile
import zlib

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_combined_checkpoint_journal import _build_record, _token, action, binding, SLOTS_AT
from build_combined_hook_stages import build as build_stages, validate as validate_stages
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_archive_sha256_preflight_guest import sha_source
from probe_launcher_capacity import read_ram
from probe_terminal_distinct_fallback import reset_ram
from validate_archive_wrap import run
from validate_combined_hook_install_guest import HOOK, HOOK_DATA_SHA256, HOOK_HEADER_SHA256, sha
from validate_combined_journal_archive_guest import INNER_AT, os_record
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED, inner, model_header
from validate_raw_combined_three_stage_guest import append, carrier, fixture, scoped_layout
from validate_terminal_fallback_guest_install import candidate


E_BYTES = 32768
CALLBACK_AT = 28000
WRAPPER_AT = 4552
MARKER = 0x2014065c
MANIFEST_NAME = "COMBHS"
DIGEST_CHARS = 64


def names_for(stages: int) -> tuple[str, ...]:
    if not 3 <= stages <= 41:
        raise ValueError("3..41 raw stages required")
    # Keep the already validated 3/4-carrier names unchanged. A two-letter
    # suffix extends the namespace without colliding with those records.
    return tuple("COMB" + (chr(ord('A') + i) if i < 26 else
                            "B" + chr(ord('A') + i - 26))
                 for i in range(stages))


def manifest_record(values: tuple[str, str, str, str] | None = None,
                    *, stages: int = 3):
    names_for(stages)
    hashes, tokens, sizes, digest = values or (
        "0" * (stages * 64), "0" * (stages * 16),
        "0" * (stages * 4), "0" * DIGEST_CHARS)
    if tuple(map(len, (hashes, tokens, sizes, digest))) != (
            stages * 64, stages * 16, stages * 4, DIGEST_CHARS):
        raise ValueError("manifest field lengths differ")
    source = (f"H='{hashes}'\nT='{tokens}'\nS='{sizes}'\nD='{digest}'\n").encode("ascii")
    for extra in range(4):
        try:
            data, header = encode(MANIFEST_NAME, source + b"#" * extra)
            if not 256 <= len(data) <= (512 if stages <= 4 else 4096):
                raise RuntimeError("manifest exceeds explicit exclusion bound")
            return data, header, tuple(data.index(k) + len(k) for k in
                                       (b"H='", b"T='", b"S='", b"D='"))
        except RuntimeError:
            continue
    raise RuntimeError("manifest Python record did not align")


def wrapper_source(callback_at: int = CALLBACK_AT) -> str:
    return f'''/* Host-seeded emulator-only first-Home raw controller. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {{r0-r4,lr}}
    ldr r0,=0x2014063c
    ldr r0,[r0]
    ldr r1,[r0,#16]
    subs r0,r1
    movw r1,#{callback_at}
    add r0,r1
    adds r0,#1
    blx r0
    ldr r1,=0x{MARKER:08x}
    str r0,[r1]
    pop {{r0-r4,lr}}
    ldr r12,=0x004d630d
    bx r12
.ltorg
'''


def controller_source(records, offsets, journal_data: int, manifest_data: int,
                      manifest_offsets: tuple[int, int, int, int]) -> str:
    stages = len(records)
    names_for(stages)
    if len(offsets) != stages:
        raise ValueError("carrier offsets differ")
    # Compile with zero digest words. Every expected full-record SHA and token
    # is loaded from the host-seeded COMBHS record at boot, not embedded in E.
    zeros = [(address, b"\0" * len(record)) for address, record in records]
    source = sha_source(zeros[:2])
    constants = []
    for address, record in zeros[2:]:
        constants.extend((address, len(record), *([0] * 8)))
    extra = "\\n".join("    .word " + ",".join(f"0x{x:08x}" for x in constants[i:i + 4])
                      for i in range(0, len(constants), 4))
    source = source.replace("2:\\n", extra + "\\n2:\\n").replace("m<2", f"m<{stages}")
    if source.count(f"m<{stages}") != 1:
        raise RuntimeError("SHA template changed")
    source = source.replace(
        "if (h[i]!=params[m*10+2+i]) return 91;",
        "if (h[i]!=hexword(expected + m*64u + i*8u)) return 91;")
    insert = f'''
static __attribute__((always_inline)) inline uint32_t digit(uint32_t c) {{
    if(c>='0'&&c<='9') return c-'0';
    if(c>='a'&&c<='f') return c-'a'+10u;
    return 256u;
}}
static __attribute__((always_inline)) inline uint32_t hexword(const volatile uint8_t *p) {{
    uint32_t value=0;
    for(uint32_t j=0;j<8u;++j) {{
        uint32_t d=digit(p[j]); if(d>15u) return 0xffffffffu;
        value=(value<<4)|d;
    }}
    return value;
}}
static __attribute__((always_inline)) inline uint32_t hexshort(const volatile uint8_t *p) {{
    uint32_t value=0;
    for(uint32_t j=0;j<4u;++j) {{
        uint32_t d=digit(p[j]); if(d>15u) return 0xffffffffu;
        value=(value<<4)|d;
    }}
    return value;
}}
'''
    source = source.replace("#define ROR", insert + "\n#define ROR")
    marker = "    const uint32_t *params = table + 64;\n"
    identities = []
    for index, (_, raw) in enumerate(records):
        row = [int.from_bytes(raw[-44 + at:-44 + at + 4], "little")
               for at in (28, 32, 36, 40)]
        identities.append("if(header[3]==17u && ((const volatile uint8_t*)cursor)[4]==255u && "
                          + " && ".join(f"header[{7+i}]==0x{value:08x}u"
                                         for i, value in enumerate(row))
                          + f") ++found[{index}];")
    manifest_bytes, manifest_header, _ = manifest_record(stages=stages)
    manifest_head = manifest_data + len(manifest_bytes)
    manifest_words = [int.from_bytes(manifest_header[at:at+4], "little")
                      for at in (28, 32, 36, 40)]
    manifest_identity = " && ".join(
        f"header[{7+i}]==0x{value:08x}u" for i, value in enumerate(manifest_words))
    h, t, s, d = manifest_offsets
    chain = f'''
    /* Full Archive chain and one active copy of each exact carrier. */
    uint32_t cursor=0x00ffffd4u, found[{stages}]={{{','.join('0u' for _ in records)}}},
             manifest_found=0u, free_at=0u;
    for(uint32_t n=0;n<128u;++n) {{
        const volatile uint32_t *header=(const volatile uint32_t *)cursor;
        if(header[0]==0xffffffffu) {{free_at=cursor;break;}}
        uint32_t length=header[4], padded=(length+3u)&~3u;
        if(header[0]!=0x23455432u || !length ||
           cursor<0x0068002cu || padded>cursor-0x0068002cu) return 91;
        {' '.join(identities)}
        if({manifest_identity}) {{
            if(cursor!=0x{manifest_head:08x}u || header[3]!=17u ||
               ((const volatile uint8_t*)cursor)[4]!=255u ||
               length!={len(manifest_bytes)}u) return 91;
            ++manifest_found;
        }}
        cursor-=padded+44u;
    }}
    if(!free_at || {' || '.join(f'found[{i}]!=1u' for i in range(stages))} ||
       manifest_found!=1u) return 91;
    const volatile uint8_t *expected=(const volatile uint8_t*)0x{manifest_data+h:08x}u;
    const volatile uint8_t *tokens=(const volatile uint8_t*)0x{manifest_data+t:08x}u;
    const volatile uint8_t *sizes=(const volatile uint8_t*)0x{manifest_data+s:08x}u;
    const volatile uint8_t *digest=(const volatile uint8_t*)0x{manifest_data+d:08x}u;
    const volatile uint8_t *j=(const volatile uint8_t*)0x{journal_data+INNER_AT:08x}u;
    if(*(const volatile uint32_t*)0x{journal_data+1064:08x}u!=0x23455432u ||
       j[0]!='E'||j[1]!='V'||j[2]!='J'||j[3]!='R'||
       j[4]!='N'||j[5]!='L'||j[6]!='2'||j[7]!=0 ||
       ((const volatile uint32_t*)j)[2]!=2u ||
       ((const volatile uint32_t*)j)[3]!=43u) return 99;
    for(uint32_t i=0;i<32u;++i) {{
        uint32_t hi=digit(digest[2u*i]),lo=digit(digest[2u*i+1u]);
        if(hi>15u||lo>15u||j[16u+i]!=(hi<<4|lo)) return 99;
    }}
    uint32_t crc=0xffffffffu;
    for(uint32_t i=0;i<48u;++i) {{
        crc^=j[i];
        for(uint32_t bit=0;bit<8u;++bit)
            crc=crc>>1 ^ (0xedb88320u & (0u-(crc&1u)));
    }}
    if((crc^0xffffffffu)!=((const volatile uint32_t*)j)[12]) return 99;
    for(uint32_t i=52u;i<64u;++i) if(j[i]!=0u) return 99;
    for(uint32_t i=64u+43u*8u;i<1024u;++i) if(j[i]!=255u) return 99;
    uint32_t progress={stages}u, gap=0u;
    for(uint32_t i=0;i<43u;++i) {{
        const volatile uint8_t *slot=j+64u+i*8u;
        uint32_t erased=1u,match=1u,first=1u;
        for(uint32_t k=0;k<8u;++k) {{
            if(slot[k]!=255u) erased=0u;
            if(i<{stages}u) {{
                uint32_t hi=digit(tokens[i*16u+k*2u]);
                uint32_t lo=digit(tokens[i*16u+k*2u+1u]);
                if(hi>15u||lo>15u) return 99;
                if(slot[k]!=(hi<<4|lo)) match=0u;
                if(k<4u && slot[k]!=(hi<<4|lo)) first=0u;
            }}
        }}
        if(i>={stages}u) {{if(!erased) return 99; continue;}}
        if(!gap && match) continue;
        if(!gap && (erased || first)) {{progress=i;gap=1u;continue;}}
        if(!erased) return 99;
    }}
'''
    if source.count(marker) != 1:
        raise RuntimeError("SHA parameter marker differs")
    source = source.replace(marker, marker + chain)
    execute = f'''
    volatile uint8_t *code=(volatile uint8_t*)0x20173000u;
    for(uint32_t m=progress;m<{stages}u;++m) {{
        uint32_t count=hexshort(sizes+m*4u);
        uint32_t at={' : '.join(f'm=={i}u?{offsets[i]}u' for i in range(stages-1))} : {offsets[-1]}u;
        if(count==0u||count>4096u) return 95;
        const volatile uint8_t *hex=(const volatile uint8_t*)(params[m*10]+at);
        for(uint32_t i=0;i<count;++i) {{
            if(hex[0]!=92u||hex[1]!='x') return 91;
            uint32_t hi=digit(hex[2]),lo=digit(hex[3]);
            if(hi>15u||lo>15u) return 91;
            code[i]=(uint8_t)(hi<<4|lo); hex+=4;
        }}
        __asm volatile("dsb\\n\\tisb" ::: "memory");
        uint32_t result=((uint32_t(*)(void))0x20173001u)();
        if(result!=85u) return result;
        const volatile uint8_t *slot=j+64u+m*8u;
        for(uint32_t k=0;k<8u;++k) {{
            uint32_t hi=digit(tokens[m*16u+k*2u]);
            uint32_t lo=digit(tokens[m*16u+k*2u+1u]);
            if(slot[k]!=(hi<<4|lo)) return 99;
        }}
    }}
    return 85;
}}
'''
    tail = "    return 85;\n}\n"
    if source.count(tail) != 1:
        raise RuntimeError("SHA source tail differs")
    return source.replace(tail, execute)


def seeded_source(output: Path, source: bytes, *, controller: bytes = b"",
                  stages: int = 3, callback_at: int = CALLBACK_AT):
    (output / "e-base").mkdir(parents=True)
    e_base, e_header, _ = candidate(source, output / "e-base")
    if len(e_base) != 12288 or e_base[544:548] != bytes.fromhex("40f21702"):
        raise RuntimeError("fallback E candidate differs")
    wrapper_file = output / "raw-home-wrapper.S"
    wrapper_file.write_text(wrapper_source(callback_at), encoding="ascii")
    wrapper, _ = compile_payload(wrapper_file, output / "wrapper-build")
    if (len(wrapper) > 112 or not len(e_base) <= callback_at <= 0xffff or
            len(controller) > E_BYTES - callback_at):
        raise RuntimeError("first-Home E extension exceeds fixed slots")
    e = bytearray(e_base.ljust(E_BYTES, b"\xff"))
    e[544:548] = bytes.fromhex("40f21c02")  # copy 28 wrapper words
    e[WRAPPER_AT:WRAPPER_AT+112] = wrapper.ljust(112, b"\xff")
    e[callback_at:callback_at+len(controller)] = controller
    e_head = bytearray(e_header)
    struct.pack_into("<I", e_head, 16, E_BYTES)
    image = bytearray(source)
    free = entries(source)[-1].data - 44
    e_data = free - E_BYTES
    free = append(image, free, bytes(e), bytes(e_head))
    blank, mhead, offsets = manifest_record(stages=stages)
    manifest_data = free - len(blank)
    append(image, free, blank, mhead)
    return bytes(image), e_data, manifest_data, offsets


def prepare(output: Path, source: bytes, hook_data: bytes, hook_header: bytes,
            *, stages: int = 3, callback_at: int = CALLBACK_AT,
            compact_header_loop: bool = False):
    carrier_names = names_for(stages)
    provisional_source, e_data, manifest_data, manifest_offsets = seeded_source(
        output / "provisional", source, stages=stages, callback_at=callback_at)
    # Only the fixed carrier and journal geometry is needed to compile E.
    # Avoid compiling 43 stages against placeholder E bytes.
    free = entries(provisional_source)[-1].data - 44
    records, offsets = [], []
    for name in carrier_names:
        data, header, offset = carrier(name, b"\xff" * 3000)
        address = free - len(data)
        records.append((address, data + header))
        offsets.append(offset)
        free = address - 44
    blank_inner, blank_head = _build_record(b"\xff" * 32, 43)
    provisional_journal, _ = os_record(blank_inner, blank_head)
    journal_data = free - len(provisional_journal)
    c_source = controller_source(records, offsets, journal_data,
                                 manifest_data, manifest_offsets)
    c_file = output / "raw-home-controller.c"
    c_file.write_text(c_source, encoding="ascii")
    controller, _ = compile_payload(c_file, output / "controller-build")
    final_source, final_e, final_manifest, final_offsets = seeded_source(
        output / "final", source, controller=controller, stages=stages,
        callback_at=callback_at)
    if (final_e, final_manifest, final_offsets) != (e_data, manifest_data, manifest_offsets):
        raise RuntimeError("final E or manifest changed geometry")
    (flash, manifest, actual_journal, digest, targets,
     actual_records, actual_offsets, payloads) = fixture(
        output / "final-fixture", final_source, hook_data, hook_header,
        carrier_names, compact_header_loop=compact_header_loop)
    if (actual_journal, [(a, len(r)) for a, r in actual_records], actual_offsets) != (
            journal_data, [(a, len(r)) for a, r in records], offsets):
        raise RuntimeError("E/controller changed carrier or journal geometry")
    values = ("".join(hashlib.sha256(raw).hexdigest() for _, raw in actual_records),
              "".join(_token(digest, i).hex() for i in range(stages)),
              "".join(f"{len(p):04x}" for p in payloads), digest.hex())
    filled, filled_head, new_offsets = manifest_record(values, stages=stages)
    old_manifest, old_head, _ = manifest_record(stages=stages)
    if len(filled) != len(old_manifest) or filled_head != old_head or new_offsets != manifest_offsets:
        raise RuntimeError("filled COMBHS record changed geometry")
    result = bytearray(flash)
    result[16+manifest_data:16+manifest_data+len(filled)] = filled
    result = bytes(result)
    layout = scoped_layout(result, journal_data, carrier_names)
    validate_stages(result, hook_data, hook_header, layout, 256)
    rebuilt = build_stages(output / "filled-stages", result, hook_data,
                           hook_header, layout,
                           compact_header_loop=compact_header_loop)
    if binding(rebuilt, hook_data, hook_header)[0] != digest:
        raise RuntimeError("excluded manifest changed journal binding")
    return result, manifest, journal_data, digest, targets, actual_records, payloads, len(controller)


def boot_case(output: Path, label: str, image: bytes, cli: Path, bundle: Path) -> dict:
    flash = output / f"{label}.flash"
    state = output / f"{label}.state"
    screen = output / f"{label}.png"
    flash.write_bytes(image)
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "1200000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    resets = re.search(r"resets: (\d+) ", report)
    if not resets:
        raise RuntimeError(f"{label}: emulator did not report guest reset count")
    ram = read_ram(cli, bundle, flash, state,
                   {"source": (0x200a74f0, 2), "grid": (0x200e6508, 2),
                    "marker": (MARKER, 4)})
    return {"guest_resets": int(resets.group(1)),
            "home_source": ram["source"].hex(), "home_grid": ram["grid"].hex(),
            "marker": int.from_bytes(ram["marker"], "little"),
            "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()}


def load_fixture(previous: Path, hook_data: bytes, hook_header: bytes,
                 *, stages: int = 3):
    carrier_names = names_for(stages)
    seeded = (previous / "host-seeded-before-boot.flash").read_bytes()
    manifest = json.loads((previous / "final-fixture/installed-carrier-stages/manifest.json")
                          .read_text("utf-8"))
    digest, targets = binding(manifest, hook_data, hook_header)
    journal_data = next(r.data for r in entries(seeded) if r.name == "EVJOUR")
    if seeded[16+journal_data+INNER_AT+16:16+journal_data+INNER_AT+48] != digest:
        raise RuntimeError("saved fixture journal binding differs")
    carriers = [next(r for r in entries(seeded) if r.name == name)
                for name in carrier_names]
    records = [(r.data, seeded[16+r.data:16+r.header+44]) for r in carriers]
    manifest_item = next(r for r in entries(seeded) if r.name == MANIFEST_NAME)
    sizes_at = manifest_record(stages=stages)[2][2]
    sizes = seeded[16+manifest_item.data+sizes_at:
                   16+manifest_item.data+sizes_at+stages*4].decode("ascii")
    payloads = [b"\0" * int(sizes[i:i+4], 16) for i in range(0, stages*4, 4)]
    controller = (previous / "controller-build/payload.bin").read_bytes()
    return seeded, manifest, journal_data, digest, targets, records, payloads, len(controller)


def main(reuse_fixture: Path | None = None, *, stages: int = 3,
         callback_at: int | None = None, compact_header_loop: bool = False):
    names_for(stages)
    if callback_at is None:
        callback_at = CALLBACK_AT if stages <= 4 else 24000
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source differs")
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if (sha(hook_data), sha(hook_header)) != (HOOK_DATA_SHA256, HOOK_HEADER_SHA256):
        raise RuntimeError("pinned GCFIXC hook differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    label = {3: "three", 4: "four"}.get(stages, f"{stages:02d}")
    output = Path(tempfile.mkdtemp(prefix=f"first-home-raw-{label}-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    if reuse_fixture is None:
        parts = prepare(output, source, hook_data, hook_header, stages=stages,
                        callback_at=callback_at,
                        compact_header_loop=compact_header_loop)
    else:
        parts = load_fixture(reuse_fixture, hook_data, hook_header, stages=stages)
    seeded, manifest, journal_data, digest, targets, records, payloads, code_bytes = parts
    (output / "host-seeded-before-boot.flash").write_bytes(seeded)
    expected = bytearray(seeded)
    for index in range(stages):
        address, part = targets[index]
        expected[16+address:16+address+len(part)] = part
        slot = journal_data + INNER_AT + SLOTS_AT + index*8
        expected[16+slot:16+slot+8] = _token(digest, index)
    cases = {}
    progress_cases = (range(stages + 1) if stages <= 4 else
                      (0, 1, stages - 1, stages))
    cases_to_run = tuple((f"progress{i}", i) for i in progress_cases) + (
        ("torn1", 1), ("tampered-carrier", 0), ("tampered-last-carrier", 0),
        ("tampered-manifest", 0),
        ("duplicate-manifest", 0), ("tampered-journal", 0))
    for label, progress in cases_to_run:
        image = bytearray(seeded)
        for i in range(progress):
            address, part = targets[i]
            image[16+address:16+address+len(part)] = part
            slot = journal_data + INNER_AT + SLOTS_AT + i*8
            image[16+slot:16+slot+8] = _token(digest, i)
        if label == "torn1":
            address, part = targets[1]
            image[16+address:16+address+len(part)] = part
            slot = journal_data + INNER_AT + SLOTS_AT + 8
            image[16+slot:16+slot+4] = _token(digest, 1)[:4]
        if label == "tampered-carrier":
            image[16+records[0][0]+100] ^= 1
        if label == "tampered-last-carrier":
            image[16+records[-1][0]+100] ^= 1
        if label == "tampered-manifest":
            manifest_item = next(r for r in entries(image) if r.name == MANIFEST_NAME)
            hashes_at = manifest_record(stages=stages)[2][0]
            at = 16+manifest_item.data+hashes_at
            image[at] = ord("0") if image[at] != ord("0") else ord("1")
        if label == "duplicate-manifest":
            manifest_item = next(r for r in entries(image) if r.name == MANIFEST_NAME)
            data = image[16+manifest_item.data:16+manifest_item.header]
            header = image[16+manifest_item.header:16+manifest_item.header+44]
            free = entries(image)[-1].data - 44
            append(image, free, data, header)
        if label == "tampered-journal":
            image[16+journal_data+INNER_AT+SLOTS_AT+8] = 0
        before = bytes(image)
        case = boot_case(output, label, before, cli, bundle)
        after = (output / f"{label}.flash").read_bytes()
        if label == "duplicate-manifest":
            if (case["guest_resets"] < 1 or after[PERSISTENT] != before[PERSISTENT] or
                    after[SIGNED] != source[SIGNED]):
                raise RuntimeError("duplicate manifest OS reset loop changed persistent flash")
            cases[label] = {"result": "OS reset loop before callback; no Home result",
                            "guest_resets": case["guest_resets"],
                            "persistent_exact": True, "signed_exact": True,
                            "callback_refusal_unobserved": True}
            continue
        if case["guest_resets"] != 0 or after[SIGNED] != source[SIGNED]:
            raise RuntimeError(f"{label}: unexpected reset or signed-image delta")
        wanted = before if label.startswith("tampered") else bytes(expected)
        if after[PERSISTENT] != wanted[PERSISTENT]:
            raise RuntimeError(f"{label}: persistent bytes differ from exact expected stage/slot deltas")
        if case["home_source"] != "1100":
            raise RuntimeError(f"{label}: fallback Home did not return normally")
        if label.startswith("tampered"):
            if case["marker"] not in (91, 99):
                raise RuntimeError(f"{label}: first-Home callback did not refuse")
            completed = progress
        else:
            journal_header = next(r.header for r in entries(after) if r.name == "EVJOUR")
            progress_state, stage_state = action(inner(after, journal_data),
                model_header(after[16+journal_header:16+journal_header+44]),
                manifest, hook_data, hook_header, after)
            if (progress_state.completed, stage_state) != (stages, "erased") or case["marker"] != 85:
                raise RuntimeError(f"{label}: first-Home journal progress or callback differs")
            completed = progress_state.completed
        if label == "progress0":
            case["reset_ram"] = reset_ram(output, label, after, cli, bundle)
            if (not case["reset_ram"]["one_guest_reset"] or
                    case["reset_ram"]["home_source"] != "1100" or
                    (output / f"{label}.flash").read_bytes()[PERSISTENT] != after[PERSISTENT]):
                raise RuntimeError("post-progress OS Reset RAM did not retain exact Archive/Home")
        cases[label] = {"home_source": case["home_source"],
                        "guest_resets": case["guest_resets"],
                        "marker": case["marker"],
                        "persistent_exact": True,
                        "post_progress": completed,
                        "screen_sha256": case["screen_sha256"]}
        if label == "progress0":
            cases[label]["os_reset_ram"] = {
                "one_expected_reset": True,
                "home_source": case["reset_ram"]["home_source"],
                "persistent_exact": True}
    result = {"scope": f"host-seeded pre-GC first-Home raw {stages}-stage resume; emulator only",
              "output": str(output), "controller_bytes": code_bytes,
              "callback_at": callback_at,
              "compact_header_loop": compact_header_loop,
              "stage_bytes": [len(p) for p in payloads],
              "cases": cases, "terminal_magic_executed": False,
              "guest_installed": False, "hardware": False,
              "trust_gap": "COMBHS and carrier joint tamper is unauthenticated"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-fixture", type=Path)
    main(parser.parse_args().reuse_fixture)
