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
    payload = bytearray(b'\x1c\x4b\x1a\x68\x1c\x49\x8a\x42\x11\xd0\x1c\x49\x8a\x42\x2e\xd1\x1b\x49\x0a\x68\x5b\x2a\x2a\xd1\x17\x49\x19\x60\x19\x48\x10\x21\x00\x22\x40\xf8\x04\x2b\x01\x39\xfa\xd1\xb7\x20\x70\x47\x15\x48\x10\x21\x50\xf8\x04\x2b\xd2\xb9\x01\x39\xfa\xd1\x11\x48\x12\x49\x01\x60\x12\x49\x41\x60\x12\x49\x81\x60\x0d\x49\xc1\x60\x11\x49\x01\x61\x0a\x48\xb8\x21\x01\x60\x0f\x49\x41\x60\x0f\x49\x81\x60\x0f\x49\xc1\x60\x0f\x49\x01\x61\x18\x60\x55\x20\x70\x47\x01\x20\x70\x47\x00\x00\xe0\x75\x0a\x20\x90\x43\x67\x00\xa0\xc7\x09\x20\x98\xc7\x09\x20\x80\xc7\x09\x20\x5b\x20\x02\x4a\x10\x60\x02\x4b\x18\x47\x00\xbf\xd1\x43\x67\x00\xba\x64\x5c\x00\x81\xc7\x09\x20\xdd\x43\x67\x00\x85\x44\x67\x00')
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
    print('NATIVE', entry())
