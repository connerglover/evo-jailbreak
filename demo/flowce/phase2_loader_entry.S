.syntax unified
.thumb
.section .text.evo_entry, "ax", %progbits
.global evo_entry
.type evo_entry, %function
.thumb_func
evo_entry:
    push {r4, lr}
    bl loader_main
    pop {r4, pc}
