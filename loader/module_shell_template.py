# Native SmartPad shell loader. Archived EVAPP1..EVAPP9 modules carry Thumb apps.
import gc


def read32(buf, off):
    return (buf[off] | (buf[off + 1] << 8) |
            (buf[off + 2] << 16) | (buf[off + 3] << 24))


def write32(buf, off, value):
    buf[off] = value & 255
    buf[off + 1] = (value >> 8) & 255
    buf[off + 2] = (value >> 16) & 255
    buf[off + 3] = (value >> 24) & 255


image = bytearray(b'\xa5' * 4096)
shell = __SHELL_BYTES__
image[:len(shell)] = shell
next_code = (len(shell) + 3) & ~3
count = 0
valid = True
for slot in range(1, 10):
    try:
        mod = __import__('EVAPP' + str(slot))
    except ImportError:
        continue
    try:
        name = mod.NAME
        code = mod.CODE
        if (mod.ABI != 1 or not isinstance(name, str) or
                not isinstance(code, bytes) or not 1 <= len(name) <= 15 or
                not isinstance(mod.DESC, str) or not 1 <= len(mod.DESC) <= 15 or
                name != name.upper() or not 1 <= len(code) or
                (sum(code) & 65535) != mod.CHECK or
                next_code + len(code) > 0xe80):
            raise ValueError('invalid app module')
        for char in name + mod.DESC:
            if not ('A' <= char <= 'Z' or '0' <= char <= '9' or char == ' '):
                raise ValueError('invalid app name')
        encoded = name.encode('ascii')
        description = mod.DESC.encode('ascii')
        image[next_code:next_code + len(code)] = code
        record = 0xe88 + count * 40
        image[record:record + 32] = bytearray(32)
        image[record:record + len(encoded)] = encoded
        image[record + 16:record + 16 + len(description)] = description
        write32(image, record + 32, next_code)
        write32(image, record + 36, len(code) | (mod.CHECK << 16))
        next_code = (next_code + len(code) + 3) & ~3
        count += 1
    except (AttributeError, ValueError, TypeError):
        print('BAD EVAPP', slot)
        valid = False

if valid and count:
    write32(image, 0xe80, 0x31564f45)
    write32(image, 0xe84, count)
else:
    print('NO VALID APPS')

matched = False
for attempt in range(12):
    a = bytearray(32)
    v = memoryview(a)
    a.extend(bytearray(1024))
    gc.collect()

    def entry(image):
        return 7

    base = id(entry)
    if read32(v, 0) == id(type(entry)):
        matched = True
        break
if not matched:
    print('LAYOUT MISMATCH')
else:
    spacer = bytearray(0)
    payload = bytearray(__PAYLOAD_BYTES__)
    # Use r2 for the jump so r3 keeps the MicroPython argument-vector pointer.
    v[24] = 0xc2
    v[25] = 0x68
    v[26] = 0xd2
    v[27] = 0x68
    v[28] = 0x01
    v[29] = 0x32
    v[30] = 0x10
    v[31] = 0x47
    write32(v, 12, id(payload))
    write32(v, 16, (base + 24) | 1)
    write32(v, 0, base)
    print('NATIVE', entry(image))
