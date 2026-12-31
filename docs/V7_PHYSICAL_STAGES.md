# V7 physical stage ledger

The last completed calculator boundary is `GDNEXT 87` after GD22. GD23
reported `NATIVE 42`, but its postflight screenshot failed over USB. Its
one-use claim and lock exist; no GD23 boundary has been established.
Do not replay GD23 or start GD24.
The separate read-only GD23 reconciliation attempt also stopped before its
first probe ran; its own claim and lock are preserved for manual review.
The later [owner-assisted readback](V7_GD23_OWNER_READBACK.md) reports
`GDNEXT 88` and `GDBLOCK 44`, with all 13 visible Archive exports matching
baseline. GD23 remains provisional because its automatic postflight failed
and the block result has no saved photo.

| Stage | Postflight | Result |
| --- | --- | --- |
| GD11 recovery | `GDNEXT 76` | [Physical recovery](V7_GD11_PHYSICAL_RESULT.md) |
| GD12 | `GDNEXT 77` | [Physical continuation](V7_GD12_PHYSICAL_RESULT.md) |
| GD13 | `GDNEXT 78` | [Physical continuation](V7_GD13_PHYSICAL_RESULT.md) |
| GD14 | `GDNEXT 79` | [Physical continuation](V7_GD14_PHYSICAL_RESULT.md) |
| GD15 | `GDNEXT 80` | [Physical continuation](V7_GD15_PHYSICAL_RESULT.md) |
| GD16 | `GDNEXT 81` | [Physical continuation](V7_GD16_PHYSICAL_RESULT.md) |
| GD17 | `GDNEXT 82` | [Physical continuation](V7_GD17_PHYSICAL_RESULT.md) |
| GD18 | `GDNEXT 83` | [Physical continuation](V7_GD18_PHYSICAL_RESULT.md) |
| GD19 | `GDNEXT 84` | [Physical continuation](V7_GD19_PHYSICAL_RESULT.md) |
| GD20 | `GDNEXT 85` | [Physical continuation](V7_GD20_PHYSICAL_RESULT.md) |
| GD21 | `GDNEXT 86` | [Physical continuation](V7_GD21_PHYSICAL_RESULT.md) |
| GD22 | `GDNEXT 87` | [Physical continuation](V7_GD22_PHYSICAL_RESULT.md) |

The [GD18](GD18_PHYSICAL_ENTRY.md), [GD19](GD19_PHYSICAL_ENTRY.md),
[GD20](GD20_PHYSICAL_ENTRY.md), [GD21](GD21_PHYSICAL_ENTRY.md), and
[GD22](GD22_PHYSICAL_ENTRY.md) entries are complete. The
[GD23 entry](GD23_PHYSICAL_ENTRY.md) is spent but ambiguous. Preserve its
claim, marker, lock, screenshots, and exports for read-only reconciliation.
