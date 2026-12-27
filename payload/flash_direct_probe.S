/* Emulator-only: call the lower flash writer directly at an erased address
 * outside Archive. Never send this probe to a physical calculator.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4,lr}
    ldr r0,=0x0067f000
    adr r1,marker
    movs r2,#4
    ldr r4,=0x001038a9
    blx r4
    cmp r0,#0
    ite ne
    movne r0,#85
    moveq r0,#87
    pop {r4,pc}
.align 2
marker:
    .ascii "EVOD"
