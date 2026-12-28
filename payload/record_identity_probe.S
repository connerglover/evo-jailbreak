/* Read metadata and a second data slice from the retired Archive record.
 * The only stores are to this payload's SRAM result area.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
#ifndef EVO_RECORD_HEADER
#define EVO_RECORD_HEADER 0x00fc41b8
#endif
#ifndef EVO_RECORD_LENGTH
#define EVO_RECORD_LENGTH 500
#endif
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r6,lr}
    ldr r4,=EVO_RECORD_HEADER
    ldr r0,[r4]
    ldr r1,=0x23455432
    cmp r0,r1
    bne invalid
    ldrb r0,[r4,#4]
    cmp r0,#0
    bne invalid
    ldr r0,[r4,#16]
    ldr r1,=EVO_RECORD_LENGTH
    cmp r0,r1
    bne invalid
    adr r5,result
    ldr r0,[r4,#8]
    str r0,[r5]
    ldr r0,[r4,#12]
    str r0,[r5,#4]
    ldr r0,[r4,#20]
    str r0,[r5,#8]
    ldr r0,[r4,#24]
    str r0,[r5,#12]
    ldr r0,[r4,#28]
    str r0,[r5,#16]
    ldr r0,[r4,#32]
    str r0,[r5,#20]
    ldr r0,=EVO_RECORD_LENGTH
    subs r4,r4,r0
    add.w r4,r4,#32
    add.w r5,r5,#24
    movs r6,#32
copy_next:
    ldrb r0,[r4],#1
    strb r0,[r5],#1
    subs r6,#1
    bne copy_next
    movs r0,#85
    pop {r4-r6,pc}
invalid:
    movs r0,#93
    pop {r4-r6,pc}
.org 256
result:
    .space 56
