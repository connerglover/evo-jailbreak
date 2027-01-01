# First Home scratch control

Run `python tools/validate_first_home_scratch_guest.py`. This control uses a
copied OS 7.1.0.4421 flash image in the emulator. It does not produce a
calculator installer or run any flash-writing stage.

The host prepares a valid Archive Python carrier containing a harmless 2,996
byte Thumb function. It also prepares a 6 KiB GCBOOT record based on the
existing first-Home hook. The only hook change is an eight-byte call to a
180-byte decoder in that record's new extension, after the EVOP runner copy
and before Home. The decoder checks the carrier's hex bytes and FNV value,
copies them to `0x20173000`, executes the function, and stores its return value
in RAM. This oversized record is a disposable fixture, not a shipped hook.

The passing run at `.build/first-home-scratch-8vp17jxn/summary.json` found:

- The baseline first-Home scratch span of 4 KiB was entirely zero.
- The altered first Home returned normally with zero guest resets. RAM held
  the full decoded function, unchanged trailing scratch bytes, and return
  marker `85`. The EVOP runner had also been copied to its separate RAM slot.
- A transferred EVOP color program opened with the expected screen. Its
  executable body, excluding the 32-byte package header, replaced the
  harmless bytes at `0x20173000`; `Y=` returned to Home.
- First Home and EVOP execution left persistent flash unchanged after their
  respective transfer boundaries. Signed images were unchanged throughout.

This is a point-in-time RAM snapshot, not a watchpoint over every CPU access.
It establishes that this fixture can use the scratch span on first Home and
that a later EVOP launch recopies its executable image. It does not prove
that the span is free during every OS phase, across a live RAM reset, or on
physical hardware. A production loader also needs its normal SHA-256 record
authentication and unique active-name checks before executing Archive code.
