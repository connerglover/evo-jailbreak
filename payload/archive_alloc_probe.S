/* Probe the firmware Archive allocator through the existing native entry.
 * The requested size is deliberately outside Archive capacity. Emulator only.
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
    movs r0,#19
    adr r1,var_name
    movs r2,#14
    ldr r3,=0xfffffff0
    ldr r4,=0x0044bcc7
    blx r4
    cmp r0,#0
    ite eq
    moveq r0,#85
    movne r0,#87
    add sp,#28
    pop {r4-r7,pc}
.align 2
var_name:
    .hword 0xe800,0xe80b,0xe80b,0xe80e,0xe802,0xe401,0xe401
