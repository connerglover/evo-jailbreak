/* Emulator-only boot entry: restore launcher index 0 and chain SysTick.
 * For a 512-byte Archive record ending at 0x00ffffd4, the entry is at data
 * offset 112 and the SysTick handler is at data offset 448 (0x00ffff94).
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    ldr r0,=0x200a75c0
    ldr r1,[r0]
    cbnz r1,vector_copy
    ldr r1,=0x2009c7a0
    movs r2,#0xb9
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
vector_copy:
    ldr r0,=0x00100400
    ldr r1,=0x20140000
    mov.w r2,#256
copy_next:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_next
    ldr r0,=0x2014003c
    ldr r1,=0x00ffff95
    str r1,[r0]
    ldr r0,=0xe000ed08
    ldr r1,=0x20140000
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
