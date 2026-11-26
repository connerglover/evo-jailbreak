.syntax unified
.thumb
.section .text
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    /* Emulator-only OS 7.1.0.4421 probe. The first run installs a 64-byte
     * event callback and record. The second run reports 93 and removes it. */
    ldr     r3, =0x200a75e0
    ldr     r2, [r3]
    ldr     r1, =0x00674390
    cmp     r2, r1
    beq     install
    ldr     r1, =0x2009c7ac
    cmp     r2, r1
    bne     mismatch
    ldr     r1, =0x2009c7a8
    ldr     r2, [r1]
    cmp     r2, #31
    bne     mismatch
    ldr     r1, =0x00674390
    str     r1, [r3]
    ldr     r0, =0x2009c780
    movs    r1, #16
clear_loop:
    movs    r2, #0
    str     r2, [r0], #4
    subs    r1, #1
    bne     clear_loop
    movs    r0, #187 /* Python integer 93 */
    bx      lr

install:
    ldr     r0, =0x2009c780
    movs    r1, #16
guard_loop:
    ldr     r2, [r0], #4
    cbnz    r2, mismatch
    subs    r1, #1
    bne     guard_loop
    adr     r1, template
    ldr     r0, =0x2009c780
    movs    r2, #16
copy_loop:
    ldr     r12, [r1], #4
    str     r12, [r0], #4
    subs    r2, #1
    bne     copy_loop
    ldr     r0, =0x2009c7ac
    str     r0, [r3]
    movs    r0, #85 /* Python integer 42 */
    bx      lr

mismatch:
    movs    r0, #1 /* Python integer 0 */
    bx      lr
.ltorg

.balign 4
template:
    /* r0 is an event pointer. Let SmartPad process it, then draw a blue
     * 32-pixel line in the OS drawing buffer and set a completion marker.
     * Preserve the original handler's r0 return value. */
    push    {r4, lr}
    ldr     r3, cb2_ptr
    blx     r3
    ldr     r3, frame_ptr
    movs    r2, #31
    movs    r1, #32
draw_loop:
    strh    r2, [r3], #2
    subs    r1, #1
    bne     draw_loop
    ldr     r3, mark_ptr
    str     r2, [r3]
    pop     {r4, pc}
cb2_ptr:    .word 0x006743dd
frame_ptr:  .word 0x20073c14
mark_ptr:   .word 0x2009c7a8
marker:     .word 0
record:
    .word 0xb8
    .word 0x005c64ba
    .word 0x006743d1
    .word 0x2009c781
    .word 0x00674485
