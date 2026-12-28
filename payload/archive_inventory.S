/* Read up to 32 Archive headers into this payload's SRAM result array.
 * No flash writer is called. OS 7.1.0.4421 only.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r7,lr}
    ldr r4,=0x00ffffd4
    movs r5,#0
    movs r6,#0
    adr r7,result
    adds r7,#16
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
next_header:
    ldr r0,[r4]
    ldr r1,=0x23455432
    cmp r0,r1
    bne end_chain
    cmp r5,#32
    bhs bad_bounds
    str r4,[r7],#4
    mov r1,r4
    movs r2,#44
copy_header:
    ldrb r3,[r1],#1
    strb r3,[r7],#1
    subs r2,#1
    bne copy_header
    ldrb r0,[r4,#4]
    cmp r0,#255
    bne inactive_record
    adds r5,#1
    ldr r0,[r4,#16]
    cmp r0,#32
    blo bad_bounds
    ldr r1,=0x00980000
    cmp r0,r1
    bhi bad_bounds
    adds r0,#3
    bcs bad_bounds
    bic r0,r0,#3
    adds r0,#44
    bcs bad_bounds
    subs r4,r4,r0
    bcc bad_bounds
    ldr r1,=0x00680000
    cmp r4,r1
    blo bad_bounds
    b next_header
end_chain:
    ldr r1,=0xffffffff
    cmp r0,r1
    beq finish
    movs r6,#3
    b finish
inactive_record:
    movs r6,#5
    b finish
wrong_os:
    movs r6,#1
    b finish
bad_bounds:
    movs r6,#2
finish:
    adr r7,result
    str r5,[r7]
    str r4,[r7,#4]
    str r6,[r7,#8]
    movs r0,#85
    pop {r4-r7,pc}
.ltorg
.org 320
result:
    .space 1552
