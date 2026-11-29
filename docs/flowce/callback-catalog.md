---
title: Catalog search in the callback build
sidebar_position: 44
---

# Catalog search in the callback build

The original FlowCE Catalog now opens through the TI-84 Evo's 2nd+0 key
sequence in the full callback image. This is an emulator result for OS
7.1.0.4421; the full image has not run on physical hardware.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_catalog.py <evidence_dir>
```

The guest OS delivered completed token `0xe03d` for 2nd+0. The callback
adapter previously counted it as unmapped, leaving the editor on screen.
The adapter now maps it to FlowCE's `KEY_CTRL_CATALOG`. The replay opens
Commands, types `sin` using the guest Alpha keys, inserts `sin( )`, then
evaluates `sin(0)` with native Giac. The two native history rows are
`sin(0)` and `0`; the adapter counts zero unmapped inputs. The search screen
matches the earlier direct-keypad reference below the changing OS status
bar. Normal Quit releases the OS allocation and restores usual SmartPad;
all guest stages report zero resets.

![Catalog search for sin](evidence/flowevo-callback-catalog-search.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-catalog.json)
records the image hash, completed key token, screen hash, history, and
cleanup result.

## Limits

Only one Catalog query and command are checked. The guest token is an
emulator observation and has not been confirmed on the calculator. Other
Catalog filters, entries, editor insertion contexts, CE visual parity, and
physical behavior remain unverified.
