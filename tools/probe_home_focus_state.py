"""Compare Home RAM while the fifth-row App tile is selected and after Up."""

from __future__ import annotations

from pathlib import Path
import json

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram


def main() -> None:
    base = ROOT / ".build/icon-provider-args-d9zwsozx"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    regions = {f"{address:08x}": (address, 1024)
               for address in range(0x200a7000, 0x200a9000, 1024)}
    regions.update({f"{address:08x}": (address, 1024)
                    for address in range(0x200e6000, 0x200e8000, 1024)})
    flash = base / "visual.flash"
    selected = read_ram(cli, bundle, flash, base / "visual-selected.state", regions)
    away = read_ram(cli, bundle, flash, base / "visual-up.state", regions)
    changes = []
    for name, (address, _) in regions.items():
        first, second = selected[name], away[name]
        for offset, (a, b) in enumerate(zip(first, second)):
            if a != b:
                changes.append((address + offset, a, b))
    near = [item for item in changes if item[0] in range(0x200a7400, 0x200a7600)
            or item[0] in range(0x200e6200, 0x200e6800)]
    result = {"changed_bytes": len(changes),
              "near": [[f"0x{address:08x}", a, b] for address, a, b in near]}
    (base / "focus-diff.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
