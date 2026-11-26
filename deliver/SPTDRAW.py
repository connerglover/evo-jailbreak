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
    payload = bytearray(b'\x16\x4b\x1a\x68\x16\x49\x8a\x42\x11\xd0\x16\x49\x8a\x42\x22\xd1\x15\x49\x0a\x68\x1f\x2a\x1e\xd1\x11\x49\x19\x60\x13\x48\x10\x21\x00\x22\x40\xf8\x04\x2b\x01\x39\xfa\xd1\xbb\x20\x70\x47\x0f\x48\x10\x21\x50\xf8\x04\x2b\x72\xb9\x01\x39\xfa\xd1\x0c\xa1\x0b\x48\x10\x22\x51\xf8\x04\xcb\x40\xf8\x04\xcb\x01\x3a\xf9\xd1\x05\x48\x18\x60\x55\x20\x70\x47\x01\x20\x70\x47\x00\x00\xe0\x75\x0a\x20\x90\x43\x67\x00\xac\xc7\x09\x20\xa8\xc7\x09\x20\x80\xc7\x09\x20\x10\xb5\xdf\xf8\x18\x30\x98\x47\x05\x4b\x1f\x22\x20\x21\x23\xf8\x02\x2b\x01\x39\xfb\xd1\x03\x4b\x1a\x60\x10\xbd\xdd\x43\x67\x00\x14\x3c\x07\x20\xa8\xc7\x09\x20\x00\x00\x00\x00\xb8\x00\x00\x00\xba\x64\x5c\x00\xd1\x43\x67\x00\x81\xc7\x09\x20\x85\x44\x67\x00')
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
