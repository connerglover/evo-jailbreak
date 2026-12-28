/* Hash the payload bytes of up to 20 Archive records into SRAM.
 * Excludes each record's eight-byte internal prefix, matching WebTILP data.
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
    adds r7,#12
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
    cmp r5,#20
    bhs bad_bounds
    ldrb r0,[r4,#4]
    cmp r0,#255
    bne inactive_record
    ldr r1,[r4,#16]
    cmp r1,#8
    blo bad_bounds
    ldr r2,=0x00980000
    cmp r1,r2
    bhi bad_bounds
    adds r2,r1,#3
    bcs bad_bounds
    bic r2,r2,#3
    subs r0,r4,r2
    bcc bad_bounds
    ldr r2,=0x00680000
    cmp r0,r2
    blo bad_bounds
    adds r0,#8
    subs r1,#8
    ldr r2,=0x811c9dc5
    ldr r3,=0x01000193
    cbz r1,hash_done
hash_byte:
    ldrb r12,[r0],#1
    eor r2,r2,r12
    muls r2,r3
    subs r1,#1
    bne hash_byte
hash_done:
    str r2,[r7],#4
    adds r5,#1
    ldr r1,[r4,#16]
    adds r1,#3
    bcs bad_bounds
    bic r1,r1,#3
    adds r1,#44
    bcs bad_bounds
    subs r4,r4,r1
    bcc bad_bounds
    ldr r2,=0x00680000
    cmp r4,r2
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
    .space 92
