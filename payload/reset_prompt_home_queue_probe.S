/* Disposable guest RAM probe: enqueue four Down keys and Enter once. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push.w {r0-r4,lr}
    ldr r4,=0x20140f80
    ldrb r0,[r4]
    cbnz r0,chain
    movs r0,#1
    strb r0,[r4]
    movs r4,#4
down_loop:
    adr.w r0,down_event
    ldr r2,=0x0010a531
    blx r2
    subs r4,#1
    bne down_loop
    adr.w r0,enter_event
    ldr r2,=0x0010a531
    blx r2
chain:
    pop.w {r0-r4,lr}
    ldr.w pc,=0x20140801
.balign 4
down_event:
    .byte 1,0,0,0, 1,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0xc3,0x9f,0x05,0x0f, 0,0,0,0, 1,0,0,0
enter_event:
    .byte 1,0,0,0, 9,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0xc3,0x9f,0x05,0x0f, 0,0,0,0, 1,0,0,0
.ltorg
