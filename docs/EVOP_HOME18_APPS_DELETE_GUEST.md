# Two-tile Apps-list lifecycle: emulator checkpoint

`python tools/validate_evop_home18_apps_delete_guest.py` copies the pinned
two-tile guest flash and exercises the OS Apps list. The two Home descriptors
launch different archived EVOP carriers, but both use native launcher index 0.
No calculator or sibling emulator source tree is changed.

The pinned run at `.build/evop-home18-apps-delete-auboy7oo/summary.json` passed:

| Step | Observation |
| --- | --- |
| Before deletion | Both Home tiles launched their distinct carriers; Apps list showed one `EvoColor` identity. |
| Apps-list Delete | OS displayed `DELETE EvoColor?`; confirming removed that identity from the current Apps list without changing Archive payloads or signed images. |
| Cold boot | Home restored both tiles and the Apps list restored its single `EvoColor` entry. Both carriers produced their original screens. |

The confirmed-deletion list crop SHA-256 was
`460258a3fc06cee7872010e10a4f9716d5fc5e2871078d15c00b490f30f57040`.
The restored Apps-list screen SHA-256 was
`6f9f058be2eb27047b6f5a6ec8434b7add6e65860877c7c1f204ad7bd7b1bcc9`.
The active Archive hashes and signed bytes were unchanged throughout.

This proves a cold re-registration path for the **shared** native identity. It
does not create two independently deletable Apps. The pinned firmware's three
launcher lookups reject indices above 8, its App enumerator scans only 0–8,
and the current guest's nine indices are occupied. See
[the identity audit](EVOP_NATIVE_APP_IDENTITY.md). A genuine tenth App identity
needs a separately verified launcher-table extension and Apps-list/App-info
enumeration path, or another OS registration mechanism. Neither has been
established or tested on hardware.
