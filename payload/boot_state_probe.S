/* Read the installed Archive headers and post-boot launcher state.
 * Pinned to the owner's reported ten-record placement on OS 7.1.0.4421.
 * Writes result words only inside this SRAM payload.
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
    ldr r0,=0x00fc3f98   /* APPIMG header. */
    ldr r1,[r0]
    str r1,[r4]
    ldr r0,=0x00fc396c   /* BOOTMARK header. */
    ldr r1,[r0]
    str r1,[r4,#4]
    ldr r0,=0x200a75c0   /* Extra App launcher slot. */
    ldr r1,[r0]
    str r1,[r4,#8]
    ldr r0,=0xe000ed08   /* Active vector-table base. */
    ldr r1,[r0]
    str r1,[r4,#12]
    movs r0,#85
    pop {r4,pc}
.org 256
result:
    .word 0,0,0,0
