# Explicit-input v7 package

`tools/build_v7_portable_release.py` rebuilds the v7 source stages and 63-file
installer ZIP from an **explicit owner-supplied input manifest**. It does not
read the old v6 ZIP or wrapper files from fixed `.build` paths. It checks each
input's SHA-256 before making an output directory and refuses an existing
output directory. The output contains fresh v6/v7 source builds, the package
tree, and `evo-sdk-release-v7-portable.zip`.

The manifest is JSON with format `evo-v7-preserved-inputs-v1` and an `inputs`
object. Each row has `path` and `sha256`. Relative paths are resolved from the
manifest's own directory. Required names are `source`, `donor`, `v6_d`,
`v6_c`, `v6_zip`, `v6_wrapper_manifest`, `v6_EVSA`, `v6_EVSB`, `v6_EVSC`,
`v6_EVSD`, `v6_EVCKPA`, `v7_d`, and `v7_c`. The expected hashes are pinned in
the builder. `source` and `donor` are the owner-preserved Archive flash
fixtures; the v6/v7 images, ZIP, and wrappers are guest-derived intermediate
inputs. See [seed provenance](V7_REPRODUCIBILITY.md) for why the stock OS
bundle alone cannot supply the exact Archive bytes.

```powershell
python tools/build_v7_portable_release.py --write-template C:\path\to\preserved-inputs.json
# Fill each blank path with its local preserved file.
python tools/build_v7_portable_release.py --manifest C:\path\to\preserved-inputs.json --output .build\my-v7-build
```

`python tools/validate_v7_portable_release.py` exercised the builder with
disposable emulator fixtures. It moved the v6 ZIP and EVSA wrapper to new
input paths, then built into two independent output roots. Both ZIPs had
SHA-256 `8fda3bd47f57cc9bf82b98e64d95af83a942cd9fea48f05e70473b5225333951`.
All 63 payload files matched the earlier local v7 ZIP byte for byte; only the
package index differs because the portable index stores relative package
locations. A changed input declaration and a changed ZIP stage were refused.
The old default builder and package verifier still accepted the original
v7 ZIP SHA-256 `133ed6d6fb484e1e62044b1662f6b8a3ebac475a33e9c2d75e31342adc93a01f`.
Evidence: ignored `.build/v7-portable-check-f7kzikus/`.

For a **clean relocated source checkout** proof, supply the same manifest and
the authorized local OS bundle explicitly:

```powershell
python tools/validate_v7_clean_checkout.py --manifest C:\path\to\preserved-inputs.json --os-bundle C:\path\to\TI84Evo_Bundle_7.1.0.4421.84b2 --output .build\my-relocated-proof
```

The proof checks the OS bundle SHA-256
`86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96`,
copies tracked source at pinned commit `1e575814f06708eaac3faddf3fa75671c6a9bf4f`
into a separate checkout, places the bundle at the
source builder's expected local path, copies all 13 checked owner inputs to
a separate input directory, then builds the portable ZIP there. It restores
the exact v7-release icon provider from the tracked
`release-sources/archive_gc_icon_provider_v7.S`; later provider experiments
changed that shared source file. The release copy is pinned to SHA-256
`dc44962e3e9b152cf39f62dcc33e895f8d6cac680c436938e2b7e0a9f78f71ac`.
The 2026-12-30 relocated replay produced the same ZIP SHA-256 and refused a
wrong OS bundle before creating output. Evidence: ignored
`.build/v7-clean-checkout-test3-20261230/summary.json`.

The clean replay still requires the 13 owner-held fixtures. The OS bundle
cannot regenerate their Archive records or user data by itself. The bundle
and generated outputs stay outside Git. A clone needs that Git commit in its
history to replay this release.

This is an offline, layout-bound package build. The supplied flash images and
wrappers are local preserved inputs, not files shipped by this repository.
The command does not produce a new layout for a different calculator, invoke
Reset RAM, install a boot hook, or validate hardware. The 41 earlier writer
stages still lack a transferable boot-time resume path; see
[the stage gap](V7_BOOT_STAGE_GAP.md).
The existing physical `run_resident_v7_usb.py` controller pins the older ZIP
hash and does not accept this portable ZIP. Its package gate must be reviewed
separately before any calculator transfer; this command has no USB mode.

The [offline desktop-controller bridge](V7_PORTABLE_INSTALLER_BRIDGE.md) now
checks the portable ZIP and its saved-export backup through a fake preflight.
It does not enable physical transfer.
