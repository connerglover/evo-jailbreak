/* Retire the two Archive records installed for ARCHIVE 42 0 10 16531352.
 * Restore the stock vector first, so SysTick cannot execute Archive code
 * while these record status bytes are programmed. OS 7.1.0.4421 only.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r4,lr}
    sub sp,#8
    ldr r0,=0x00382504
    ldr r1,[r0]
    ldr r2,=0xf0002500
    cmp r1,r2
    bne wrong_os
    ldr r0,=0x00fc396c   /* BOOTMARK Archive header. */
    ldr r1,[r0]
    ldr r2,=0x23455432
    cmp r1,r2
    bne wrong_layout
    ldrb r1,[r0,#4]
    cmp r1,#0xff
    bne wrong_layout
    ldr r1,[r0,#16]
    cmp r1,#512
    bne wrong_layout
    ldr r0,=0x00fc3780
    ldr r1,[r0]
    ldr r2,=0x544f4f42 /* BOOT */
    cmp r1,r2
    bne wrong_layout
    ldr r0,=0x00fc3f98   /* APPIMG Archive header. */
    ldr r1,[r0]
    ldr r2,=0x23455432
    cmp r1,r2
    bne wrong_layout
    ldrb r1,[r0,#4]
    cmp r1,#0xff
    bne wrong_layout
    ldr r1,[r0,#16]
    cmp r1,#1536
    bne wrong_layout
    ldr r0,=0x00fc39ac
    ldr r1,[r0]
    ldr r2,=0x49505041 /* APPI */
    cmp r1,r2
    bne wrong_layout
    /* Leave the currently running Python app on the stock SysTick handler
     * before retiring either code-bearing Archive record. */
    cpsid i
    ldr r0,=0xe000ed08
    ldr r1,=0x00100400
    str r1,[r0]
    dsb
    isb
    cpsie i
    ldr r4,=0x001038a9
    ldr r0,=0x00fc3970
    ldr r1,[r0]
    bic r1,r1,#0xff
    str r1,[sp]
    mov r1,sp
    movs r2,#4
    blx r4
    cbz r0,failed
    ldr r0,=0x00fc3970
    ldrb r0,[r0]
    cbnz r0,failed
    ldr r0,=0x00fc3f9c
    ldr r1,[r0]
    bic r1,r1,#0xff
    str r1,[sp]
    mov r1,sp
    movs r2,#4
    blx r4
    cbz r0,failed
    ldr r0,=0x00fc3f9c
    ldrb r0,[r0]
    cbnz r0,failed
    movs r0,#85        /* NATIVE 42: both records retired. */
    b done
wrong_os:
    movs r0,#89
    b done
wrong_layout:
    movs r0,#93
    b done
failed:
    movs r0,#87
done:
    add sp,#8
    pop {r4,pc}
