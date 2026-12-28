/* Read post-boot App launchers and Home counts on OS 7.1.0.4421.
 * Writes result words only inside this SRAM payload. No flash writes.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4,lr}
    adr r4,result
    ldr r0,=0x00fc2714
    ldr r1,[r0]
    str r1,[r4]
    ldr r0,=0x00fc396c
    ldr r1,[r0]
    str r1,[r4,#4]
    ldr r0,=0x200a75c0
    ldr r1,[r0]
    str r1,[r4,#8]
    ldr r1,[r0,#32]
    str r1,[r4,#12]
    ldr r0,=0x200a74f0
    ldrh r1,[r0]
    str r1,[r4,#16]
    ldr r0,=0x200e6508
    ldrh r1,[r0]
    str r1,[r4,#20]
    ldr r0,=0xe000ed08
    ldr r1,[r0]
    str r1,[r4,#24]
    ldr r0,=0x20140500
    ldr r1,[r0]
    str r1,[r4,#28]
    movs r0,#85
    pop {r4,pc}
.org 256
result:
    .space 32
