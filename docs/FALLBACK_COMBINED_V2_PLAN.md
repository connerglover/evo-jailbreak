# Distinct fallback and combined hook layout

`tools/plan_fallback_combined_v2.py` made a host-only layout from the pinned
pre-journal OS 7.1.0.4421 flash. The plan places the distinct `GCFIXE` fallback
first, an `EVJRNL2` record below it, and the replacement `GCFIXC` below the
journal. Its saved result is
`.build/fallback-combined-v2-plan-2idhyswl/summary.json`.

| Record | Data VMA | Header VMA | Data bytes |
| --- | ---: | ---: | ---: |
| `GCFIXE` | 16413288 | 16425576 | 12288 |
| `EVJOUR` | 16412180 | 16413244 | 1064 |
| replacement `GCFIXC` | 16398056 | 16412136 | 14080 |

The records are adjacent without overlap. The v2 journal binding covers 43
newly generated stages at these addresses; its two-pass digest and generated
stage programs were stable after journal finalization. The measured guards
cover every byte of the fallback payload and all other immutable Archive
records. The signed image is unchanged.

The image and manifest are **host-prepared**. This result does not show a
guest-installed fallback or hook, a working boot handoff, or hardware behavior.
The prior full-v2 trial remains separate and unchanged.

## Guest setup checkpoint

`tools/validate_fallback_combined_v2_setup_guest.py` started a fresh disposable
copy of the pinned pre-journal flash. It transferred and ran all 13 guarded
fallback stages in the emulator guest, then appended and finalized the v2
journal with guest programs. Every stage was checked against its exact Archive
span. The resulting persistent image matched the host plan byte-for-byte, and
the signed image was unchanged. Its evidence is in
`.build/fallback-combined-v2-setup-s7rss7vo/summary.json`.

This checkpoint ends before any replacement `GCFIXC` stage runs. The host plan
and guest setup are separate evidence; neither establishes terminal recovery.
