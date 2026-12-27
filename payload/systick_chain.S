/* Emulator control: count SysTick entries, then tail-chain the stock handler.
 * The probe places this code at 0x20140400 and a vector copy at 0x20140000.
 * This is not installed by the guest exploit or intended for hardware.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r0,r1}
    ldr r0,=0x20140500
    ldr r1,[r0]
    adds r1,#1
    str r1,[r0]
    pop {r0,r1}
    ldr.w pc,[pc,#0]
    .word 0x00100711
