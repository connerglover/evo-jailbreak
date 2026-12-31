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
      "evop": "COLTOG.evop"
    }
  ]
}
```

Run `python tools/build_evop_registry.py registry.json --output dist`. The
builder validates 1–64 entries, paths, names, colors and EVOP containers,
then writes `dist/EVOREG.8py2` plus a hash manifest. Archive the carrier
scripts, `EVOMENU.8py2`, and `EVOREG.8py2`. The registry is a comment-only
Python variable and does not execute on transfer. The menu reads it at launch.

The menu limits selection to registered carriers. Missing carriers are hidden;
a malformed registry refuses selection. With no registry, the existing menu
lists active `EVOP/1` carriers as before. The image CRC binds metadata to a
specific EVOP image and detects stale packages; it is an integrity check, not
a signature or trust boundary.

The `icon` field reserves an Archive asset name. The current menu renders a
12×12 color swatch for each carrier. It does not yet load that asset or create
one Home tile per program. Those require a bounded icon asset format and an
OS launcher registration path. The shared Home tile still starts EVOMENU.

`python tools/validate_evop_registry_guest.py` checks two v1 carriers and
different menu metadata on a disposable guest-installed dual-hook flash. It
does not transfer to calculator hardware.
