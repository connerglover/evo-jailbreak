# Data blocks after GD12

`tools/run_v7_after_gd12_offline.py` is a stage-indexed continuation for
packaged GD13–GD47 data blocks. Its physical flag is **false**, and it has no
port or writer CLI. It processes one index at a time and requires the exact
reviewed certificate from the preceding block. The chain starts at the
physical GD12 boundary, SHA-256
`55f3d4a94f7dcae6860443856be7d5e40f5f809afd9dbf7e689674a04782be39`.
The independently audited physical GD13 boundary is now pinned for GD14 at
`59173ac4f2808a02d4030e7a6234ecb5f3f058e142fb97dd263ed30890febb5a`.
The independently audited physical GD14 boundary is pinned for GD15 at
`a5d3c08000d9f6de121eb123e76a09de32bfbb2f95419f39405fcd75c213a78c`.
The independently audited physical GD15 boundary is pinned for GD16 at
`cd4268223f3f59ee26b818340c7aee547481f0ca474c8d56c7d71f7f26477785`.
The independently audited physical GD16 boundary is pinned for GD17 at
`fd44dabe18895cfa9f013b8e4a02a656434a5551156d4db60530c3cec3d1a8e7`.
The independently audited physical GD17 boundary is pinned for GD18 at
`5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570`.
The independently audited physical GD18 boundary is pinned for GD19 at
`9d15eab31f4cbaf48ea7bf14a3a6b986cb96bc5e84bcc49508aac2f6b63d211b`.
The independently audited physical GD19 boundary is pinned for GD20 at
`362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a`.
The independently audited physical GD20 boundary is pinned for GD21 at
`077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7`.
The independently audited physical GD21 boundary is pinned for GD22 at
`d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85`.
The independently audited physical GD22 boundary is pinned for GD23 at
`9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6`.
GD24 refuses until the GD23 certificate is separately reviewed and pinned.
Later blocks follow the same rule; this does not
authorize a chain of unattended writes.

For each index, the runner reads the v7 manifest, verifies the packaged
writer, and independently regenerates the matching `GDBKnn` probe from
the pinned GCFIXD data. The probe must already exist in its own `.build`
directory; for GD13, generate it with
`python tools/build_resident_v7_block_probe.py 13 .build/v7-next-block-probe-13-offline`.
GD13's probe SHA-256 is
`06c0c3e4fa2d0396f282289c86301f8fb0eef60b1e8f4f74b97dfeb802608735`;
its writer SHA-256 is
`ec564f2b39a2117f3a6330aafe3e1d6e65ab93085291bc86007a436c9c348d5d`.
GD14's source-derived probe SHA-256 is
`3e9f6ccc51e2f4994323d56059cd168b32dd3c68dddb8f932e44018737777eb3`.
GD15's source-derived probe SHA-256 is
`d9eac008ee2ebc1204d6414f2f14b4517e253c8973f22c311c3a7e91616be357`.
GD16's source-derived probe SHA-256 is
`0596d27c536b2d9406e491902e2e71a3610429066567450157e8d98586de59e1`;
its packaged writer SHA-256 is
`87a2af266fea37ba53629b5d130606a8f07584cab84037781f5790ce64c5db7d`.
GD17's source-derived probe SHA-256 is
`297f6cf58d3caf43c14d87b344520b6bb3d1067bf9adab3874453756eed5de7e`;
its packaged writer SHA-256 is
`111642a28444df61c273326acc07640808378b3f0c6a1a4543691d84b7783e28`.
GD18's source-derived probe SHA-256 is
`8b01eb5322014a197d9f975e6164389551e462f6feaa86ad7050e861ec3e28c5`;
its packaged writer SHA-256 is
`97adb39a34583a7e050ee4ade9720bab924a2cc3f2e98331976b48f79264a227`.
GD19's source-derived probe SHA-256 is
`09e004cdb7c5835ed6613f4b04d0613f78a8dc4f265a3e73749b431f3d3b17cc`;
its packaged writer SHA-256 is
`017e53b9579bbf8443587b39fabeaf1ef367ea3b04fee1c499cdfc8e9e5a0e00`.
GD20's source-derived probe SHA-256 is
`0bfd797ae8009774222b5b7f2e3272cd2337b83dfef6fb4ef9ac88ab6202fd72`;
its packaged writer SHA-256 is
`cebf5ac3d22d68bd1f5ba1b388008994dea9d6104316dc8febec85c4dcd1119c`.
GD21's source-derived probe SHA-256 is
`85f34b0c9312007d54c6e04dde3311722ae6821188867df9d793f16a7cb88cee`;
its packaged writer SHA-256 is
`bd5d5033186172784a2e63520e68f98202b5340d9389058aea19b6b3a5d310a8`.
GD22's source-derived probe SHA-256 is
`d7b9403babb06ef9a630dedef7233ddf64eab8c916a9a1ef04403fcaf3e3aa67`;
its packaged writer SHA-256 is
`0b8db92b8a37c1e22fd307853e29ee71ff903b7448bc0006230e2f57ca4ecbb3`.
GD23's source-derived probe SHA-256 is
`de13d7c13e13b9f6c3cae13f6f2b161ff506d3443802f2f060f112a62ce9df12`;
its packaged writer SHA-256 is
`8ae3767a7255c2ae8af9f2b5d72e526da3ff2fb709797ae96845d79ed17a955c`.

