"""Emulator regression for four first-Home stages with opt-in compact header checks."""

from validate_first_home_raw_three_guest import main


if __name__ == "__main__":
    main(stages=4, compact_header_loop=True)
