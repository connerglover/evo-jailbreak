.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    ldr r0,=EVO_HOME_ICON_ASSET
    bx lr
.ltorg
