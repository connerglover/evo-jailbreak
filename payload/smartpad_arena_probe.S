.syntax unified
.thumb
.section .text
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    /* Emulator-only OS 7.1.0.4421 test of a candidate 4 KiB SRAM arena.
     * This address is not allocated by an OS API and must not be used as a
     * hardware shell store without further validation. */
    push    {r4, lr}
    ldr     r4, =0x200a75e0
    ldr     r2, [r4]
    ldr     r1, =0x00674390
    cmp     r2, r1
    beq     install
    ldr     r1, =0x2009c7a0
    cmp     r2, r1
    bne     mismatch
    ldr     r1, =0x2009c798
    ldr     r2, [r1]
    cmp     r2, #94
    bne     mismatch
    /* Check the body is unchanged before clearing it. */
    ldr     r0, =0x200ab014
    movw    r1, #1019
    ldr     r3, =0xa5a5a5a5
check_loop:
    ldr     r2, [r0], #4
    cmp     r2, r3
    bne     mismatch
    subs    r1, #1
    bne     check_loop
    ldr     r1, =0x00674390
    str     r1, [r4]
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
    movs    r0, #189 /* Python integer 94 */
    pop     {r4, pc}

install:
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
    ldr     r3, =0xa5a5a5a5
fill_arena:
    str     r3, [r0], #4
    subs    r1, #1
    bne     fill_arena
    adr     r1, stage
    ldr     r0, =0x200ab000
    movs    r2, #5
copy_stage:
    ldr     r3, [r1], #4
    str     r3, [r0], #4
    subs    r2, #1
    bne     copy_stage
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
    movs    r0, #85 /* Python integer 42 */
    pop     {r4, pc}

mismatch:
    movs    r0, #1 /* Python integer 0 */
    pop     {r4, pc}
.ltorg

.balign 4
stage:
    movs    r2, #94
    ldr     r3, stage_marker
    str     r2, [r3]
    ldr     r3, stage_original
    bx      r3
    nop
stage_marker:   .word 0x2009c798
stage_original: .word 0x006743dd
