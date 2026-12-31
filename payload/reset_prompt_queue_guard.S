/* Emulator candidate: queue one Enter after a consumed EVRST Reset RAM.
 * The Archive-helper build is installed through the guarded guest stages.
 * UI and framebuffer values are pinned to the OS 7.1.0.4421 guest layout.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push.w {r0-r4,lr}
    ldr r0,=0x20140e80
    ldrb r1,[r0]
    cmp r1,#0
    bne chain
    /* Home is not yet built, but the prompt's UI callback is registered. */
    ldr r2,=0x200a74f0
    ldrh r2,[r2]
    cmp r2,#0
    bne chain
    ldr r2,=0x200a846c
    ldr r2,[r2]
    ldr r3,=0x00555884
    cmp r2,r3
    bne chain
    ldr r2,=0x0055588c
    ldr r2,[r2]
    ldr r3,=0x00481739
    cmp r2,r3
    bne chain
    /* Check that the OS input queue has been created. */
    ldr r2,=0x20013280
    ldr r2,[r2]
    cbz r2,chain
    ldrb r3,[r2]
    cmp r3,#250
    bne chain
    /* GCFIXC and adjacent EVRST must be active with the consumed bit. */
    ldr r2,=0x2014063c
    ldr r2,[r2]
    cbz r2,chain
    ldr r3,[r2]
    ldr r4,=0x23455432
    cmp r3,r4
    bne chain
    ldrb r3,[r2,#4]
    cmp r3,#255
    bne chain
    ldr r3,[r2,#16]
#ifdef EVO_PROMPT_ARCHIVE_HELPER
    ldr r4,=6400
#else
    ldr r4,=6144
#endif
    cmp r3,r4
    bne chain
#ifdef EVO_PROMPT_ARCHIVE_HELPER
    /* EVRST is the immediately older Archive record, 100 bytes above us. */
    adds r2,#100
#else
    ldr r4,=6188
    subs r2,r2,r4
#endif
    ldr r3,[r2]
    ldr r4,=0x23455432
    cmp r3,r4
    bne chain
    ldrb r3,[r2,#4]
    cmp r3,#255
    bne chain
    ldr r3,[r2,#16]
    cmp r3,#56
    bne chain
    ldr r3,[r2,#28]
    ldr r4,=0xe815e804
    cmp r3,r4
    bne chain
    subs r2,#7
    ldrb r3,[r2]
    cmp r3,#48
    bne chain
    /* The UI listener also exists during ordinary cold startup. Wait until
     * the green RAM Cleared glyph has rendered before posting its Enter. */
    ldr r2,=0x200547f4
    ldrh r3,[r2]
    ldr r4,=0x04e0
    cmp r3,r4
    bne chain
    movs r1,#1
    strb r1,[r0]
    adr.w r0,enter_event
    ldr r1,=0x0010a531
    blx r1
chain:
    pop.w {r0-r4,lr}
#ifdef EVO_PROMPT_ARCHIVE_HELPER
    bx lr
#else
    ldr.w pc,=0x20140801
#endif
    .balign 4
enter_event:
    .byte 1,0,0,0, 9,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0xc3,0x9f,0x05,0x0f, 0,0,0,0, 1,0,0,0
