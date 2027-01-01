/* RAM-resident Home wrapper dispatching to the read-only E extension. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r0-r3,lr}
    ldr r0,=0x2014063c
    ldr r0,[r0]
    ldr r1,[r0,#16]
    subs r0,r1
    movw r1,#6912
    add r0,r1
    adds r0,#1
    blx r0
    ldr r1,=0x2014065c
    str r0,[r1]
    pop {r0-r3,lr}
    ldr r12,=0x004d630d
    bx r12
.ltorg
