# EVIC Home art: emulator checkpoint

`python tools/validate_evop_home18_evic_guest.py` creates two independent
EVOP/1 carriers and two archived EVIC/1 icon records. The guest builder reads
those icon sources, checks each binary header and CRC32, scales the 12×12
selected and idle images to 64×64, and encodes the selected image in Home's
indexed RLE format. It embeds both converted assets in a new, disposable
10,272-byte GCFIXC record. The original GCFIXC is retired in the copied
emulator flash; every other archived user record and signed image is retained.

The converter rejects an invalid EVIC header, hex row, CRC, palette, title,
or Home asset size. Each selected/idle pair must differ by exactly one accent
color with the same corner and geometry. Each encoded Home icon is bounded to
2,048 bytes. The Home hook keeps two RAM icon buffers, two callbacks, and
focus-specific titles; both tiles still dispatch archived programs through
the bounded shared launcher.

The disposable OS 7.1.0.4421 run passed exact 64×64 pixel comparisons for
both selected and idle icons, both carrier launches, the Apps list,
GarbageCollect, Reset RAM, and cold boot. Icon and program screenshot hashes
were stable across those phases. Active Archive record hashes and signed image
bytes stayed unchanged through compaction and reset. Evidence is under
`.build/evop-home18-evic-r_n0mo2v/summary.json`.

The default physical GCFIXC data still builds byte-for-byte as SHA-256
`bfc9624bc997d9a5e4c32fcc44a8c7ea72968eb91b069c3b40513fd5a0a913ba`.
The packaged physical GD23 block still hashes to
`d42a0234dc9c32f1ace6d4e2d55b3c0f0c14ca08778d8dcfbe6f81ada786aae9`.
No calculator hook or icon asset was written in this trial.

This is a **build-time binding** of EVIC art to a guest boot record. Replacing
an archived EVIC file alone does not update Home. A general SDK installer
still needs a guarded Archive lookup and converter on boot or a versioned
rebuild-and-replace path, plus independent native App identities. The Apps
list continues to show one `EvoColor` registration for both Home tiles.
