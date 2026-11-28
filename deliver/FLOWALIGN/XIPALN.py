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
    payload = bytearray(b'\x2d\xe9\xf0\x47\x00\x20\x4f\xf4\xd0\x06\x21\x49\x21\x4c\xdf\xf8\x88\xc0\x22\x4d\xdf\xf8\x88\xe0\x22\x4f\x00\x23\x0a\x46\x07\xe0\x03\x2b\xfb\xd9\x07\x2b\x2d\xd9\x1f\x4a\x0b\x2b\x98\xbf\x62\x46\x03\xf0\x03\x08\x4f\xea\xc8\x08\x13\xf8\x06\x90\x22\xfa\x08\xf2\xd2\xb2\x91\x45\x14\xd1\x01\x33\x10\x2b\xe9\xd1\x00\x22\xa8\x46\xdf\xf8\x58\xa0\xdf\xf8\x58\x90\xb3\x5c\x01\x32\x83\xea\x08\x03\x4a\x45\x0a\xfb\x03\xf8\xf7\xd1\x73\x45\x01\xd1\x60\xb9\x30\x46\x01\x36\xbe\x42\xd1\xd1\x48\xb1\x00\xf0\x03\x00\x40\x00\x51\x30\xbd\xe8\xf0\x87\x22\x46\xd3\xe7\x05\x20\xf9\xe7\x03\x20\xf7\xe7\x7f\xb5\x6c\x46\x82\xb0\xcd\xf8\x00\x90\x25\x4b\xc5\x9d\x1c\x81\x27\x19\x94\x79\xe5\x18\xe1\x00\x1b\x68\x25\x4a\x93\x01\x00\x01\x1c\xe7\x1e\x00')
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
