---
title: Direct Evo OS matrix import
sidebar_position: 50
---

# Direct Evo OS matrix import

FlowEVO can now read an **archived Evo OS matrix** directly from the guest's
Archive through the original FlowCE File → Import Matrix menu. This is an
opt-in OS 7.1.0.4421 emulator trial. It does not need the earlier host-side
`EVM1` conversion for the checked integer and packed-decimal records.

The reader in [`phase3_main_os_matrix.c`](../../demo/flowce/phase3_main_os_matrix.c)
finds the OS matrix's Archive metadata rather than hard-coding an address.
It validates the name token A–J, dimensions, token length, row delimiters,
cell values and the zero tail of one byte per cell observed in the guest
samples. The OS stores both rows and cells in reverse
display order, so the bridge reverses them when `get_timatrix()` asks for
individual elements. If no supported OS record exists, the older private
`EVM1` carrier remains available. An OS record takes priority when both are
present. This is a read-only bridge: editing a FlowEVO matrix does not write
it back to the Evo OS variable.

## Emulator evidence

The guest USB service created the source OS matrices on fresh emulator flash.
The native FlowEVO image was then sent as an archived module, launched via
the guest Python scanner and SmartPad, and driven through the original File
menu. The [Matrix A result](../../demo/flowce/evidence/flowevo-native-os-matrix-a.json)
records one successful native dimension lookup and four element reads;
private `FEVN` matrix reads remained at zero. The editor contained
`[[1,2],[3,4]]=>a`, Giac evaluated the matrix, and a fresh boot reimported
the OS record. The image stayed byte-identical and twelve guest stages
reported zero resets.

![Direct Matrix A import and result](evidence/flowevo-native-os-matrix-a.png)

The same path also imported the guest OS's packed-decimal `1.5` matrix as
`3/2` and imported Matrix B as `[[1,2],[3,4]]=>b`. Their replay records are
[decimal](../../demo/flowce/evidence/flowevo-native-os-matrix-decimal.json)
and [Matrix B](../../demo/flowce/evidence/flowevo-native-os-matrix-b.json).
The [replacement replay](../../demo/flowce/evidence/flowevo-native-os-matrix-replacement.json)
kept an older `1..4` Matrix A record in Archive, transferred a newer all-zero
Matrix A through guest USB, and imported the newer value before and after a
fresh boot. This checks record ordering in that observed layout; deletion
semantics remain unknown.

The [shape probe](../../demo/flowce/evidence/flowevo-os-matrix-shapes.json)
found a zero tail of exactly one byte per cell after the OS's counted 16-bit
tokens in the checked samples. The native reader and host converter validate
that count, including odd data lengths. The original File menu imported [1×1](../../demo/flowce/evidence/flowevo-native-os-matrix-one-one.json),
[2×3](../../demo/flowce/evidence/flowevo-native-os-matrix-two-three.json),
[3×1](../../demo/flowce/evidence/flowevo-native-os-matrix-three-one.json), and
[4×4](../../demo/flowce/evidence/flowevo-native-os-matrix-four-four.json), and
[10×10](../../demo/flowce/evidence/flowevo-native-os-matrix-ten-ten.json)
OS-created matrices. Giac evaluated each, a fresh boot reimported each, the
native dimension/element counters matched its shape, and twelve guest stages
per case reported zero resets. The XIP image was unchanged during each run.

![FlowEVO 4×4 OS matrix result](evidence/flowevo-native-os-matrix-four-four.png)
![FlowEVO 10×10 OS matrix result](evidence/flowevo-native-os-matrix-ten-ten.png)

The guest created separate 2×2 OS matrices under the remaining File menu
names. The replay used the Evo's alpha-key position for each letter, then
checked the native Archive read, original import prompt, Giac history, a fresh
boot reimport, and zero resets in twelve guest stages per name:

| Menu name | Replay | Giac evaluation after import |
| --- | --- | --- |
| C | [record](../../demo/flowce/evidence/flowevo-native-os-matrix-C.json) | Matrix |
| D | [record](../../demo/flowce/evidence/flowevo-native-os-matrix-D.json) | Matrix |
| E | [record](../../demo/flowce/evidence/flowevo-native-os-matrix-E.json) | `undef` |
| F | [record](../../demo/flowce/evidence/flowevo-native-os-matrix-F.json) | Matrix |
| G | [record](../../demo/flowce/evidence/flowevo-native-os-matrix-G.json) | Matrix |
| H | [record](../../demo/flowce/evidence/flowevo-native-os-matrix-H.json) | Matrix |
| I | [record](../../demo/flowce/evidence/flowevo-native-os-matrix-I.json) | Matrix |

For E, the File menu inserted `[[1,2],[3,4]]=>e` after four successful
native element reads, but Giac evaluated it as `undef`. The pinned FlowCE
menu itself appends the lowercase target letter. The [pinned host comparison](../../demo/flowce/evidence/flowevo-matrix-e-host.json)
now confirms that the same `=>e` expression returns `undef` in the source's
Giac build, while `=>E` succeeds and retains the matrix. This is source-host
parity for the menu's spelling, not an Evo conversion failure. A CE hardware
screen capture is still needed for device-level parity. The OS matrix was
retained and reimported after fresh boot.

