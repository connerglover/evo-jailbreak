"""Gate two full-size archived module imports with a native SHA-256 preflight.

Host-seeded OS 7.1 emulator control only. No stage guard or hardware is changed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import sha
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED


K256 = (
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
)

EXPECTED_SCREENS = {
    "valid": "b2336f5b44aeb7f94da98e35864be0a5d7c6e9f970c19077393b52832d0c9394",
    "mutated_first": "de83e8d5534ce83dcfa96af6b0a9b912ea81f7c1dfe3ceb564b9e58f1cf4bbc6",
    "mutated_second": "de83e8d5534ce83dcfa96af6b0a9b912ea81f7c1dfe3ceb564b9e58f1cf4bbc6",
}
EXPECTED_PAYLOAD_SHA256 = "1ded8cad4f1fc98a3e57095c6cbcfd9b0f86cda49ab6a5f7c96f591b2968e545"


def padded_record(name: str, printed: str, source_length: int) -> tuple[bytes, bytes]:
    prefix = f"print('{printed}')\n"
    if len(prefix) + 2 > source_length:
        raise ValueError("module source length too short")
    for extra in range(4):
        text = prefix + "#" * (source_length - len(prefix) - 1 + extra) + "\n"
        try:
            return encode(name, text.encode("ascii"))
        except RuntimeError:
            pass
    raise RuntimeError("full-size module did not align")


def sha_source(records: list[tuple[int, bytes]]) -> str:
    if len(K256) != 64 or len(records) != 2 or any(not 1 <= len(record) <= 65535 for _, record in records):
        raise RuntimeError("SHA preflight expects two bounded records")
    constants = [*K256]
    for address, record in records:
        digest = hashlib.sha256(record).digest()
        constants += [address, len(record)]
        constants += [int.from_bytes(digest[offset:offset + 4], "big") for offset in range(0, 32, 4)]
    words = "\\n".join("    .word " + ",".join(f"0x{x:08x}" for x in constants[offset:offset + 4])
                       for offset in range(0, len(constants), 4))
    body = r'''
#include <stdint.h>
#define ROR(x,n) (((x) >> (n)) | ((x) << (32-(n))))
__attribute__((used,section(".text"))) int evo_entry(void) {
    const uint32_t *table;
    __asm__ volatile("adr %0, 1f\n b 2f\n .align 2\n1:\n__TABLE__\n2:\n" : "=r"(table));
    const uint32_t *params = table + 64;
    for (uint32_t m=0; m<2; ++m) {
        const volatile uint8_t *input = (const volatile uint8_t *)params[m*10];
        uint32_t n = params[m*10+1];
        volatile uint32_t h[8];
        h[0]=0x6a09e667;h[1]=0xbb67ae85;h[2]=0x3c6ef372;h[3]=0xa54ff53a;
        h[4]=0x510e527f;h[5]=0x9b05688c;h[6]=0x1f83d9ab;h[7]=0x5be0cd19;
        uint32_t bit_length = n * 8;
        uint32_t total = (n + 9 + 63) & ~63u;
        for (uint32_t block=0; block<total; block+=64) {
            uint32_t w[64];
            for (uint32_t i=0; i<16; ++i) {
                uint32_t word=0;
                for (uint32_t j=0; j<4; ++j) {
                    uint32_t at=block+i*4+j;
                    uint32_t value=0;
                    if (at<n) value=input[at];
                    else if (at==n) value=128;
                    else if (at>=total-4) value=(bit_length >> ((total-1-at)*8)) & 255;
                    word=(word<<8)|value;
                }
                w[i]=word;
            }
            for (uint32_t i=16; i<64; ++i) {
                uint32_t x=w[i-15], y=w[i-2];
                uint32_t s0=ROR(x,7)^ROR(x,18)^(x>>3);
                uint32_t s1=ROR(y,17)^ROR(y,19)^(y>>10);
                w[i]=w[i-16]+s0+w[i-7]+s1;
            }
            uint32_t a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
            for (uint32_t i=0; i<64; ++i) {
                uint32_t s1=ROR(e,6)^ROR(e,11)^ROR(e,25);
                uint32_t choose=(e&f)^(~e&g);
                uint32_t t1=z+s1+choose+table[i]+w[i];
                uint32_t s0=ROR(a,2)^ROR(a,13)^ROR(a,22);
                uint32_t majority=(a&b)^(a&c)^(b&c);
                uint32_t t2=s0+majority;
                z=g; g=f; f=e; e=d+t1; d=c; c=b; b=a; a=t1+t2;
            }
            h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;
            h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=z;
        }
        for (uint32_t i=0; i<8; ++i) if (h[i]!=params[m*10+2+i]) return 91;
    }
    return 85;
}
'''
    return body.replace("__TABLE__", words)


def controller_source(payload: bytes) -> str:
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    marker = "    print('NATIVE', entry())"
    if loader.count(marker) != 1:
        raise RuntimeError("native loader layout differs")
    code = ("    result=entry()\n"
            "    if result==42:\n"
            "        print('PREFLIGHT',result)\n"
            "        import COMBA\n"
            "        import COMBB\n"
            "    else:\n"
            "        print('REFUSE',result)")
    return loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)).replace(marker, code)


def main() -> dict:
    base = SOURCE.read_bytes()
    if sha(base) != SOURCE_SHA256:
        raise RuntimeError("stock source flash differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-sha256-preflight-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    seeded = bytearray(base)
    free = entries(base)[-1].data - 44
    records = []
    for name, printed, size in (("COMBA", "IMPORTA", 12626), ("COMBB", "IMPORTB", 12820)):
        data, header = padded_record(name, printed, size)
        address = free - len(data)
        record = data + header
        if seeded[16+address:16+free+44] != b"\xff" * len(record):
            raise RuntimeError("module target occupied")
        seeded[16+address:16+free+44] = record
        records.append((address, record))
        free = address - 44
    source = output / "sha-preflight.c"
    source.write_text(sha_source(records), encoding="ascii")
    payload, _ = compile_payload(source, output / "sha-build")
    if len(payload) != 864 or hashlib.sha256(payload).hexdigest() != EXPECTED_PAYLOAD_SHA256:
        raise RuntimeError("SHA-256 preflight payload differs")
    program = output / "JCTRL.py"
    program.write_text(controller_source(payload), encoding="ascii")
    screens = {}
    for label in ("valid", "mutated_first", "mutated_second"):
        fixture = bytearray(seeded)
        if label != "valid":
            index = 0 if label == "mutated_first" else 1
            address, record = records[index]
            at = record.find(b"IMPORTA" if index==0 else b"IMPORTB")
            if at < 0:
                raise RuntimeError("module marker differs")
            fixture[16+address+at:16+address+at+7] = b"ALTERED"
        flash = output / f"{label}.flash"
        flash.write_bytes(fixture)
        state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "JCTRL", str(state))
        if flash.read_bytes()[PERSISTENT] != fixture[PERSISTENT]:
            raise RuntimeError(f"{label}: transfer changed persistent flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "900000000", "--screenshot", str(screen))
        actual = flash.read_bytes()
        if ("resets: 0 " not in report or actual[PERSISTENT] != fixture[PERSISTENT] or
                actual[SIGNED] != base[SIGNED]):
            raise RuntimeError(f"{label}: preflight reset or changed flash")
        screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
        if screen_sha != EXPECTED_SCREENS[label]:
            raise RuntimeError(f"{label}: SHA-256 preflight screen differs")
        screens[label] = screen_sha
    result = {"scope": "two full-size module SHA-256 preflight; emulator only",
              "output": str(output), "payload_bytes": len(payload),
              "program_bytes": program.stat().st_size, "guest_resets": 0,
              "persistent_unchanged": True,
              "records": [{"address": address, "length": len(record),
                           "sha256": hashlib.sha256(record).hexdigest()}
                          for address, record in records],
              "screens": screens}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
