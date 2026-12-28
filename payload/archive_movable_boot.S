/* Minimal movable Archive boot continuation for OS 7.1.0.4421.
 * The stack stub passes the current BOOTMARK header in r5. This deliberately
 * does not register an App; it isolates boot and Archive iterator relocation.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    movs r1,#85
    mov ip,r1
    movs r0,#1
    movs r1,#3
    mov r8,r1
    ldr r3,=0x003824e1
    str r3,[sp,#32]
    ldr r4,=0x200f2320
    ldr r3,=0x00382715
    blx r3
    /* Count active records above this hook. The old fixed count becomes wrong
     * as soon as an earlier record is retired. */
    ldr r1,=0x00ffffd4
    movs r6,#0
count_above:
    cmp r1,r5
    beq counted
    ldrb r2,[r1,#4]
    cmp r2,#255
    bne next_above
    adds r6,#1
next_above:
    ldr r2,[r1,#16]
    adds r2,#3
    bic r2,r2,#3
    subs r1,r1,r2
    subs r1,#44
    b count_above
counted:
    subs r6,r0,r6
    ldr r3,=0x00382537
    bx r3
.ltorg