The offline runner requires the same device identity and package as its
predecessor, a 13-export Archive check, fresh `GDNEXT (index + 64)` and
`GDBKnn 42` screens with matching transfer/run/capture events, RAM cleanup,
and another 13-export and identity check. It creates a separate one-use
marker and claim with exclusive creation and flushing **before** calling
the writer. An ambiguous result leaves the claim and output directory in
place. A completed stage needs `NATIVE 42`, `GDNEXT (index + 65)`, final
13-export and parent checks, and a distinct boundary certificate. A new
stage may use that certificate only after its hash is separately pinned.

`python tools/validate_v7_after_gd12_offline.py` ran the concrete adapter
against disposable post-GD12 guest flash. GD13 returned `GDNEXT 77`,
`GDBK13 42`, `NATIVE 42`, and `GDNEXT 78`. Exactly the GD13 256-byte target
changed; the signed region and physical GD12/GD11 evidence were unchanged.
Fake controls refused wrong status, block, backup count, changed backup,
identity, stale probe, output replay, and an unreviewed next-stage parent. A simulated
ambiguous writer kept the GD13 claim and produced no completion certificate.
The guest models device info, the 13-export check, and RAM deletion; it
does not establish physical serial timing or hardware GD13 behavior.

`python tools/validate_v7_gd14_after_gd13_offline.py` checked the full
GD12→GD13 parent chain, then ran GD14 through the same concrete guest adapter.
It returned `GDNEXT 78`, `GDBK14 42`, `NATIVE 42`, and `GDNEXT 79`.
Exactly the GD14 256-byte block changed; the signed region and physical
GD13/GD12/GD11 evidence were unchanged. Fake controls refused a wrong GD13
pin, wrong preflight or backup, stale probe, wrong identity, and output
replay. An ambiguous writer kept its one-use claim. GD15 refused without a
new reviewed GD14 certificate pin. These are disposable emulator results;
the GD14 calculator boundary was audited separately.

`python tools/validate_v7_gd15_after_gd14_offline.py` checked the complete
GD12→GD13→GD14 parent chain, then ran GD15 through the concrete guest
adapter. It returned `GDNEXT 79`, `GDBK15 42`, `NATIVE 42`, and `GDNEXT 80`.
Exactly the GD15 256-byte block changed; the signed region and physical
predecessor evidence were unchanged. Wrong GD14 pin, status, block, backup,
identity, stale probe, and replay controls refused. An ambiguous writer
kept its claim. GD16 refused without a new reviewed GD15 certificate pin.
This is disposable emulator evidence; the GD15 calculator boundary was
audited separately.

`python tools/validate_v7_gd16_after_gd15_offline.py` checked the full
GD12→GD13→GD14→GD15 parent chain, then ran GD16 through the same concrete
guest adapter. It returned `GDNEXT 80`, `GDBK16 42`, `NATIVE 42`, and
`GDNEXT 81`. Exactly the GD16 256-byte block changed; the signed region
and physical predecessor evidence were unchanged. Wrong GD15 pin, status,
block, backup, identity, stale probe, and replay controls refused. An
ambiguous writer kept its claim. GD17 refused without a reviewed GD16
certificate pin. The GD16 calculator boundary was audited separately.

`python tools/validate_v7_gd17_after_gd16_offline.py` checked the full
GD12→GD16 parent chain and ran GD17 in a disposable guest. It returned
`GDNEXT 81`, `GDBK17 42`, `NATIVE 42`, and `GDNEXT 82`. Exactly the GD17
256-byte target changed; the signed region and physical predecessor
evidence were unchanged. Wrong parent, preflight, backup, identity, stale,
replay, and ambiguous-writer controls passed. The ambiguous case retained
its claim. GD18 refused until the GD17 certificate was separately reviewed
and pinned. GD17 calculator execution was independently audited later.