![FlowEVO Matrix I import and result](evidence/flowevo-native-os-matrix-I.png)

Signed values also crossed the native path. The [negative integer replay](../../demo/flowce/evidence/flowevo-native-os-matrix-negative.json)
imported `-1`; the [negative decimal replay](../../demo/flowce/evidence/flowevo-native-os-matrix-negative-decimal.json)
imported `-1.5` as `-3/2`, evaluated it, and reimported it after a fresh boot.
The [positive decimal control](../../demo/flowce/evidence/flowevo-native-os-matrix-decimal.json)
still imports `1.5` as `3/2` on the same rebuilt image. The pinned CE
`dfc2s()` reads the sign from CE's `real_t` byte layout; the Evo ARM overlay
uses binary64. Its ARM-only bridge now rationalizes the absolute value and
restores the sign. The upstream source remains pinned and unchanged. No CE
screen comparison or physical test has established display parity.
The [eight-case core math replay](../../demo/flowce/evidence/flowevo-native-matrix-sign-core-math.json)
also passed on that rebuilt image, including normal Quit and OS allocation
release. See the [number-format porting guide](../porting/real-number-bridge.md)
for the format boundary.

![FlowEVO negative decimal matrix result](evidence/flowevo-native-os-matrix-negative-decimal.png)
These results are emulator and supplied-firmware evidence, **not a physical
calculator test**. The separate full-image first-key RAM clear on hardware
remains unresolved.

## Reproduce

From the repository root, with the supplied OS bundle, sibling emulator,
ARM toolchain, MPY compiler, Python dependencies and Rust build used by the
[XIP scanner trial](xip-scanner-trial.md):

```powershell
python demo/flowce/validate_os_matrix_a.py
python demo/flowce/probe_matrix_tokens.py negative decimal negative-decimal
python demo/flowce/probe_matrix_names.py
python demo/flowce/probe_matrix_shapes.py
python demo/flowce/validate_matrix_e_reference.py

$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_RTC_SET_TRIAL='1'
$env:EVO_MAIN_OS_MATRIX_TRIAL='1'
Remove-Item Env:EVO_MAIN_IRQ13_MASK_TRIAL -ErrorAction SilentlyContinue
python demo/flowce/probe_phase3_guest.py --main-direct

$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-a-one-four.cbor `
  --native-os-flash .build/flowce/matrix-a-validation/one-four.flash
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-a-decimal.cbor `
  --native-os-flash .build/flowce/matrix-token-probe/decimal.flash
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-a-negative-decimal.cbor `
  --native-os-flash .build/flowce/matrix-token-probe/negative-decimal.flash
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-a-negative.cbor `
  --native-os-flash .build/flowce/matrix-token-probe/negative.flash
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-B.cbor `
  --native-os-flash .build/flowce/matrix-name-probe/matrix-B.flash
foreach ($shape in @('one-one','two-three','three-one','four-four','ten-ten')) {
  python demo/flowce/validate_xip_matrix_import.py $run `
    --evo-resource "demo/flowce/evidence/flowevo-os-matrix-a-shape-$shape.cbor" `
    --native-os-flash ".build/flowce/native-matrix-shapes/$shape.flash"
}

foreach ($matrixName in 'C','D','E','F','G','H','I') {
  python demo/flowce/validate_xip_matrix_import.py $run `
    --evo-resource ".build/flowce/matrix-name-probe/matrix-$matrixName.cbor" `
    --native-os-flash ".build/flowce/matrix-name-probe/matrix-$matrixName.flash"
}

$replace='.build/flowce/native-matrix-update'
New-Item -ItemType Directory -Force $replace | Out-Null
Copy-Item .build/flowce/matrix-a-validation/one-four.flash "$replace/update.flash"
Set-Content "$replace/zeros.csv" @('0,0','0,0') -Encoding ascii
target/release/probe_matrix_a.exe `
  info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2 `
  "$replace/update.flash" "$replace/zeros.csv" `
  "$replace/update.state" "$replace/update.cbor"
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-a-zeros.cbor `
  --native-os-flash "$replace/update.flash" `
  --older-evo-resource demo/flowce/evidence/flowevo-os-matrix-a-one-four.cbor

python demo/flowce/validate_pic_owned_data.py $run
python demo/flowce/validate_xip_core_math_parity.py $run
```

The validator checks the source OS bytes, XIP image alignment after transfer,
native read counters, editor text, Giac history, reviewed result pixels where
available, fresh-boot import, unchanged image bytes and zero guest resets.
Run `python demo/flowce/validate_xip_matrix_import.py $run` separately to
check the private `EVM1` fallback.

The current parser accepts only the observed OS 7.1.0.4421 integer and
packed-decimal forms, 1–99 rows and columns, and the tested Archive metadata
shape. Guest samples cover 1×1 through 10×10, including two rectangular cases;
larger shapes and other numeric types need guest samples. Archive deletion and
compaction semantics have not been established. The pinned FlowCE File menu
offers A–I even though the parser recognizes J. The E assignment behavior
has a pinned host reference, but not a CE hardware screen. A hardware
first-key fix and physical import test are required before this can be
presented as a usable calculator feature.
