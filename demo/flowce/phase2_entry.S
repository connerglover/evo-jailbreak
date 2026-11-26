.syntax unified
.thumb
.section .text.evo_entry, "ax", %progbits
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    push {r0-r4, lr}
    mov r4, sp
    ldr sp, =0x200abef0
    bl evo_app_main
    mov sp, r4
    pop {r0-r4, lr}
    ldr r12, =0x006743dd
    bx r12
.ltorg
