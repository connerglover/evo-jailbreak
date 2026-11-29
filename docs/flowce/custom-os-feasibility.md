---
title: Custom OS feasibility
sidebar_position: 27
---

# Can FlowEVO ship as a custom OS?

A custom OS can be built and injected into the **emulator** for development.
That does not establish an installation path for the TI-84 Evo on the desk.
The emulator starts with a supplied image already placed in flash; it does
not have to obtain that image from the calculator's USB updater. TI's
[official TI Connect Evo guide](https://education.ti.com/en/product-resources/eguides/eguide-84-evo/evo-connect-user-guide)
describes OS update and reinstall through its connected service, but does
not document an unsigned custom-OS package route.

**Why an image is enough for the emulator:** the host can place arbitrary
bytes into its virtual flash before starting the CPU. This is equivalent to
having a flash programmer, not to submitting an OS package to a running
calculator. A public key can verify a signed image; creating a signature
accepted under that key requires the corresponding private key or a flaw in
the verification path. The emulator's synthetic update tests use a test key
that is trusted only by their synthetic active image. They supply no TI
signing key or hardware installation route.

The Rust emulator is the machine hosting the **guest ARM firmware**; it is
not the calculator's OS. Direct bundle loading skips the physical acquisition
and earliest bootloader steps, but the supplied guest BSP still validates
the OS image before entering it. A fresh disposable-flash check reached Home
with the stock bundle and **Install OS & Apps** after a one-byte OS change or
a separate one-byte SmartPad change. That observation specifically refutes
the idea that accepting a host-provided image implies an unsigned OS or app
will run through the guest's boot path. It does not prove that the physical
device has exactly the same early checks.

## Distinct paths and their checks

| Path | Evidence | Present conclusion |
| --- | --- | --- |
| Put custom bytes directly in emulator flash | `Machine::from_bundle` places the supplied bundle before CPU startup; `Machine::from_nv` trusts the active secure image after bounds/vector checks. The sibling emulator's `persisted_boot_preserves_updated_code_and_uses_its_header` test boots synthetic code returning 42. | Useful for developing an OS in the emulator; this bypasses the early physical bootloader path and proves no hardware installation method. |
| Install a secure update through the modeled secondary slot | The sibling emulator's `activate_pending` checks SHA-256, RSA-3072 PSS, a key hash matched against a public key in the active secure image, and a nondecreasing security counter. Signed synthetic updates activate; altered hashes/signatures are rejected in targeted tests. | A candidate needs a valid signature under a trusted key in this modeled path. No key capable of signing a hardware-accepted TI update has been identified. The emulator models the completed swap, not every hardware bootloader step. |
| Change the installed OS or SmartPad image | In a fresh [disposable flash replay](../../demo/flowce/evidence/flowevo-custom-os-boundary.json), stock flash reached Home. A one-byte change to either the OS image or SmartPad image reached **Install OS & Apps**. | The supplied guest boot path rejects those changed images. This is a cold-boot flash-copy test, not a modified USB update or a physical calculator test. |
| Run FlowEVO as archived native code | Small SmartPad-hook probes ran on physical OS 7.1.0.4421; the earlier direct-mode full image reached its splash, but the first key cleared RAM. The archived code survives a loading-screen boot, while the RAM hook does not. | The repaired callback build passes the first-key transition in the emulator. It still needs a physical test and manual reattachment after a cold boot. |

The supplied firmware's nonsecure BSP also runs an OS-image validation
service. The local firmware trace in the sibling emulator's
`docs/hardware/boot-flow.md` identifies SHA-256, RSA-3072, security-counter,
product-ID, and auxiliary-header checks before OS image 1 starts. That is
evidence from executed guest firmware. The separate Rust secondary-slot
update check is an emulator model of a completed secure update; it should
not be mistaken for a proof of every physical BL2 or ROM step.

There are therefore two separate barriers for a replacement OS: delivering
its bytes to device flash and passing the device's boot checks. Altering the
running OS in RAM through the existing native-code path may support a
temporary launcher or shell, but the observed loading-screen boot restores
the original launcher slot. No persistent firmware patch has been shown on
hardware. These boundaries leave room to research an update flaw or a more
durable native hook; they do not establish one from direct emulator loading.

The [launcher and boot investigation](launcher-persistence-investigation.md)
records the firmware app table, the SmartPad slot copy on boot, and the
changed-image comparison. The sibling emulator's `docs/hardware/boot-flow.md`
records the supplied firmware's OS-image validation trace and the limits of
its own secure-update model. Its source paths are
`crates/evo-core/src/machine.rs` and `crates/evo-core/src/boot.rs`.

## Reproduce the checked boundaries

From this repository's root:

```powershell
python demo/flowce/validate_app_install_boundary.py
cargo test -p evo-core --manifest-path ../ti84evo-emu/Cargo.toml `
  boot::tests::invalid_hash_signature_counter_and_vectors_leave_original_untouched
cargo test -p evo-core --manifest-path ../ti84evo-emu/Cargo.toml `
  boot::tests::signed_permanent_update_activates_once_and_runs_new_code
cargo test -p evo-core --manifest-path ../ti84evo-emu/Cargo.toml `
  --test nv_boot persisted_boot_preserves_updated_code_and_uses_its_header -- --exact
```

All four checks passed in the current workspace. The first test copies a
provisioned emulator flash image and changes only its disposable copies.
The three Rust tests use synthetic images and keys; they test the emulator
model, not TI's physical root of trust. No custom image was sent to the
owner's calculator.

## Decision for this port

An installable custom OS remains **unproven**. It would require a package
accepted by the device's verification chain, a demonstrated flaw in that
chain, or a physical flash-access method that also satisfies or bypasses
boot verification. The existing emulator's direct image injection is not
evidence for any of those routes.
Likewise, modifying the running OS in RAM would not by itself make the
change survive a loading-screen boot.

FlowEVO development can continue in the emulator without claiming a
hardware custom-OS installer. The owner reported `42` then a conditional
`95` from a [callback lifetime probe](hardware-callback-lifetime-probe.md)
using one retained 32 KiB allocation. The repaired
[full-image callback kit](hardware-callback-full-image-trial.md) passes its
first-key transition and later UI replays in the emulator, but has not run
on the calculator. Its physical first-key result is the immediate gate.
