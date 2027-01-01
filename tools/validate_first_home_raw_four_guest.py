"""Host-seeded emulator control for four raw combined stages on first Home.

This expands the three-stage proof to stage index 3. It is not a calculator
installer or a signed carrier format.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from validate_first_home_raw_three_guest import main


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-fixture", type=Path)
    main(parser.parse_args().reuse_fixture, stages=4)
