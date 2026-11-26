# Native payload size and home-menu integration

## The 4 KiB check was a builder limit

The exploit's first native stage is already the eight-byte Thumb trampoline
in [`loader/shell_template.py`](../loader/shell_template.py). It branches to
the selected payload `bytearray`'s data pointer. It does not copy or interpret
the payload in 4 KiB pieces. The old `4096` check in `tools/build.py` was a
conservative host-side policy, not a measured CPU or firmware limit.

The builder now allows up to **32 KiB of `.text` per app and 32 KiB combined
in one shell**. [`payload/long_jump.S`](../payload/long_jump.S) places a branch
at offset zero and the returning instructions at offset `0x7ffc` in a
32,768-byte `.text` section. The repeatable check is:

```powershell
python tools/validate_large.py
```

That validator compiles the source, packages it in a one-app graphical shell,
transfers the shell through the emulated guest's USB path, selects the app
with guest keys, and checks the SRAM instruction trace. The
[screen](../evidence/large32-screen.png) shows `Long jump: 42`; the
[trace excerpt](../evidence/large32-trace.md) shows the CPU branch from the
start of the payload to its far end. This proves the emulator executed the
far-end instructions. The padding in this probe is not a useful application
or proof that every 32 KiB program works.

In a separate 65,544-byte attempt, the guest accepted the transferred Python
file but reported a `MemoryError` while allocating the payload. The
[captured screen](../evidence/large64-failure.png) records that result. This
is one allocation failure with the current Python packaging, not a measured
maximum size of executable SRAM. Any loader has finite available memory;
handling code larger than RAM would require overlays or streaming and a
defined file/data format.

## Home-screen app tile is separate work

The generated file is a **Python program**, launched from the Python app.
It does not register an icon on the Evo's home grid: the
[captured home screen after transfer](../evidence/home-after-transfer.png)
still shows the built-in tiles. [TI's file-type table](https://education.ti.com/en/customer-support/knowledge-base/ti-83-84-plus-family/product-usage/29430)
lists programs and AppVars for the Evo but leaves its separate Apps transfer
entry blank. [TI's exam-prep instructions](https://education.ti.com/en/resources/test-preparation/education-test-prep-guides/ti-84-evo)
describe restoring removed built-in apps with an OS update. Neither source
provides a third-party app registration format or API.

A home-menu integration through this exploit would require identifying how
the OS constructs and dispatches home tiles, installing a version-specific
runtime hook without damaging the Python session, and deciding how that hook
survives a return to the launcher or a reboot. The signed OS bundle and the
current Python-variable transfer do not supply a validated persistent app
installer. A later [launcher dispatch probe](LAUNCHER_HOOK.md) demonstrated a
volatile redirect of an existing tile in the emulator; it did not add a tile
or install a separate app. The owner has reported the minimal `NATIVE 42`
payload running on physical OS 7.1.0.4421, but no launcher hook or large
payload has been tested on that hardware.
