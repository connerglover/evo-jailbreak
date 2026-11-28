---
title: FlowEVO parity matrix
sidebar_position: 2
---

# FlowEVO parity matrix

This matrix targets the published standard FlowCE v2.4 steps release and Evo
OS 7.1.0.4421. `Reference` states what has actually been measured in the
upstream host build or documented in pinned source; it does **not** imply the
published CE UI was run locally. `Evo` states what this repository's guest
emulator demonstrated. Blank full-app cells are work for later phases.
Owner-reported physical results for the graph, runtime, service, workflow,
and theme slices are recorded [separately](hardware-results-2026-11-26.md).

| ID | Feature / comparison case | Reference available now | Evo observation / gap | Planned phase |
| --- | --- | --- | --- | --- |
| M01 | `1+1` exact result | Giac host: `2` | Native Giac returned `2`; the direct-keypad diagnostic also ran upstream `main1()` and displayed `1+1 → 2`. Full app parity remains open. | 3 passed, 5 pending |
| M02 | `factor(x^2-1)` | Giac host: `(x-1)*(x+1)` | Native Giac diagnostic returned exact match; full UI absent | 3 passed, 5 pending |
| M03 | `diff(x^3,x)` | Giac host: `3*x^2`; one Power rule step captured | Native Giac diagnostic returned `3*x^2`. A separate [upstream guest steps run](steps-diagnostic.md) evaluated `diff(ans(),X)` for `X²` to `2X` and displayed its Power rule. The exact `x³` steps case and broader UI parity remain open. | 3 passed, 5 and 6 pending |
| M04 | `integrate(x,x)` | Giac host: `x^2/2` | Native Giac diagnostic returned `x^2/2`. A separate [guest main-loop run](steps-diagnostic.md) evaluated `∫X² dX` to `X³/3+C` and opened its Power-rule steps. The exact `integrate(x,x)` UI case and broader parity remain open. | 3 passed, 5 pending |
| M05 | `integrate(1/(x+1),x)` | Giac host: `ln(abs(x+1))` | Native Giac diagnostic returned exact match; full UI absent | 3 passed, 5 pending |
| M06 | `partfrac(1/(x^2-1))` | Giac host: `1/2/(x-1)-1/2/(x+1)` | Native Giac diagnostic returned exact match; full UI absent | 3 passed, 5 pending |
| M07 | `solve(x^2=2,x)` | Giac host: `list[-sqrt(2), sqrt(2)]` | Native Giac diagnostic returned exact match; full UI absent | 3 passed, 5 pending |
| M08 | `normal((x^2-1)/(x-1))` | Giac host: `x+1` | Native Giac diagnostic returned exact match; full UI absent | 3 passed, 5 pending |
| M09 | `sin(pi/2)` | Giac host: `1` | Native Giac diagnostic returned exact match; full UI absent | 3 passed, 5 pending |
| E01 | Key/token translation | Upstream `tiinput` host suite: 266 cases pass, 20k random lines | Phase 4 checked 46 ordinary Evo tokens; Phase 5 checked expression entry/editing, and Phase 6 MODE theme cycling. The later [modifier replay](xip-key-modifier-trial.md) checked 2nd, alpha, lock and case state in guest RAM. Full CE mapping and physical direct-poll behavior remain open. | 4, 5 |
| E02 | 2D math editing | Upstream `mathedit` host suite: 227 cases pass, 200k fuzz steps | Pinned `me_key()` creates `(1)/(2)` from calculator keys and `mi_move()` moves its caret in the guest. The full editor, selection and templates remain open. | 5 |
| E03 | Math layout and cursor | Upstream `mathinput` host suite: 31/32 cases pass; 2/800 checks fail in spacing | Pinned `mathinput.cc` and `ui_math.cc` drew stacked `1/2` in the guest; full cursor/editor behavior remains absent. Reference failure tracked. | 5 |
| U01 | App launch from home grid | Source has CE app startup; CE UI not run in this baseline | SmartPad tile opens native demo in guest | 2, 5 |
| U02 | Standard FlowCE start screen | Source implements `focus.cc` / `main.cc`; CE screen not captured | Diagnostic `main1()` renders the branded start screen; callback-driven mode loses its hook after a key, while direct-keypad mode continues in the emulator. | 5 |
| U03 | Expression entry and exact/decimal answer | Source in `focus_edit.cc`, `answer.cc`; CE screen not captured | Direct-keypad `main1()` diagnostic accepted `1+1`, `2+3`, `(2+3)*2`, and `X^(2)+1`; displayed `2`, `5`, `10`, and `X^2+1`; and retained all expressions and answers in upstream console RAM. The tested key subset works; broader 2D editing, decimal line, and full integration remain open. | 5 |
| U04 | Step-by-step view | Steps-enabled source profile; host Power rule step captured | The [main-loop guest diagnostic](steps-diagnostic.md) traced original `focus_steps()` Thumb instructions, rendered Power-rule steps for `d/dX X²` and `∫X² dX`, navigated Right to each answer panel, and returned to the calculation. Other methods, alternatives, cancellation and CE visual comparison remain open. | 6 |
| U05 | F-key menus, catalog, search | Present in source; no CE key route captured | Direct-keypad `main1()` opened the upstream algebra popover through F1, selected Factor, inserted `factor(Ans)`, and evaluated it to `10`. Other F-keys, catalog, search, and full menu behavior remain open. | 5, 6 |
| U06 | Themes, font and status bar | All nine themes and `ui_tr12` face pinned in source; CE screens not captured | Phase 6 carries all 24 slots per theme. The newer [main-loop Archive trial](xip-archive-theme-trial.md) used the original F5 More → Themes UI, saved two theme choices, restored the latest after fresh emulator boot, and fell back after CRC damage. Full palette ramps, CE visual comparison, settings, and other screens remain open. | 4, 6 |
| S01 | Statistics and linear fit | Pinned steps build includes `WITH_STATS`; CE screen not captured | The [guest statistics trial](xip-statistics-trial.md) entered x/L1 values 1–4 through the original data editor and displayed mean/median 2.5, quartiles 1.5/3.5, and a box plot. With y/L2 values 3,5,7,9, the original fit screen displayed y=2x+1 and r²=1. Host calculations match; other fits, CE visual parity, and hardware remain open. | 5, 6 |
| S02 | Normal and binomial probability | Pinned `focus_stats.cc`/`prob_math.h` implement distributions; CE screen not captured | The [guest probability trial](xip-probability-trial.md) displayed normal interval 0.6827, inverse 0.95 quantile 1.645, and binomial 2–5 area 0.6123 through original UI. Independent host calculations match to displayed precision. Other distributions, intervals/tests, CE visual parity, and hardware remain open. | 5, 6 |
| G01 | FlowCE `mix16` color blend | Original `src/ui_gfx.c` function pinned | Original function's ARM instructions traced in guest | 0 done |
| G02 | Parabola, cubic, absolute-value demo | These curves are **new Evo demonstration code**, not reference FlowCE graph cases | Native graph/cursor screens change with keys | 0 done |
| G03 | Actual function graph and pan/zoom/trace | `focus_graph.cc` in source; CE screen/key behavior not captured | The answer-row Graph action reached upstream `focus_graph_input()` and drew `X^2+1` in the guest. A short held Right press moved `vx0` by `0.5643`; `+` zoom changed width `20` to `17.6`; F1 Trace and Right moved `tx` from `0` to `0.0627`; F2 opened the upstream Zoom menu. CE visual/speed comparison, other functions, and physical TRACE key route remain open; TRACE reset the emulator from the answer screen in one trial. | 6 |
| G04 | Parametric, polar, conics, slope fields | Source graph features; CE outputs not captured | Absent | 6 |
| G05 | Graph table, tangent, areas, key points | Source graph features; CE outputs not captured | F4 in the upstream graph reached `focus_table()` and showed values for `X^2+1` in the guest. Table navigation, tangent, areas, and key points remain open. | 6 |
| F01 | History, variables, and session restore | Pinned `file.cc` format; CE file state not captured | The [OS-owned Archive trial](xip-archive-session-trial.md) restored default `session.xw` through the guest scanner after fresh boot. The [named-file trial](xip-archive-named-trial.md) saved and reopened two `.xw` names. The [statistics persistence trial](xip-statistics-persistence-trial.md) saved L1/L2 data through normal Quit, visibly restored both lists after fresh emulator boot, and recomputed y=2x+1 from them. Interrupted writes, storage pressure, other variable types, and hardware remain open. | 4, 5 |
| F02 | Lists, matrices and variables | Source file/variable adapter; CE files not captured | Absent | 4, 6 |
| F03 | Corrupt/missing file handling | No CE reference case captured | The [default session](xip-archive-session-trial.md), [theme](xip-archive-theme-trial.md), and [named session](xip-archive-named-trial.md) Archive trials recovered an older CRC-valid slot after deliberate corruption in copied emulator flash. Interrupted writes, total loss of both slots, user-visible errors, CE behavior, and hardware remain open. | 4, 7 |
| F04 | Run downloaded script | The published steps profile retains `Run script (→)` and excludes the editor; CE screen/result not captured | The [script trial](xip-archive-script-trial.md) sent a text `2+3` script through guest USB, listed `SAMPLE.py` through the original File menu, read the native Archive record, and displayed `5` from upstream FlowCE/Giac. Physical transfer, wider syntax, errors, and storage pressure remain open. | 4, 5, 7 |
| L01 | Normal quit restores launcher | CE app cleanup is in source; CE quit not observed | SmartPad slot restored after `NATIVE 95` in the smaller shell. The [OS-owned Archive trial](xip-archive-session-trial.md) returned from upstream `main1()` through lowercase `kill`, restored usual SmartPad, and returned the category 0 OS handle count to baseline with firmware release traced. The later [theme trial](xip-archive-theme-trial.md) preserved both theme records through Quit. Memory pressure and hardware remain unverified. | 2, 7 |
| L02 | Reopen after standby | No CE/Evo reference captured | Owner reported Phase 6 hook and NIGHT theme retained after short off/on; no fresh-boot save claim. | 4, 7 |
| L03 | Reload after longer loading-screen boot | Owner reported SmartPad hijack and NIGHT theme gone after a loading-screen boot; `EV2CODE` and `EV2DATA` remained listed in Archive; Phase 6 reinstall showed `NATIVE 42`, PAPER/empty editor, `NATIVE 95`, and usual SmartPad | Phase 7 emulator fresh boot kept Phase 6 Archive carriers. The later large-image diagnostic reinstalled through the guest scanner and restored both an upstream session and saved theme from Archive after fresh emulator boots. Large-image physical reinstall and persistence remain unverified. | 4, 7 |
| L04 | ON cancellation and memory pressure | Source has cancellation path; no controlled CE case captured | Phase 5 scaffold displayed ON CANCEL on hardware. Bounded OS allocator probes up to [330,980 bytes](hardware-owned-arena-331k-probe.md) passed on hardware; Giac cancellation, long-session memory pressure, and the full image remain untested there. | 3, 4, 7 |

The exact math inputs and host outputs are kept in the tab-separated
[comparison corpus](../../demo/flowce/phase0_math.tsv). Later runs should add
columns or linked evidence for CE UI and Evo results without silently
changing the frozen host output. A 1:1 claim requires resolving every row
against the pinned release or documenting an Evo-specific difference.
