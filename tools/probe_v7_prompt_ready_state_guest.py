"""Compare guest RAM just before a queued Enter on cold boot and Reset RAM."""

from pathlib import Path
import json

from audit_launcher_registry import ROOT
from probe_systick_chain import connect
from trace_boot_validation import rsp_packet


OUTPUT = ROOT / ".build/prompt-guard-diff"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
WINDOWS = ((0x20000000, 0x20200000),)


def capture(label: str) -> dict[int, bytes]:
    process, sock = connect(CLI, BUNDLE, OUTPUT / f"{label}.flash",
                            OUTPUT / f"{label}-ready.state")
    try:
        with sock:
            result = {}
            for start, stop in WINDOWS:
                raw = bytearray()
                for address in range(start, stop, 256):
                    reply = rsp_packet(sock, f"m{address:x},100")
                    if len(reply) != 512:
                        raise RuntimeError(f"guest read at {address:#x}: {reply}")
                    raw.extend(bytes.fromhex(reply))
                result[start] = bytes(raw)
            rsp_packet(sock, "D")
        if process.wait(timeout=5):
            raise RuntimeError("guest GDB failed")
        return result
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> dict:
    captures = {label: capture(label) for label in
                ("cold", "prompt", "nohook-prompt", "cold-base")}
    for label, data in captures.items():
        (OUTPUT / f"{label}-ram.bin").write_bytes(data[0x20000000])
    cold, prompt = captures["cold"], captures["prompt"]
    differences = {}
    for start, _ in WINDOWS:
        a, b = cold[start], prompt[start]
        differences[f"{start:#x}"] = [
            {"address": f"{start + offset:#x}", "cold": f"{int.from_bytes(a[offset:offset+4], 'little'):#x}",
             "prompt": f"{int.from_bytes(b[offset:offset+4], 'little'):#x}"}
            for offset in range(0, len(a), 4) if a[offset:offset+4] != b[offset:offset+4]
        ]
    (OUTPUT / "ready-diff.json").write_text(json.dumps(differences, indent=2) + "\n")
    return {key: len(value) for key, value in differences.items()}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
