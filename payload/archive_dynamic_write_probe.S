/* Emulator-only dynamic Archive write probe for OS 7.1.0.4421.
 * Finds the free header through active and retired records, then writes one
 * guarded four-byte marker at free_header - 128. Never send to hardware.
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
    movs r7,#0              /* 0 wrote, 1 already, 2 OS, 3 chain,
                             * 4 occupied, 5 writer, 6 readback, 7 bounds */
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
scan:
    ldr r0,[r4]
    ldr r1,=0xffffffff
    cmp r0,r1
    beq found_free
    cmp r5,#64
    bhs bad_chain
    ldr r1,=0x23455432
    cmp r0,r1
    bne bad_chain
    ldrb r0,[r4,#4]
    cmp r0,#255
    beq advance
    cmp r0,#0
    bne bad_chain
advance:
    ldr r1,[r4,#16]
    cmp r1,#0
    beq bad_chain
    ldr r2,=0x00980000
    cmp r1,r2
    bhi bad_chain
    adds r1,#3
    bcs bad_chain
    bic r1,r1,#3
    adds r1,#44
    bcs bad_chain
    subs r4,r4,r1
    bcc bad_chain
    ldr r2,=0x00680000
    cmp r4,r2
    blo bad_chain
    adds r5,#1
    b scan
found_free:
    subs r6,r4,#128
    bcc bad_bounds
    ldr r0,=0x00680000
    cmp r6,r0
    blo bad_bounds
    ldr r0,[r6]
    ldr r1,=0x59445645   /* "EVDY" */
    cmp r0,r1
    beq already_written
    ldr r1,=0xffffffff
    cmp r0,r1
    bne occupied
    /* A stage may not claim a target merely because its first word is blank. */
    ldr r2,=4140
    subs r0,r4,r2
    bcc bad_bounds
    ldr r3,=0x00680000
    cmp r0,r3
    blo bad_bounds
    add.w r1,r4,#44
check_span:
    ldrb r2,[r0],#1
    cmp r2,#255
    bne occupied
    cmp r0,r1
    blo check_span
    mov r0,r6
    adr r1,marker
    movs r2,#4
    ldr r3,=0x001038a9
    blx r3
    cmp r0,#0
    beq write_failed
    ldr r0,[r6]
    ldr r1,=0x59445645
    cmp r0,r1
    bne readback_failed
    b finish
already_written:
    /* A retry is complete only if the rest of this reserved span is blank. */
    ldr r2,=4140
    subs r0,r4,r2
    bcc bad_bounds
    ldr r3,=0x00680000
    cmp r0,r3
    blo bad_bounds
    add.w r1,r4,#44
already_span:
    cmp r0,r6
    blo already_check_erased
    add.w r2,r6,#4
    cmp r0,r2
    blo already_next
already_check_erased:
    ldrb r2,[r0]
    cmp r2,#255
    bne occupied
already_next:
    adds r0,#1
    cmp r0,r1
    blo already_span
    movs r7,#1
    b finish
wrong_os:
    movs r7,#2
    b finish
bad_chain:
    movs r7,#3
    b finish
occupied:
    movs r7,#4
    b finish
write_failed:
    movs r7,#5
    b finish
readback_failed:
    movs r7,#6
    b finish
bad_bounds:
    movs r7,#7
finish:
    adr r0,result
    str r7,[r0]
    str r6,[r0,#4]
    movs r0,#85
    pop {r4-r7,pc}
.align 2
marker:
    .ascii "EVDY"
.ltorg
.org 320
result:
    .word 0,0
