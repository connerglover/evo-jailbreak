/* Entered by the boot-time Archive constructor's error unwind.
 * Restore the handler slot and registers needed by OS 7.1.0.4421, then let
 * the OS skip the malformed record and continue to Home. Emulator only.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    movs r1,#85
    mov ip,r1
    movs r0,#1
    movs r1,#3
    mov r8,r1
    ldr r3,=0x003824e1
    str r3,[sp,#32]
    mov lr,r3
    bx r3
