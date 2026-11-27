/* Diagnostic deletion of the scratch FESESS0 module on Evo OS 7.1.0.4421.
 * Delete is tested only against an isolated emulator flash. This is not a
 * complete replacement or recovery protocol and must not run on hardware.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4,lr}
    movs r0,#19
    adr r1,var_name
    movs r2,#14
    movs r3,#1
    ldr r4,=0x0044bcd1
    blx r4
    lsls r0,r0,#1
    adds r0,#1
    pop {r4,pc}
.align 2
var_name:
    .hword 0xe805,0xe804,0xe812,0xe804,0xe812,0xe812,0xe401
