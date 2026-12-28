.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {r0-r4}
    ldr r0,=0x20140500
    ldr r1,[r0]
    adds r1,#1
    str r1,[r0]
    ldr r0,=0x200a74f0
    ldrh r1,[r0]
    cmp r1,#16
    bne chain
    ldr r1,=0x200e6508
    ldrh r2,[r1]
    cmp r2,#16
    bne chain
    ldr r1,=0x200a74d0
    /* Home can rebuild its 16-item source and grid while leaving a stale
     * word in the seventeenth source slot after an App exits. The two item
     * counts gate the rewrite; do not treat that stale word as a live tile. */
    ldr r2,=0x200a74b0
    movs r3,#4
copy_next:
    ldr r4,[r2],#4
    str r4,[r1],#4
    subs r3,#1
    bne copy_next
    ldr r4,=0x00010001
    str r4,[r1,#-8]
    ldr r4,=0xe0d554ab
    str r4,[r1,#-12]
    movs r4,#17
    strh r4,[r0]
    ldr r1,=0x200a74d0
    ldr r2,=0x200e6480
    movs r3,#4
copy_grid:
    ldr r4,[r1],#4
    str r4,[r2],#4
    subs r3,#1
    bne copy_grid
#ifdef EVO_HOME_ICON_PROVIDER
    /* The copied grid descriptor's final word is the icon provider. */
    ldr r4,=EVO_HOME_ICON_PROVIDER
    str r4,[r2,#-4]
#endif
    ldr r1,=0x200e6508
    movs r4,#17
    strh r4,[r1]
    ldr r4,=0x00050001
    str r4,[r1,#4]
    ldr r1,=0x200a7f98
    ldr r2,=0x2012a000
    str r2,[r1]
chain:
    pop {r0-r4}
    /* LDR pc uses a word-aligned PC; added icon code can shift this tail. */
    .align 2
    ldr.w pc,[pc,#0]
    .word 0x00100711


