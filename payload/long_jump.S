.syntax unified
.thumb
.text
.global evo_entry
.thumb_func
evo_entry:
    b.w tail
    .space 32760, 0
tail:
    movs r0, #85
    bx lr
