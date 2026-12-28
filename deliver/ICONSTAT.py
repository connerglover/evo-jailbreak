# Read 4096 Archive bytes at the icon holder; no flash writes.
# ICONSTAT 42 <matching blocks> <erased blocks> <other blocks>.
# Generated from a native Thumb payload. Send the generated .py through
# TI Connect Evo as a Python program, then run it from the Python app.
import gc

def read32(buf, off):
    return (buf[off] | (buf[off + 1] << 8) |
            (buf[off + 2] << 16) | (buf[off + 3] << 24))

def write32(buf, off, value):
    buf[off] = value & 255
    buf[off + 1] = (value >> 8) & 255
    buf[off + 2] = (value >> 16) & 255
    buf[off + 3] = (value >> 24) & 255

a = bytearray(32)
v = memoryview(a)
a.extend(bytearray(1024))
gc.collect()

def entry():
    return 7

base = id(entry)
if read32(v, 0) != id(type(entry)):
    print('LAYOUT MISMATCH')
else:
    # Reserve the remainder of the reclaimed 32-byte block before allocating
    # the payload, so the view cannot overwrite the payload object itself.
    spacer = bytearray(0)
    payload = bytearray(b'\xf0\xb5\x10\x48\x01\x68\x10\x4a\x91\x42\x19\xd1\x0f\x48\x01\x68\x0f\x4a\x91\x42\x14\xd1\x0f\x4c\x39\xa5\x10\x26\x00\x20\x0e\x49\x0e\x4b\x14\xf8\x01\x2b\x81\xea\x02\x01\x59\x43\x01\x30\xb0\xf5\x80\x7f\xf6\xd3\x45\xf8\x04\x1b\x01\x3e\xef\xd1\x55\x20\xf0\xbd\x59\x20\xf0\xbd\x04\x25\x38\x00\x00\x25\x00\xf0\x5c\x4a\x38\x00\xf0\xb5\x8d\xb0\xe8\x14\xfc\x00\xc5\x9d\x1c\x81\x93\x01\x00\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00')
    # 32-bit MicroPython 1.13 object layout, OS 7.1.0.4421.
    # ldr r3,[r0,#12]; ldr r3,[r3,#12]; adds r3,#1; bx r3
    v[24] = 0xc3
    v[25] = 0x68
    v[26] = 0xdb
    v[27] = 0x68
    v[28] = 0x01
    v[29] = 0x33
    v[30] = 0x18
    v[31] = 0x47
    write32(v, 12, id(payload))
    write32(v, 16, (base + 24) | 1)
    write32(v, 0, base)
    result = entry()
    expected = (937804417, 2597675145, 111364805, 111364805, 2327153014, 1378086801, 111364805, 111364805, 2332141490, 3942263355, 111364805, 111364805, 111364805, 111364805, 111364805, 111364805)
    erased = 111364805
    matching = 0
    blank = 0
    other = 0
    if result == 42:
        for i in range(16):
            actual = read32(payload, 256 + 4 * i)
            if actual == expected[i]:
                matching |= 1 << i
            if actual == erased:
                blank |= 1 << i
            if actual != expected[i] and actual != erased:
                other |= 1 << i
    print('ICONSTAT', result, hex(matching), hex(blank), hex(other))
