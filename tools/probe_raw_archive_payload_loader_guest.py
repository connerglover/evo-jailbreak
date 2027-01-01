"""Check a small native loader for two stage-sized raw Archive payloads.

This disposable emulator control executes harmless Thumb functions only. It
does not install a hook, alter stage guards, or write persistent flash.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_archive_sha256_preflight_guest import sha_source
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import sha
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED


PAYLOAD_MARKER = b"PAYLOAD = b'"
EXPECTED_NATIVE_SHA256 = "e0097026770c49ad256e3a07b3e886c4d85334569c3b63a2b14040e9efd8b3e3"
EXPECTED_SCREENS = {
    "valid": "b8aa18ee17c09e0bfda7a62286d8b3f1a2a712647dfd3822961baf95f9063a58",
    "mutated_first": "e342dc7a7aac4d9ef1dbfed04e04fcc13ce883e4b28a3dc0618e15b3299030c7",
    "mutated_second": "e342dc7a7aac4d9ef1dbfed04e04fcc13ce883e4b28a3dc0618e15b3299030c7",
}


def harmless_payload(output: Path, value: int) -> bytes:
    source = output / f"return-{value}.S"
    source.write_text(
        ".syntax unified\n.thumb\n.section .text,\"ax\",%progbits\n"
        ".global evo_entry\n.type evo_entry,%function\n.thumb_func\n"
        f"evo_entry:\n    movs r0,#{value * 2 + 1}\n    bx lr\n"
        "    .space 2992,0xff\n", encoding="ascii")
    payload, _ = compile_payload(source, output / f"build-{value}")
    if not 2992 <= len(payload) <= 3008 or len(payload) % 4:
        raise RuntimeError("harmless stage-size payload changed")
    return payload


def carrier(name: str, payload: bytes) -> tuple[bytes, bytes, int]:
    literal = bytes_literal(payload).encode("ascii")
    for padding in range(4):
        source = b"# Raw Archive loader control\n" + PAYLOAD_MARKER + literal[2:-1] + b"'\n" + b"#" * padding + b"\n"
        try:
            data, header = encode(name, source)
            offset = data.find(PAYLOAD_MARKER) + len(PAYLOAD_MARKER)
            if offset < len(PAYLOAD_MARKER) or data[offset:offset + 2] != b"\\x":
                raise RuntimeError("raw carrier payload marker changed")
            return data, header, offset
        except RuntimeError:
            pass
    raise RuntimeError("raw carrier did not align")


def loader_source(records: list[tuple[int, bytes]], offsets: list[int], sizes: list[int]) -> str:
    if len(records) != 2 or len(offsets) != 2 or len(sizes) != 2:
        raise RuntimeError("two raw carriers required")
    source = sha_source(records)
    marker = "    const uint32_t *params = table + 64;\n"
    if source.count(marker) != 1:
        raise RuntimeError("SHA source layout differs")
    chain = r'''
    /* Refuse aliases and a broken Archive chain before hashing either body. */
    uint32_t cursor=0x00ffffd4u, found0=0u, found1=0u, free_at=0u;
    for (uint32_t n=0u; n<128u; ++n) {
        const volatile uint32_t *header=(const volatile uint32_t *)cursor;
        if (header[0]==0xffffffffu) { free_at=cursor; break; }
        uint32_t length=header[4], padded=(length+3u)&~3u;
        if (header[0]!=0x23455432u || !length ||
            cursor<0x0068002cu || padded>cursor-0x0068002cu) return 91;
        if (header[3]==17u && *(const volatile uint8_t *)(cursor+4u)==255u) {
            if (header[7]==0xe80fe802u && header[8]==0x0000e80cu &&
                    header[9]==0u && header[10]==0u) ++found0;
            if (header[7]==0xe80fe802u && header[8]==0x0000e80du &&
                    header[9]==0u && header[10]==0u) ++found1;
        }
        cursor-=padded+44u;
    }
    if (!free_at || found0!=1u || found1!=1u) return 91;
'''
    # COMBA/COMBB token words are checked against the actual encoded header
    # below, rather than relying on the illustrative constants above.
    words = [tuple(int.from_bytes(record[len(record)-44+at:len(record)-44+at+4], "little")
                   for at in (28, 32, 36, 40)) for _, record in records]
    for index, row in enumerate(words):
        token = " && ".join(f"header[{7+i}]==0x{value:08x}u" for i, value in enumerate(row))
        chain = chain.replace(
            ("header[7]==0xe80fe802u && header[8]==0x0000e80cu &&\n"
             "                    header[9]==0u && header[10]==0u") if index == 0 else
            ("header[7]==0xe80fe802u && header[8]==0x0000e80du &&\n"
             "                    header[9]==0u && header[10]==0u"), token)
    if "header[7]==0xe80fe802u" in chain:
        raise RuntimeError("carrier identity substitutions differ")
    source = source.replace(marker, marker + chain)
    tail = "    return 85;\n}\n"
    if source.count(tail) != 1:
        raise RuntimeError("SHA source tail differs")
    execute = f'''
    /* A fixed executable scratch is used only in this emulator trial. */
    volatile uint8_t *code=(volatile uint8_t *)0x20173000u;
    for (uint32_t m=0u; m<2u; ++m) {{
        uint32_t at=m==0u ? {offsets[0]}u : {offsets[1]}u;
        uint32_t count=m==0u ? {sizes[0]}u : {sizes[1]}u;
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
        if (result!=(m==0u ? 85u : 87u)) return 99;
    }}
    return 85;
}}
'''
    return source.replace(tail, execute)


def main() -> dict:
    base = SOURCE.read_bytes()
    if sha(base) != SOURCE_SHA256:
        raise RuntimeError("pinned stock flash differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="raw-archive-loader-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    seeded = bytearray(base)
    free = entries(base)[-1].data - 44
    records: list[tuple[int, bytes]] = []
    offsets: list[int] = []
    sizes: list[int] = []
    for name, value in (("COMBA", 42), ("COMBB", 43)):
        payload = harmless_payload(output, value)
        data, header, offset = carrier(name, payload)
        address = free - len(data)
        record = data + header
        if seeded[16 + address:16 + free + 44] != b"\xff" * len(record):
            raise RuntimeError("raw Archive carrier target occupied")
        seeded[16 + address:16 + free + 44] = record
        records.append((address, record))
        offsets.append(offset)
        sizes.append(len(payload))
        free = address - 44
    native = output / "raw-loader.c"
    native.write_text(loader_source(records, offsets, sizes), encoding="ascii")
    payload, _ = compile_payload(native, output / "loader-build")
    if len(payload) != 1212 or hashlib.sha256(payload).hexdigest() != EXPECTED_NATIVE_SHA256:
        raise RuntimeError("pinned raw loader differs")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    program = output / "RAWLOAD.py"
    program.write_text(loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)), encoding="ascii")
    cases = {}
    for label in ("valid", "mutated_first", "mutated_second", "shadow_first"):
        fixture = bytearray(seeded)
        if label.startswith("mutated"):
            index = 0 if label == "mutated_first" else 1
            address, record = records[index]
            at = offsets[index] + 3
            fixture[16 + address + at] = ord("0") if fixture[16 + address + at] != ord("0") else ord("1")
        if label == "shadow_first":
            data, header, _ = carrier("COMBA", harmless_payload(output, 42))
            address = free - len(data)
            if fixture[16 + address:16 + free + 44] != b"\xff" * (len(data) + 44):
                raise RuntimeError("shadow target occupied")
            fixture[16 + address:16 + free + 44] = data + header
        flash = output / f"{label}.flash"
        flash.write_bytes(fixture)
        if label == "shadow_first":
            # The OS USB receive path itself refuses this host-seeded active
            # duplicate before the RAM program can be installed. This is a
            # transport refusal, not evidence of native scan behavior.
            result = subprocess.run((str(sender), str(bundle), str(flash),
                                     str(program), "RAWLOAD", str(output / "shadow-sent.state")),
                                    capture_output=True, text=True)
            (output / "shadow-send.txt").write_text(result.stdout + result.stderr)
            if result.returncode == 0 or 'Remote("BZ")' not in result.stdout + result.stderr:
                raise RuntimeError("shadow transport refusal differs")
            if flash.read_bytes()[PERSISTENT] != fixture[PERSISTENT]:
                raise RuntimeError("shadow transport refusal wrote persistent flash")
            cases[label] = "transport_refused_BZ; native scan not exercised"
            continue
        state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "RAWLOAD", str(state))
        if flash.read_bytes()[PERSISTENT] != fixture[PERSISTENT]:
            raise RuntimeError(f"{label}: transfer wrote persistent flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "900000000",
                     "--screenshot", str(screen))
        actual = flash.read_bytes()
        if "resets: 0 " not in report or actual[PERSISTENT] != fixture[PERSISTENT] or actual[SIGNED] != base[SIGNED]:
            raise RuntimeError(f"{label}: reset or persistent write")
        screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
        if screen_sha != EXPECTED_SCREENS[label]:
            raise RuntimeError(f"{label}: raw loader screen differs")
        cases[label] = screen_sha
    result = {"scope": "raw stage-size Archive payload decoder; harmless functions; emulator only",
              "output": str(output), "payload_bytes": len(payload),
              "program_bytes": program.stat().st_size, "cases": cases,
              "persistent_unchanged": True, "guest_resets": 0}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
