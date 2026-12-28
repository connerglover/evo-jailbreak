/* Read the first retired Archive header and the two exploit headers.
 * Address is from the owner-reported ARCHIVE 42 5 9 16531896 result.
 * Writes only to result words inside this SRAM payload.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r6,lr}
    adr r6,result
    ldr r4,=0x00fc41b8
    ldr r0,[r4]
    str r0,[r6]
    ldrb r0,[r4,#4]
    str r0,[r6,#4]
    ldr r5,[r4,#16]
    str r5,[r6,#8]
    ldr r0,=0x00980000
    cmp r5,r0
    bhi invalid_length
    cmp r5,#32
    blo invalid_length
    adds r5,#3
    bic r5,r5,#3
    subs r0,r4,r5
    adds r0,#20
    ldr r1,[r0]
    str r1,[r6,#12]
    ldr r1,[r0,#4]
    str r1,[r6,#16]
invalid_length:
    ldr r0,=0x00fc3f9c
    ldrb r1,[r0]
    str r1,[r6,#20]
    ldr r0,=0x00fc3970
    ldrb r1,[r0]
    str r1,[r6,#24]
    movs r0,#85
    pop {r4-r6,pc}
.org 256
result:
    .word 0,0,0,0,0,0,0
