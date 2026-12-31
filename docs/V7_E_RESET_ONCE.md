# One-use Reset RAM marker on the GCFIXE follow-up guest

`tools/build_resident_reset_once.py` extends the guarded GCFIXC and EVCKPA
reset request with an archived `EVRST` Python comment. The comment contains
an ASCII `1` marker. After checking the full active GCFIXC, EVCKPA, and
EVRST records, the native request programs that byte to ASCII `0` through
the OS flash writer at `0x001038a9`. This clears one flash bit before the
deferred Reset RAM request at Thumb `0x00118725` with status `12`. EVRST stays
active, so GarbageCollect retains the consumed state.

On disposable emulator flash, `tools/validate_v7_e_reset_once_guest.py`
guest-transferred EVRST, then ran the generated native request. The successful
request changed exactly the one EVRST bit in signed and Archive storage and
caused one system reset. The original 13 user records and signed images were
unchanged. Replaying the request returned `NATIVE 49` without a reset or
flash write. A synthetic interruption after the marker write but before the
reset call also returned `NATIVE 49`. A damaged marker returned `NATIVE 50`.
The consumed marker survived OS GarbageCollect, and replay still returned
`NATIVE 49` after compaction. Evidence is under the validator's reported
`.build/v7-E-reset-once-*/` directory.

This establishes a **fail-closed one-use boundary in the guest**, not a
complete one-click installer. A real power loss during the four-byte flash
call was not simulated. If power is lost after consuming the marker but
before the deferred reset, a later request refuses; automatic recovery from
that gap is still needed. The OS still displays **RAM Cleared / PRESS ANY
KEY** after the reset, so Home requires a key. The original physical-order
GCFIXD completion remains host-constructed in this fixture, and the
GCFIXE installation still uses 44 host-driven guest stages. Nothing here
has been transferred to hardware.
