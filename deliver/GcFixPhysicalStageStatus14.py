# Read-only GCFIXA progress: 0 erased, 1 complete, 2 other, 3 header tail.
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
    payload = bytearray(b'\xf0\xb5\x15\x48\x01\x68\x15\x4a\x91\x42\x23\xd1\x14\x48\x01\x68\x14\x4a\x91\x42\x1e\xd1\x16\xa4\x39\xa5\x05\x26\x54\xf8\x04\x0b\x54\xf8\x04\x1b\x10\x4a\x11\x4b\x10\xf8\x01\x7b\x82\xea\x07\x02\x5a\x43\x01\x39\xf8\xd1\x45\xf8\x04\x2b\x01\x3e\xee\xd1\x16\xa4\x03\x26\x54\xf8\x04\x0b\x01\x79\x45\xf8\x04\x1b\x01\x3e\xf8\xd1\x55\x20\xf0\xbd\x59\x20\xf0\xbd\x04\x25\x38\x00\x00\x25\x00\xf0\x5c\x4a\x38\x00\xf0\xb5\x8d\xb0\xc5\x9d\x1c\x81\x93\x01\x00\x01\xe8\xf8\xfb\x00\x00\x04\x00\x00\xe8\xfc\xfb\x00\x00\x04\x00\x00\xe8\x00\xfc\x00\x00\x04\x00\x00\xe8\x04\xfc\x00\x00\x04\x00\x00\xe8\x08\xfc\x00\x2c\x00\x00\x00\x34\x1b\xfc\x00\xe8\x08\xfc\x00\x08\x0b\xfc\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00')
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
    expected = (2877300101, 1893675517, 746379089, 3408327190, 2159420671)
    erased = (1110397381, 1110397381, 1110397381, 1110397381, 623000105)
    header_tail = 2142783389
    actual = tuple(read32(payload, 256 + 4 * index) for index in range(5))
    status = tuple(1 if actual[i] == expected[i] else 0 if actual[i] == erased[i] else 3 if i == 4 and actual[i] == header_tail else 2 for i in range(5))
    old_status = read32(payload, 276)
    new_status = read32(payload, 280)
    lower_status = read32(payload, 284)
    print('PFSTAGE', result, *status)
    print('PFSTATUS', old_status, new_status, lower_status)
