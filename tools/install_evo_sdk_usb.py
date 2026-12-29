"""Resume the GCFIXD stage install, then transfer the GCFIXC bundle over USB.

Default mode verifies local packages only. --install can write calculator
Archive and stops on any uncertain USB result. Reset RAM validation remains a
separate OS action after the final read-only GCFIXC postflight.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

from run_resident_bundle_usb import (ORDER, PACKAGE as BUNDLE_PACKAGE,
                                     archive_names, check_package, transfer)
from run_resident_distinct_usb import (CONTROL, PACKAGE as STAGE_PACKAGE,
                                       Usb, install, load_package)


def run_install(usb: Usb, stages: dict[int, dict], order: list[int],
                bundle_manifest: dict, client: object,
                bundle_package: Path = BUNDLE_PACKAGE) -> None:
    existing = archive_names(usb).intersection(ORDER)
    usb.record({"event": "initial_bundle_names", "names": sorted(existing)})
    if not existing:
        install(usb, stages, order, None)
    transfer(usb, bundle_manifest, client, bundle_package)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=os.environ.get("EVO_USB_SERIAL", "COM4"))
    parser.add_argument("--stages", type=Path, default=STAGE_PACKAGE)
    parser.add_argument("--bundle", type=Path, default=BUNDLE_PACKAGE)
    parser.add_argument("--install", action="store_true",
                        help="write guarded stages and archived bundle to calculator")
    args = parser.parse_args()
    stage_manifest, stages, order = load_package(args.stages)
    bundle_manifest, client = check_package(args.bundle)
    if (bundle_manifest["source_hook_data_sha256"] !=
            stage_manifest["target_data_sha256"] or
            bundle_manifest["source_hook_header_sha256"] !=
            stage_manifest["target_header_sha256"]):
        parser.error("selected stage and bundle packages target different GCFIXD records")
    if not args.install:
        print(json.dumps({"mode": "offline verification",
                          "stage_count": len(order),
                          "bundle_order": bundle_manifest["transfer_order"],
                          "source_hook": stage_manifest["source_record_fnv"]},
                         indent=2))
        return
    journal = Path(tempfile.mkdtemp(prefix="evo-sdk-install-", dir=CONTROL))
    usb = Usb(args.port, journal, args.stages.resolve())
    print(f"Hardware journal: {journal}", flush=True)
    run_install(usb, stages, order, bundle_manifest, client, args.bundle.resolve())
    print("GCFIXC postflight passed; OS Reset RAM check remains", flush=True)


if __name__ == "__main__":
    main()
