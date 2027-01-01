# Raw first-Home carrier capacity checkpoint

These are disposable OS 7.1.0.4421 emulator controls. No calculator installer
was built or transferred.

`python tools/probe_first_home_raw_capacity.py` compiles controller variants
for 3, 4, 8, 16, 26, and 41 Archive carriers. Forty-one distinct carrier
names and a 3,564-byte COMBHS consistency record fit the host format. The
41-carrier controller is 6,764 bytes: too large for the legacy 4,768-byte
callback slot at E offset 28,000, but within the 8,768 bytes available if the
callback starts at offset 24,000. The earlier offset has **not** passed a
41-stage guest boot. The 32 KiB E record size is unchanged.

`python tools/probe_first_home_raw_stage_size.py` builds all 43 guarded stage
sources against 41 host-seeded carrier headers and compiles combined stage 0.
With the original unrolled header checks that payload was 5,056 bytes. The
opt-in shared FNV table checks the same 67 complete 44-byte headers and
reduces it to 2,460 bytes, within the previously validated 4,096-byte stage
scratch and 16,500-character Python carrier. The probe's flash is explicitly
**NON-BOOTABLE**: E's first-Home callback bytes are erased. Its `summary.json`
and `NON_BOOTABLE_DO_NOT_RUN.txt` prevent using it as boot evidence.

The opt-in loop was run through the existing four-stage emulator lifecycle
with `python tools/validate_first_home_raw_compact_four_guest.py`. Stages 0–3
advanced exact journal progress from fresh, resumed, and torn states; signed
images were unchanged, with zero unexpected resets. The completed case also
survived OS Reset RAM. Evidence:
`.build/first-home-raw-four-9x_1b201/summary.json`. The legacy builder's five
tests passed. The compact loop leaves the default unrolled builder path alone.

A separate exploratory 67-record fixture of **small** ordinary Python files
cold-booted to Home with zero resets. Its USB transfer of a compact-loop test
program returned `Remote("BZ")` before native execution. That result does not
establish an OS boot-count limit, nor does it test a late header in the compact
loop. A 41-carrier guest trial still needs an executable controller, a way to
load or host-seed the test program, and exact stage/journal checks. The
COMBHS manifest is unsigned, and stage addresses remain bound to pre-GC
Archive positions.
