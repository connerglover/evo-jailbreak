# Generated native app shell for TI-84 Evo OS 7.1.0.4421.
# Send this file as a RAM Python program, then run it in the Python app.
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
    spacer = bytearray(0)
    names = ('Answer C', 'Ninety Nine ASM', 'Sum C',)
    apps = (bytearray(b'\x55\x20\x70\x47'), bytearray(b'\xc7\x20\x70\x47'), bytearray(b'\x00\x23\x82\xb0\x01\x93\x01\x23\x01\x9a\x1a\x44\x01\x33\x2b\x2b\x01\x92\xf9\xd1\x01\x98\x40\x00\xb0\xfb\xf3\xf0\x40\x00\x40\xf0\x01\x00\x02\xb0\x70\x47'),)
    # ldr r3,[r0,#12]; ldr r3,[r3,#12]; adds r3,#1; bx r3
    v[24] = 0xc3
    v[25] = 0x68
    v[26] = 0xdb
    v[27] = 0x68
    v[28] = 0x01
    v[29] = 0x33
    v[30] = 0x18
    v[31] = 0x47
    write32(v, 16, (base + 24) | 1)
    write32(v, 0, base)
    from ti_system import wait_key
    try:
        import ti_draw as draw
        def clear_screen():
            draw.clear()
        def color(r, g, b):
            draw.set_color(r, g, b)
        def rectangle(x, y, w, h):
            draw.fill_rect(x, y, w, h)
        def label(x, y, value):
            draw.draw_text(x, y + 17, value)
    except ImportError:
        # OS 7.1.0.4421 has ti_graphics but its ti_draw add-on is absent
        # after a fresh provision. Keep the same drawing coordinates.
        import ti_graphics as graphics
        def clear_screen():
            graphics.cls()
        def color(r, g, b):
            graphics.setColor((r, g, b))
        def rectangle(x, y, w, h):
            graphics.fillRect(x, y + 30, w, h)
        def label(x, y, value):
            graphics.drawString(value, x, y + 30)

    selected = 0
    status = 'CHOOSE AN APP'
    while True:
        clear_screen()
        color(17, 27, 52)
        rectangle(0, 0, 320, 210)
        color(36, 54, 85)
        rectangle(0, 0, 320, 36)
        color(108, 236, 223)
        label(14, 9, 'EVO NATIVE')
        label(264, 9, str(selected + 1) + '/' + str(len(apps)))
        color(184, 197, 219)
        label(14, 41, 'C / ASM APPS')
        first = (selected // 3) * 3
        for i in range(first, min(first + 3, len(names))):
            y = 65 + (i - first) * 33
            if i == selected:
                color(36, 150, 164)
                rectangle(10, y, 300, 29)
                color(255, 255, 255)
            else:
                color(30, 45, 72)
                rectangle(10, y, 300, 29)
                color(198, 210, 227)
            label(20, y + 6, str(i + 1) + '  ' + names[i])
        color(32, 48, 76)
        rectangle(0, 174, 320, 36)
        color(116, 240, 187)
        label(12, 178, status)
        color(180, 194, 212)
        label(12, 194, 'UP/DOWN  ENTER RUN  CLEAR EXIT')
        key = wait_key()
        if key == 45:
            break
        if key == 25:
            selected = (selected - 1) % len(apps)
        elif key == 34:
            selected = (selected + 1) % len(apps)
        elif key == 105:
            write32(v, 12, id(apps[selected]))
            status = names[selected] + ': ' + str(entry())
    clear_screen()
    print('EXIT SHELL')
