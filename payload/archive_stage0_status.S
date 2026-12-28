/* Read sixteen 256-byte blocks at the first EvoColor stage target.
 * Writes hash results only to this SRAM payload. OS 7.1.0.4421 only.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r7,lr}
    ldr r0,=0x00382504
    ldr r1,[r0]
    ldr r2,=0xf0002500
    cmp r1,r2
    bne wrong_os
    ldr r0,=0x00384a5c
    ldr r1,[r0]
    ldr r2,=0xb08db5f0
    cmp r1,r2
    bne wrong_os
    ldr r4,=0x00fc2740
    adr r5,result
    movs r6,#16
next_block:
    movs r0,#0
    ldr r1,=0x811c9dc5
    ldr r3,=0x01000193
next_byte:
    ldrb r2,[r4],#1
    eor r1,r1,r2
    muls r1,r3
    adds r0,#1
    cmp r0,#256
    blo next_byte
    str r1,[r5],#4
    subs r6,#1
    bne next_block
    movs r0,#85
    pop {r4-r7,pc}
wrong_os:
    movs r0,#89
    pop {r4-r7,pc}
.ltorg
.org 256
result:
    .space 64
