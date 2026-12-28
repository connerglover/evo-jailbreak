/* Copy one retired 500-byte Archive record plus its 44-byte header into RAM.
 * All stores target this payload's result array. No flash writer is called.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4-r6,lr}
    ldr r4,=0x00fc41b8
    ldr r0,[r4]
    ldr r1,=0x23455432
    cmp r0,r1
    bne invalid
    ldrb r0,[r4,#4]
    cmp r0,#0
    bne invalid
    ldr r0,[r4,#12]
    cmp r0,#10
    bne invalid
    ldr r0,[r4,#16]
    cmp r0,#500
    bne invalid
    sub.w r4,r4,#500
    adr r5,result
    ldr r6,=544
copy_next:
    ldrb r0,[r4],#1
    strb r0,[r5],#1
    subs r6,#1
    bne copy_next
    movs r0,#85
    pop {r4-r6,pc}
invalid:
    movs r0,#93
    pop {r4-r6,pc}
.org 256
result:
    .space 544
