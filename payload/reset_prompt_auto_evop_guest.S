/* Emulator candidate: queue prompt Enter, then launch EVOP once from Home.
 * The Archive-helper build is installed through guarded guest stages.
 * UI and framebuffer values are pinned to the OS 7.1.0.4421 guest layout.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
#ifndef EVO_EVCOMP_LENGTH
#define EVO_EVCOMP_LENGTH 1340
#endif
#ifndef EVO_GCFIXC_LENGTH
#define EVO_GCFIXC_LENGTH 7168
#endif
#ifndef EVO_PROMPT_BANK
.global evo_entry
.type evo_entry,%function
.thumb_func
#endif
evo_entry:
    push.w {r0-r6,lr}
    ldr r0,=0x20140e80
    ldrb r1,[r0]
    cmp r1,#1
    beq.w home_phase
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
    ldr r4,=EVO_GCFIXC_LENGTH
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
    pop.w {r0-r6,lr}
#ifdef EVO_PROMPT_ARCHIVE_HELPER
    bx lr
#else
    ldr.w pc,=0x20140801
#endif
home_phase:
    ldr r0,=0x20140f80
    ldrb r1,[r0]
    cmp r1,#0
    bne chain
    /* The prompt was dismissed and Home's vector and input queue are live. */
    ldr r2,=0x2014003c
    ldr r2,[r2]
    ldr r3,=0x20140801
    cmp r2,r3
    bne chain
    ldr r2,=0x200547f4
    ldrh r3,[r2]
    ldr r4,=0x04e0
    cmp r3,r4
    beq chain
    ldr r2,=0x20013280
    ldr r2,[r2]
    cmp r2,#0
    beq chain
    ldrb r3,[r2]
    cmp r3,#250
    bne chain
    /* The one-use marker must still be consumed, not completed. */
    ldr r2,=0x2014063c
    ldr r2,[r2]
    adds r2,#100
    subs r2,#7
    ldrb r3,[r2]
    cmp r3,#48
    bne chain
    /* Find one exact active EVCOMP Python record at any Archive address. */
    ldr r5,=0x00ffffd4
    movs r6,#96
    movs r4,#0
archive_scan:
    ldr r3,[r5]
    ldr r2,=0xffffffff
    cmp r3,r2
    beq archive_end
    ldr r2,=0x23455432
    cmp r3,r2
    bne chain
    ldr r3,[r5,#16]
    ldr r2,=EVO_EVCOMP_LENGTH
    cmp r3,r2
    bne archive_next
    ldrb r3,[r5,#4]
    cmp r3,#255
    bne archive_next
    ldr r3,[r5,#12]
    cmp r3,#17
    bne archive_next
    ldr r3,[r5,#24]
    cmp r3,#12
    bne archive_next
    ldr r3,[r5,#28]
    ldr r2,=0xe815e804
    cmp r3,r2
    bne archive_next
    ldr r3,[r5,#32]
    ldr r2,=0xe80ee802
    cmp r3,r2
    bne archive_next
    ldr r3,[r5,#36]
    ldr r2,=0xe80fe80c
    cmp r3,r2
    bne archive_next
    adds r4,#1
    cmp r4,#1
    bne chain
    b archive_next
archive_next:
    ldr r3,[r5,#16]
    ldr r2,=0x00680000
    subs r2,r5,r2
    subs r2,#44
    cmp r3,r2
    bhi chain
    adds r3,#3
    bcc archive_size_nowrap
    b chain
archive_size_nowrap:
    bic r3,r3,#3
    adds r3,#44
    subs r5,r3
    ldr r2,=0x00680000
    cmp r5,r2
    blo chain
    subs r6,#1
    bne archive_scan
    b chain
archive_end:
    cmp r4,#1
    bne chain
archive_ready:
    ldr r0,=0x20140f80
    movs r1,#1
    strb r1,[r0]
    movs r4,#4
home_down:
    adr.w r0,down_event
    ldr r2,=0x0010a531
    blx r2
    subs r4,#1
    bne home_down
    adr.w r0,enter_event
    ldr r2,=0x0010a531
    blx r2
    b chain
    .balign 4
down_event:
    .byte 1,0,0,0, 1,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0xc3,0x9f,0x05,0x0f, 0,0,0,0, 1,0,0,0
enter_event:
    .byte 1,0,0,0, 9,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0
    .byte 0xc3,0x9f,0x05,0x0f, 0,0,0,0, 1,0,0,0
