/* FlowEVO OS 7.1.0.4421 Archive service diagnostic.
 *
 * This creates a fixed FLTMP list containing 42 and 17. It deliberately
 * uses the OS service table, not direct flash writes. It is a diagnostic,
 * not a general variable writer or a hardware installer.
 *
 * Service wrapper 0x44bcc6 creates a 36-byte record; 0x44bcbc writes its
 * eight-byte prefix and 28-byte list body. The arguments match the OS's
 * own Memory Management > Lists > Archive call sequence at 0x44df18-0x44df60.
 * Return values are encoded as MicroPython tagged small integers.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r7,lr}
    sub sp,#28
    movs r4,#8
    str r4,[sp,#0]
    movs r4,#0
    str r4,[sp,#4]
    str r4,[sp,#8]
    str r4,[sp,#12]
    str r4,[sp,#16]
    str r4,[sp,#20]
    movs r0,#6
    adr r1,var_name
    movs r2,#12
    movs r3,#28
    ldr r4,=0x0044bcc7
    blx r4
    cmp r0,#0
    bne archive_done
    adr r5,var_name
    movs r0,#6
    mov r1,r5
    movs r2,#12
    movs r3,#0
    adr r4,var_header
    str r4,[sp,#0]
    movs r4,#8
    str r4,[sp,#4]
    ldr r4,=0x0044bcbd
    blx r4
    cmp r0,#0
    bne archive_done
    movs r0,#6
    mov r1,r5
    movs r2,#12
    movs r3,#8
    adr r4,var_body
    str r4,[sp,#0]
    movs r4,#28
    str r4,[sp,#4]
    ldr r4,=0x0044bcbd
    blx r4
archive_done:
    lsls r0,r0,#1
    adds r0,#1
    add sp,#28
    pop {r4-r7,pc}
.align 2
var_name:
    .hword 0xe836,0xe805,0xe80b,0xe813,0xe80c,0xe80f
.align 2
var_header:
    .byte 0,0,0,0,2,6,0,0
var_body:
    .byte 2,1,2,0,8,0,0,0,0xe5,0,0x11,0,1,0,0x1f,0,0x2a,0,1,0,0x1f,0,0xd9,0,0,0,0,0
