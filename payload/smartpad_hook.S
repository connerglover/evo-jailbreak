.syntax unified
.thumb
.section .text
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    /* OS 7.1.0.4421 only. First run redirects the SmartPad home tile.
     * A second run from Python reports the marker and restores SmartPad. */
    ldr     r3, =0x200a75e0
    ldr     r2, [r3]
    ldr     r1, =0x00674390
    cmp     r2, r1
    beq     install
    ldr     r1, =0x2009c7a0
    cmp     r2, r1
    bne     mismatch
    ldr     r1, =0x2009c798
    ldr     r2, [r1]
    cmp     r2, #91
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
    movs    r0, #183 /* Python integer 91 */
    bx      lr

install:
    /* Guard every word of the candidate static SRAM area before writing. */
    ldr     r0, =0x2009c780
    movs    r1, #16
guard_loop:
    ldr     r2, [r0], #4
    cbnz    r2, mismatch
    subs    r1, #1
    bne     guard_loop

    /* A callback trampoline in a fixed OS metadata area, separate from the
     * moving Python program heap. This address is exploratory, not an API.
     * Store a marker, then chain into the firmware's original SmartPad init. */
    ldr     r0, =0x2009c780
    ldr     r1, =0x4a02205b /* movs r0,#91; ldr r2,[pc,#8] */
    str     r1, [r0]
    ldr     r1, =0x4b026010 /* str r0,[r2]; ldr r3,[pc,#8] */
    str     r1, [r0, #4]
    ldr     r1, =0xbf004718 /* bx r3; nop */
    str     r1, [r0, #8]
    ldr     r1, =0x2009c798 /* marker destination */
    str     r1, [r0, #12]
    ldr     r1, =0x006743d1 /* original SmartPad first callback */
    str     r1, [r0, #16]

    ldr     r0, =0x2009c7a0
    movs    r1, #0xb8
    str     r1, [r0]
    ldr     r1, =0x005c64ba
    str     r1, [r0, #4]
    ldr     r1, =0x2009c781
    str     r1, [r0, #8]
    ldr     r1, =0x006743dd /* original SmartPad second callback */
    str     r1, [r0, #12]
    ldr     r1, =0x00674485 /* original SmartPad third callback */
    str     r1, [r0, #16]
    str     r0, [r3]
    movs    r0, #85
    bx      lr
mismatch:
    movs    r0, #1
    bx      lr
.ltorg
