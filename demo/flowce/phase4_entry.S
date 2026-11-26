.syntax unified
.thumb
.section .text.evo_entry, "ax", %progbits
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    push {r0-r6, lr}
    mov r4, sp
    cmp r0, #0
    beq pass_original
    ldrb r2, [r0]
    cbnz r2, pass_original
    ldrh r2, [r0, #2]
    ldr r3, =0xe0c8
    cmp r2, r3
    beq quit_original
    movs r5, #0
    b call_app
pass_original:
    ldr r2, [r4, #8]
    ldr r3, [r4, #12]
    ldr r12, =0x006743dd
    blx r12
    mov r5, r0
call_app:
    ldr r0, [r4]
    ldr r1, [r4, #4]
    ldr sp, =0x200abef0
    bl evo_app_main
    mov sp, r4
    mov r0, r5
    add sp, #16
    pop {r4-r6, lr}
    bx lr
quit_original:
    ldr r2, [r4, #8]
    ldr r3, [r4, #12]
    add sp, #16
    pop {r4-r6, lr}
    ldr r3, =0x006743dd
    bx r3
.ltorg
