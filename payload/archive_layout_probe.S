/* Read the Archive record chain on OS 7.1.0.4421.
 * Writes only to the result words inside this SRAM payload. No flash writes.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
#ifndef EVO_PROBE_SPAN
#define EVO_PROBE_SPAN 2092
#endif
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r7,lr}
    ldr r4,=0x00ffffd4
    movs r5,#0              /* physical headers above the next free slot */
    movs r6,#0              /* status: 0 good, 1 OS, 2 bounds, 3 header, 4 range, 5 retired */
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
    ldr r1,=0x23455432     /* bytes "2TE#" */
    cmp r0,r1
    bne end_chain
    ldrb r2,[r4,#4]
    cmp r2,#0xff
    bne inactive_record
    adds r5,#1
    cmp r5,#64
    bhi bad_bounds
    ldr r1,[r4,#16]
    cmp r1,#32
    blo bad_bounds
    ldr r2,=0x00980000
    cmp r1,r2
    bhi bad_bounds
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
    beq check_target
    movs r6,#3
    b finish
check_target:
    /* Holder data, 44-byte boot header and 512-byte boot data. The loop
     * includes the holder's 44-byte header at the upper end. */
    ldr r1,=EVO_PROBE_SPAN
    subs r0,r4,r1
    bcc bad_bounds
    ldr r1,=0x00680000
    cmp r0,r1
    blo bad_bounds
    add.w r1,r4,#44
check_byte:
    ldrb r2,[r0],#1
    cmp r2,#0xff
    bne target_occupied
    cmp r0,r1
    blo check_byte
    b finish
target_occupied:
    movs r6,#4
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
    adr r3,result
    str r5,[r3]
    str r4,[r3,#4]
    str r6,[r3,#8]
    movs r0,#85             /* MicroPython tagged integer 42 */
    pop {r4-r7,pc}

.org 256
result:
    .word 0,0,0
