/* Read 32 bytes from the older retired Archive record's data.
 * Writes only to this SRAM payload's result area.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
#ifndef EVO_RECORD_HEADER
#define EVO_RECORD_HEADER 0x00fc41b8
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
    bne done
    ldr r0,[r4,#16]
    cmp r0,#32
    blo done
    ldr r1,=0x00980000
    cmp r0,r1
    bhi done
    adds r0,#3
    bic r0,r0,#3
    subs r4,r4,r0
    adr r5,result
    movs r6,#32
copy_next:
    ldrb r0,[r4],#1
    strb r0,[r5],#1
    subs r6,#1
    bne copy_next
done:
    movs r0,#85
    pop {r4-r6,pc}
.org 256
result:
    .space 32
