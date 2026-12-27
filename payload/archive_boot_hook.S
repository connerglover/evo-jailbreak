/* Boot entry for the emulator-only SmartPad slot probe on OS 7.1.0.4421.
 * The callback lives at data offset 240 in a 384-byte Archive record.
 * This replaces an existing launcher record; it does not add a ninth App.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    ldr r0,=0x200a75e0
    ldr r1,[r0]
    ldr r2,=0x00674390
    cmp r1,r2
    bne resume
    ldr r1,=0x2009c7a0
    movs r2,#0xb8
    str r2,[r1]
    ldr r2,=0x005c64ba
    str r2,[r1,#4]
    ldr r2,=0x006743d1
    str r2,[r1,#8]
    ldr r2,=0x00ffff45
    str r2,[r1,#12]
    ldr r2,=0x00674485
    str r2,[r1,#16]
    str r1,[r0]
resume:
    movs r1,#85
    mov ip,r1
    movs r0,#1
    movs r1,#3
    mov r8,r1
    ldr r3,=0x003824e1
    str r3,[sp,#32]
    mov lr,r3
    bx r3
