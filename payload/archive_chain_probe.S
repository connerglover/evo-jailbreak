/* Bounded read-only Archive chain scan for OS 7.1.0.4421.
 * Counts active and retired records and returns the actual free header.
 * EVO_PROBE_SPAN may also require erased bytes below that header.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
#ifndef EVO_PROBE_SPAN
#define EVO_PROBE_SPAN 0
#endif
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r7,lr}
    ldr r4,=0x00ffffd4
    movs r5,#0              /* physical record count */
    movs r6,#0              /* active record count */
    movs r7,#0              /* status */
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
    beq check_span
    cmp r5,#64
    bhs too_many
    ldr r1,=0x23455432
    cmp r0,r1
    bne bad_header
    ldrb r0,[r4,#4]
    cmp r0,#255
    beq active
    cmp r0,#0
    bne bad_status
    b counted
active:
    adds r6,#1
counted:
    adds r5,#1
    ldr r1,[r4,#16]
    cmp r1,#0
    beq bad_bounds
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
    b scan
check_span:
    ldr r1,=EVO_PROBE_SPAN
    cmp r1,#0
    beq finish
    subs r0,r4,r1
    bcc bad_bounds
    ldr r2,=0x00680000
    cmp r0,r2
    blo bad_bounds
    add.w r1,r4,#44
check_byte:
    ldrb r2,[r0],#1
    cmp r2,#255
    bne target_occupied
    cmp r0,r1
    blo check_byte
    b finish
wrong_os:
    movs r7,#1
    b finish
bad_bounds:
    movs r7,#2
    b finish
bad_header:
    movs r7,#3
    b finish
target_occupied:
    movs r7,#4
    b finish
bad_status:
    movs r7,#5
    b finish
too_many:
    movs r7,#6
finish:
    adr r0,result
    str r5,[r0]
    str r6,[r0,#4]
    str r4,[r0,#8]
    str r7,[r0,#12]
    movs r0,#85             /* tagged integer 42 */
    pop {r4-r7,pc}
.ltorg
.org 320
result:
    .word 0,0,0,0
