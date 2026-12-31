/* Disposable-emulator SysTick shim. This is RAM-only and never packaged for
 * the physical installer. Capture the Home tile index before OS launch clears
 * the Home grid, then chain the existing resident SysTick handler. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r0-r3,lr}
    ldr r0,=0x200e6508
    ldrh r1,[r0]
    cmp r1,#18
    bne chain
    ldr r0,=0x200e650c
    ldr r1,[r0]
    ldr r2,=0x00050002
    cmp r1,r2
    bne chain
    ldr r0,=0x200e6504
    ldrh r1,[r0]
    cmp r1,#16
    beq capture
    cmp r1,#17
    bne chain
capture:
    ldr r0,=0x2014050c
    str r1,[r0]
chain:
    pop {r0-r3,lr}
    ldr.w pc,[pc,#0]
    .word 0x20140801
.ltorg
