# Independent native App identities

The two-tile EVOP guest build draws separate Home titles and icons and launches
different archived programs. Both Home descriptors still dispatch through
launcher index 0. Its Apps list shows one `EvoColor` entry and one App-info
identity. This is a registration limit of the current design, not a display
limit.

## Checked limit on OS 7.1.0.4421

`python tools/audit_launcher_registry.py` pins the firmware bundle and the
three launcher lookup sites at `0x0039f546`, `0x003a2ee2`, and `0x0044b670`.
Each executes `cmp r0, #8` followed by a `bhi` refusal branch before loading
the RAM launcher table. The saved two-tile guest has all bounded indices
occupied: index 0 is the unsigned App, indices 1–7 are stock signed Apps, and
index 8 is relocated SmartPad. The words after index 8 in RAM are other data;
they are not an established extension of the launcher table.

`python tools/probe_evop_identity_index9_guest.py` uses a copied flash image
and saved guest state from the [two-tile checkpoint](EVOP_HOME18_GUEST.md).
The baseline second tile opens GreenPanel. Changing only that tile's App-event
word from index 0 to index 9 in disposable guest RAM leaves it on Home when
Enter is pressed, with zero resets. The screenshot SHA-256 is
`821f436cced5dea589e468554f64147f3833be8d8d35e999e7fa1ae2c3cda237`.
The probe checks the three firmware refusal branches, the live nine occupied
launcher entries, and unchanged active Archive payloads and signed images.
The saved Apps-list screenshot from the original two-tile guest is
`6f9f058be2eb27047b6f5a6ec8434b7add6e65860877c7c1f204ad7bd7b1bcc9`;
it contains `EvoColor` once.

No safe source-built registration path for a tenth native App identity is
established. Duplicating the Home descriptor or changing its title and icon
does not add an OS App record. Using index 9 would require a separately
verified change to every relevant launcher lookup and the Apps-list and
App-info enumeration paths. Replacing an occupied index would displace an
existing App. This experiment changed guest RAM only; it did not modify the
physical builder, signed firmware, or the calculator.
