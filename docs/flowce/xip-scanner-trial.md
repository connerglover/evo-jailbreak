---
title: Guest-side FlowEVO Archive scanner trial
sidebar_position: 35
---

# Guest-side FlowEVO Archive scanner trial

This **emulator diagnostic** adds a small native installer to the
[relocated Archive execution trial](xip-relocation-trial.md). The installer
runs from a guest Python program, scans the calculator's Archive flash for
one exact FlowEVO image, and writes the discovered Thumb address into the
SmartPad callback record. The host-side probe still creates and transfers
the Archive module, but it does **not** pass the module's measured flash
address to this installer.

The generated scanner is **332 native bytes**, below the four KiB code budget
of the small Python execution route. It first checks four signature words,
then computes FNV-1a over the complete 2,018,748-byte image. It rejects no
match and multiple matches before changing SmartPad. The match check is for
accidental identity and corruption; FNV-1a is not a cryptographic signature.

## Reproduce in the emulator

Use the pinned OS 7.1.0.4421 bundle, Arm GNU Toolchain 14.2.1, Python, WSL,
and sibling `ti84evo-emu` checkout. From the repository root:

```powershell
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_upstream_ui.py --all
python demo/flowce/probe_pic_compile.py --scope all --jobs 4 --nontext-data
python demo/flowce/probe_pic_support.py --nontext-data
wsl --exec bash demo/flowce/build_pic_newlib_wsl.sh --nontext-data
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
$run='.build/flowce/giac-guest-<run-id>'
python demo/flowce/validate_pic_owned_data.py $run
python demo/flowce/probe_main_quit.py $run `
  --start-flash "$run/before-smartpad.flash" `
  --start-state "$run/main-direct-third.state"
python demo/flowce/probe_main_graph_quit.py $run
python demo/flowce/validate_xip_scanner.py $run
python demo/flowce/validate_xip_scanner_reinstall.py $run
Remove-Item Env:EVO_MAIN_XIP_SCAN_TRIAL
Remove-Item Env:EVO_MAIN_XIP_RELOC_TRIAL
Remove-Item Env:EVO_MAIN_PIC_OWNED_WORK_TRIAL
Remove-Item Env:EVO_MAIN_PIC_OWNED_DATA_TRIAL
Remove-Item Env:EVO_MAIN_PIC_TRIAL
```

The guest runner generates `xip_scan_hook.c` from the
[scanner source](../../demo/flowce/xip_scan_hook_template.c) and the built
image's size, first four words, and FNV-1a hash. `tools/build.py` compiles
it into `XIPSCAN.py`. The [independent scanner validator](../../demo/flowce/validate_xip_scanner.py)
checks those constants against the built image, reads the installed
callback pointer from the saved guest state, and requires the full main-loop,
relocation, console Quit, and graph Quit reports.
The [second-session validator](../../demo/flowce/validate_xip_scanner_reinstall.py)
replays Python, the installer, SmartPad, and Quit from the saved Home state.

## Observed result

The image was linked at `0x00ee2f60` and archived at `0x00e13210`. The
installer's generated C source contained no literal for that Archive
address. After running the installer through Python, the callback's code
pointer was `0x00e13211`, the discovered Thumb address. The native scanner
was 332 bytes, with image FNV-1a `0xae5f2e41`. The full FlowEVO emulator
interaction set, initialized RAM comparison, and console and graph Quit
paths passed with zero resets. The [committed validation record](../../demo/flowce/evidence/flowevo-xip-scanner.json)
contains hashes for the scanner and native image.

A second Python launch installed the same discovered callback pointer,
`0x00e13211`; SmartPad launched FlowEVO again. During that session the OS
handle count went `694 → 695`, then returned to `694` after native Quit.
Firmware release was traced, the original SmartPad callback was restored,
and no reset occurred. The [reinstall record](../../demo/flowce/evidence/flowevo-xip-scanner-reinstall.json)
preserves these checks.

## Evidence boundary and remaining work

The calculator has **not** received this 2 MB Archive image or the scanner.
The owner's 96,624-, 306,196-, and 330,888-byte bounded allocation tests
passed on OS 7.1.0.4421. This scanner-only diagnostic requests 306,204 bytes;
the subsequent [session-enabled image](xip-archive-session-trial.md) requests
330,888 bytes. These bounded callbacks do not prove that TI Connect Evo accepts
the large module, that Archive has enough free space on the physical device,
or that the OS handle remains stable during long sessions. The image still
has 30 placeholder platform services, four disabled Giac functions, and
firmware-specific SmartPad and display addresses. This two-session emulator
test does not establish hardware persistence, sleep recovery, or long-term
handle stability. It is not a 1:1 FlowEVO
release and should not yet be installed on hardware.
