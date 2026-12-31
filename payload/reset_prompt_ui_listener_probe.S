/* Disposable guest RAM listener wrapper; never install this in Archive. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push.w {r0-r4,lr}
    ldr r0,=0x20140f80
    ldr r1,[r0]
    adds r1,#1
    str r1,[r0]
    pop.w {r0-r4,lr}
    ldr.w pc,=0x00481739
.ltorg
