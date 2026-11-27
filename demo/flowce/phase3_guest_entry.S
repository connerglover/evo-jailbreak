.syntax unified
.thumb
.section .text.evo_entry, "ax", %progbits
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    push {r0-r7, lr}
    mov r7, sp
    ldr sp, =0x2017fff0
    bl evo_guest_run
    mov sp, r7
    pop {r0-r7, lr}
    ldr r12, =0x006743dd
    bx r12
.ltorg
