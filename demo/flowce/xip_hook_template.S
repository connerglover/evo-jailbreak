.syntax unified
.thumb
.text
.global evo_entry
.thumb_func
evo_entry:
    /* Emulator-only OS 7.1.0.4421 probe. Run twice to install/restore. */
    ldr r3, =0x200a75e0
    ldr r2, [r3]
    ldr r1, =0x00674390
    cmp r2, r1
    beq install
    ldr r1, =0x2009c7a0
    cmp r2, r1
    bne mismatch
    ldr r1, =0x2009c798
    ldr r2, [r1]
    cmp r2, #97
    bne mismatch
    ldr r1, =0x00674390
    str r1, [r3]
    ldr r0, =0x2009c780
    movs r1, #16
clear:
    movs r2, #0
    str r2, [r0], #4
    subs r1, #1
    bne clear
    movs r0, #195         /* tagged Python integer 97 */
    bx lr
install:
    ldr r0, =__CODE_BASE__
    ldr r1, [r0]
    ldr r2, =__FIRST_WORD__
    cmp r1, r2
    bne mismatch
    ldr r0, =0x2009c780
    movs r1, #16
guard:
    ldr r2, [r0], #4
    cbnz r2, mismatch
    subs r1, #1
    bne guard
    ldr r0, =0x2009c7a0
    movs r1, #0xb8
    str r1, [r0]
    ldr r1, =0x005c64ba
    str r1, [r0, #4]
    ldr r1, =0x006743d1
    str r1, [r0, #8]
    ldr r1, =__CODE_POINTER__
    str r1, [r0, #12]
    ldr r1, =0x00674485
    str r1, [r0, #16]
    str r0, [r3]
    movs r0, #85          /* tagged Python integer 42 */
    bx lr
mismatch:
    movs r0, #1           /* tagged Python integer 0 */
    bx lr
.ltorg
