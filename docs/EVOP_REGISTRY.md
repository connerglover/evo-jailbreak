# EVOP carrier registry

`EVOREG/1` gives each archived `EVOP/1` program a menu title, a named icon
reference, and separate selected and idle RGB565 colors. It leaves the
`EVOP/1` container and callback ABI unchanged. The source-built menu binds
each registry row to an active Archive carrier by name and image CRC32.

The binary payload begins with `EVRG`, a little-endian version `1`, an entry
count, and a CRC32 over all entries. Each 40-byte entry contains an 8-byte
carrier name, 16-byte title, 8-byte icon asset name, selected and idle RGB565
colors, and the carrier image CRC32. The comment-only Python source wraps this
payload in lowercase hex. The runtime caps entries at 64 and checks lengths,
names, duplicate registrations, and checksums before exposing menu choices.

Create `registry.json` beside the built `.evop` files:

```json
{
  "programs": [
    {
      "name": "COLTOG",
      "title": "COLOR TOGGLE",
      "icon": "CTICON",
      "selected_rgb565": "0x07ff",
      "idle_rgb565": "0x035a",
      "selected_icon": "CTICON-selected.png",
      "idle_icon": "CTICON-idle.png",
      "evop": "COLTOG.evop"
    }
  ]
}
```

Run `python tools/build_evop_registry.py registry.json --output dist`. The
builder validates 1–64 entries, paths, names, colors and EVOP containers,
then writes `dist/EVOREG.8py2`, `dist/CTICON.8py2`, and a hash manifest.
The selected and idle PNGs must be 12×12 RGB images. Archive the carrier
scripts, `EVOMENU.8py2`, registry, and icon asset packages. These packages
are comment-only Python variables and do not execute on transfer. The menu
reads the registry at launch and each icon asset when it draws a row.

The menu limits selection to registered carriers. Missing carriers are hidden;
a malformed registry refuses selection. With no registry, the existing menu
lists active `EVOP/1` carriers as before. The image CRC binds metadata to a
specific EVOP image and detects stale packages; it is an integrity check, not
a signature or trust boundary.

Each `EVIC/1` asset stores two 12×12 RGB565 bitmaps and a CRC32 in an
Archive Python variable named by `icon`. The runtime bounds the source,
checks its format and CRC, then draws the selected or idle image directly in
the menu. If an icon asset is absent or invalid, the menu uses the registry's
selected and idle solid colors. The image asset is decorative; the carrier
CRC guard still controls launching.

The disposable guest validator checks the icon's corner and diamond pixels
before and after GarbageCollect and Reset RAM, so a solid-color fallback
cannot pass as image rendering. It also replaces one icon with malformed
data and checks that only that row uses its fallback. A wrong-size PNG is
refused during packaging before image conversion.

The shared Home tile still starts EVOMENU. OS 7.1.0.4421 has one available
bounded launcher index, already occupied by EvoColor in the tested resident
install. Its eight other bounded indices hold signed stock Apps. More Home
tiles cannot be assigned independent launcher indices without a verified
launcher change. [Home tile capacity](EVOP_HOME_TILE_CAPACITY.md) records the
next emulator gates for multiplexing an existing index.

`python tools/validate_evop_registry_guest.py` checks two v1 carriers and
different menu metadata on a disposable guest-installed dual-hook flash. It
does not transfer to calculator hardware.