`python tools/validate_v7_gd18_after_gd17_offline.py` checked the full
GD12→GD17 physical certificate chain and ran GD18 in a disposable guest.
It returned `GDNEXT 82`, `GDBK18 42`, `NATIVE 42`, and `GDNEXT 83`.
Exactly the GD18 256-byte block changed; the signed region and physical
predecessor evidence stayed unchanged. Wrong parent, status, block, backup,
identity, stale, replay, and ambiguous-writer controls passed. The ambiguous
case retained its one-use claim. GD19 refused until the GD18 certificate
was separately reviewed and pinned. GD18 calculator execution was audited
separately afterward.

`python tools/validate_v7_gd19_after_gd18_offline.py` checked the full
GD12→GD18 physical certificate chain and ran GD19 in a disposable guest.
It returned `GDNEXT 83`, `GDBK19 42`, `NATIVE 42`, and `GDNEXT 84`.
Exactly the GD19 256-byte block changed; the signed region and physical
predecessor evidence stayed unchanged. Wrong parent, status, block, backup,
identity, stale, replay, and ambiguous-writer controls passed. The ambiguous
case retained its one-use claim. GD20 refused until the GD19 certificate
was separately reviewed and pinned. GD19 calculator execution was audited
separately afterward.

`python tools/validate_v7_gd20_after_gd19_offline.py` checked the full
GD12→GD19 physical certificate chain and ran GD20 in a disposable guest.
It returned `GDNEXT 84`, `GDBK20 42`, `NATIVE 42`, and `GDNEXT 85`.
Exactly the GD20 256-byte block changed; the signed region and physical
predecessor evidence stayed unchanged. Wrong parent, status, block, backup,
identity, stale, replay, and ambiguous-writer controls passed. The ambiguous
case retained its one-use claim. GD21 refused until the GD20 certificate
was separately reviewed and pinned. GD20 calculator execution was audited
separately afterward.

`python tools/validate_v7_gd21_after_gd20_offline.py` checked the full
GD12→GD20 physical certificate chain and ran GD21 in a disposable guest.
It returned `GDNEXT 85`, `GDBK21 42`, `NATIVE 42`, and `GDNEXT 86`.
Exactly the GD21 256-byte block changed; the signed region and physical
predecessor evidence stayed unchanged. Wrong parent, status, block, backup,
identity, stale, replay, and ambiguous-writer controls passed. The ambiguous
case retained its one-use claim. GD22 refused until the GD21 certificate
was separately reviewed and pinned. GD21 calculator execution was audited
separately afterward.

`python tools/validate_v7_gd22_after_gd21_offline.py` checked the full
GD12→GD21 physical certificate chain and ran GD22 in a disposable guest.
It returned `GDNEXT 86`, `GDBK22 42`, `NATIVE 42`, and `GDNEXT 87`.
Exactly the GD22 256-byte block changed; the signed region and physical
predecessor evidence stayed unchanged. Wrong parent, status, block, backup,
identity, stale, replay, and ambiguous-writer controls passed. The ambiguous
case retained its one-use claim. GD23 refused until the GD22 certificate
was separately reviewed and pinned. GD22 calculator execution was audited
separately afterward.

`python tools/validate_v7_gd23_after_gd22_offline.py` checked the full
GD12→GD22 physical certificate chain and ran GD23 in a disposable guest.
It returned `GDNEXT 87`, `GDBK23 42`, `NATIVE 42`, and `GDNEXT 88`.
Within the persistent Archive region, only GD23's 256-byte target changed;
the signed region and physical predecessor evidence stayed unchanged. The
whole guest flash also had 717 changes outside that region, starting at
offset 589845. Their cause is not established here, so the result does not
claim a target-only whole-flash diff. Wrong parent, status, block, backup,
identity, stale, replay, and ambiguous-writer controls passed. The ambiguous
case retained its one-use claim. GD24 refused without a separately reviewed
GD23 certificate. This does not establish physical GD23 behavior.

## Batch feasibility

A **disposable emulator-only** batch can avoid source edits between GD23
and GD47: derive each stage/probe from the pinned package manifest, create
its own one-use output, validate the new claim, marker, screen OCR/hashes,
event order, package/device identity, and fresh-at-write timing, then pass
that exact certificate hash to the next stage in an append-only batch
manifest. Check each flash delta and signed region before advancing. Stop
on the first absent or ambiguous boundary. The current reviewed-parent map
deliberately requires a separately audited hash for each **physical** stage;
the emulator batch must use a separate explicit guest path and cannot
silently populate that physical map.

Before any physical stage, review the new generic controller and its fixed
parent pin, independently recheck current Archive exports and the read-only
status/block probes, and define an explicit one-use USB entry and ambiguity
reconciliation path. Do not use this offline command on COM4.
