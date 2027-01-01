/* Emulator-only first-Home terminal activation probe. Never use on hardware. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r0-r4,lr}
    ldr r0,=0x2014063c
    ldr r0,[r0]
    ldr r1,[r0,#16]
    subs r0,r1
    movw r1,#22000
    add r0,r1
    adds r0,#1
    blx r0
    cmp r0,#0xef
    bne marker
    ldr r1,=0x2014063c
    ldr r1,[r1]
    ldr r2,[r1,#16]
    mov r4,r1
    subs r4,r2
    sub.w r4,r4,#1152
    ldr r1,=0x23455432
    sub sp,#8
    str r1,[sp]
    mov r0,r4
    mov r1,sp
    movs r2,#4
    ldr r3,=0x001038a9
    blx r3
    add sp,#8
    cbz r0,write_failed
    ldr r1,[r4]
    ldr r2,=0x23455432
    cmp r1,r2
    bne write_failed
    movs r0,#0xe0
    b marker
write_failed:
    movs r0,#0xe1
marker:
    ldr r1,=0x2014065c
    str r0,[r1]
    pop {r0-r4,lr}
    ldr r12,=0x004d630d
    bx r12
.ltorg
