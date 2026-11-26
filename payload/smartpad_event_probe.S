.syntax unified
.thumb
.section .text
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    /* OS 7.1.0.4421 only. Redirect SmartPad's event callback, preserving
     * its entry and state callbacks. This is an emulator-only probe. */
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
    cbz     r2, mismatch
    ldr     r1, =0x00674390
    str     r1, [r3]
    ldr     r0, =0x2009c780
    movs    r1, #16
clear_loop:
    movs    r2, #0
    str     r2, [r0], #4
    subs    r1, #1
    bne     clear_loop
    movs    r0, #185 /* Python integer 92: a SmartPad event was recorded */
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

    /* The event callback receives an event pointer in r0. Save its first
     * word, preserve r0/r1, then tail-call SmartPad's original handler.
     * The fixed OS metadata area is exploratory, not an allocation API. */
    ldr     r0, =0x2009c780
    ldr     r1, =0x4b026802 /* ldr r2,[r0]; ldr r3,[pc,#8] */
    str     r1, [r0]
    ldr     r1, =0x4b02601a /* str r2,[r3]; ldr r3,[pc,#8] */
    str     r1, [r0, #4]
    ldr     r1, =0xbf004718 /* bx r3; nop */
    str     r1, [r0, #8]
    ldr     r1, =0x2009c798 /* marker destination */
    str     r1, [r0, #12]
    ldr     r1, =0x006743dd /* original SmartPad event callback */
    str     r1, [r0, #16]

    ldr     r0, =0x2009c7a0
    movs    r1, #0xb8
    str     r1, [r0]
    ldr     r1, =0x005c64ba
    str     r1, [r0, #4]
    ldr     r1, =0x006743d1 /* original SmartPad entry callback */
    str     r1, [r0, #8]
    ldr     r1, =0x2009c781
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
