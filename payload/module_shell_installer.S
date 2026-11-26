.syntax unified
.thumb
.section .text
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    /* Called as entry(image), where r3 points to the argument vector and
     * image is a 4096-byte Python bytearray. OS 7.1.0.4421 only. */
    push    {r4-r6, lr}
    mov     r6, r3
    ldr     r4, =0x200a75e0
    ldr     r2, [r4]
    ldr     r0, =0x00674390
    cmp     r2, r0
    beq     install
    ldr     r0, =0x2009c7a0
    cmp     r2, r0
    bne     mismatch
    ldr     r0, =0x2009c798
    ldr     r2, [r0]
    cmp     r2, #95
    bne     mismatch
    ldr     r0, =0x200abffc
    ldr     r2, [r0]
    ldr     r3, =0xa5a5a5a5
    cmp     r2, r3
    bne     mismatch
    ldr     r0, =0x00674390
    str     r0, [r4]
    ldr     r0, =0x2009c780
    movs    r1, #16
clear_meta:
    movs    r2, #0
    str     r2, [r0], #4
    subs    r1, #1
    bne     clear_meta
    ldr     r0, =0x200ab000
    movw    r1, #1024
clear_arena:
    movs    r2, #0
    str     r2, [r0], #4
    subs    r1, #1
    bne     clear_arena
    movs    r0, #191 /* tagged integer 95 */
    pop     {r4-r6, pc}

install:
    cmp     r1, #1
    bne     mismatch
    cmp     r6, #0
    beq     mismatch
    ldr     r5, [r6]
    cmp     r5, #0
    beq     mismatch
    ldr     r5, [r5, #12]
    cmp     r5, #0
    beq     mismatch
    ldr     r0, =0xe80
    ldr     r2, [r5, r0]
    ldr     r3, =0x31564f45
    cmp     r2, r3
    bne     mismatch
    ldr     r2, [r5, #0xe84]
    cmp     r2, #1
    blo     mismatch
    cmp     r2, #9
    bhi     mismatch
    ldr     r2, [r5, #0xffc]
    ldr     r3, =0xa5a5a5a5
    cmp     r2, r3
    bne     mismatch
    ldr     r0, =0x2009c780
    movs    r1, #16
guard_meta:
    ldr     r2, [r0], #4
    cbnz    r2, mismatch
    subs    r1, #1
    bne     guard_meta
    ldr     r0, =0x200ab000
    movw    r1, #1024
guard_arena:
    ldr     r2, [r0], #4
    cbnz    r2, mismatch
    subs    r1, #1
    bne     guard_arena
    ldr     r0, =0x200ab000
    movw    r1, #1024
copy_image:
    ldr     r2, [r5], #4
    str     r2, [r0], #4
    subs    r1, #1
    bne     copy_image
    ldr     r0, =0x2009c7a0
    movs    r1, #0xb8
    str     r1, [r0]
    ldr     r1, =0x005c64ba
    str     r1, [r0, #4]
    ldr     r1, =0x006743d1
    str     r1, [r0, #8]
    ldr     r1, =0x200ab001
    str     r1, [r0, #12]
    ldr     r1, =0x00674485
    str     r1, [r0, #16]
    str     r0, [r4]
    movs    r0, #85 /* tagged integer 42 */
    pop     {r4-r6, pc}

mismatch:
    movs    r0, #1 /* tagged integer 0 */
    pop     {r4-r6, pc}
.ltorg
