.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
#ifdef EVO_GC_REFRESH_INLINE
    push {r0-r7}
#else
    push {r0-r4}
#endif
    ldr r0,=0x20140500
    ldr r1,[r0]
    adds r1,#1
    str r1,[r0]
#ifdef EVO_GC_REFRESH_INLINE
#include "archive_gc_refresh_inline.inc"
    push {lr}
#ifdef EVO_HOME18_GUEST
    ldr r0,=0x20141821
#else
    ldr r0,=0x20140541
#endif
    blx r0
    pop {lr}
#endif
#ifdef EVO_RESTORE_TICK_CODE
    /* Disposable emulator experiment. Calling the OS restore API from an
     * interrupt is unvalidated and must not enter a hardware package. */
    ldr r0,=0x2014065c
    ldr r1,[r0]
    cmp r1,#0
    bne tick_restore_skip
    ldr r1,=0x200a74f0
    ldrh r1,[r1]
    cmp r1,#17
    bne tick_restore_skip
    ldr r1,=0x200e6508
    ldrh r1,[r1]
    cmp r1,#17
    bne tick_restore_skip
    movs r1,#1
    str r1,[r0]
    push {lr}
    ldr r1,=EVO_RESTORE_TICK_CODE
    blx r1
    pop {lr}
    ldr r1,=0x2014065c
    str r0,[r1]
tick_restore_skip:
#endif
#ifdef EVO_HOME_FIRST_TILE_WRAPPER
    /* Emulator-only handoff: replace the first Home icon callback with a
     * thread-context wrapper after the grid has been built. */
    ldr r0,=0x200a74f0
    ldrh r1,[r0]
    cmp r1,#17
    bne first_tile_skip
    ldr r0,=0x200e6508
    ldrh r1,[r0]
    cmp r1,#17
    bne first_tile_skip
    ldr r0,=0x2014065c
    ldr r1,[r0]
    cmp r1,#0
    bne first_tile_skip
    ldr r0,=0x200e638c
    ldr r1,[r0]
    ldr r2,=0x004d630d
    cmp r1,r2
    bne first_tile_skip
    ldr r1,=EVO_HOME_FIRST_TILE_WRAPPER
    str r1,[r0]
    ldr r0,=0x200a73dc
    str r1,[r0]
first_tile_skip:
#endif
    ldr r0,=0x200a74f0
    ldrh r1,[r0]
#ifdef EVO_HOME_RESTORE_15
    cmp r1,#15
    beq restore_two
#endif
    cmp r1,#16
    bne chain
    ldr r1,=0x200e6508
    ldrh r2,[r1]
    cmp r2,#16
    bne chain
#ifdef EVO_HOME_RESTORE_15
    movs r6,#1
    b append_last
restore_two:
    ldr r1,=0x200e6508
    ldrh r2,[r1]
    cmp r2,#15
    bne chain
    ldr r1,=0x200e650c
    ldr r2,[r1]
    ldr r3,=0x00040003
    cmp r2,r3
    bne chain
    /* Python's Home rebuild moved Help into the last stock slot. Keep it
     * behind SmartPad, then reconstruct SmartPad from the pinned OS layout. */
    ldr r2,=0x200a74b0
    ldr r3,[r2,#4]
    ldr r4,=0xe1730dfa
    cmp r3,r4
    bne chain
    ldr r3,[r2,#8]
    cmp r3,#1
    bne chain
    /* The Python exit rebuild also clears SmartPad's copied RAM image.
     * Check the active Archive source before recreating that image. */
    ldr r1,=0x2014063c
    ldr r2,[r1]
    lsrs r3,r2,#20
    cmp r3,#15
    bne chain
    ldr r3,[r2]
    ldr r4,=0x23455432
    cmp r3,r4
    bne chain
    ldrb r3,[r2,#4]
    cmp r3,#255
    bne chain
    ldr r3,[r2,#28]
    ldr r4,=0xe802e806
    cmp r3,r4
    bne chain
    ldr r3,[r2,#16]
    ldr r4,=4096
    cmp r3,r4
    bne chain
    subs r2,r2,r3
    add.w r2,r2,#1536
    ldr r3,[r2]
    ldr r4,=0x96f3b83d
    cmp r3,r4
    bne chain
    ldr r1,=0x20150000
    movw r3,#384
reload_smartpad:
    ldr r4,[r2],#4
    str r4,[r1],#4
    subs r3,#1
    bne reload_smartpad
    ldr r2,=0x200a74b0
    ldr r1,=0x200a74c0
    movs r3,#4
shift_help:
    ldr r4,[r2],#4
    str r4,[r1],#4
    subs r3,#1
    bne shift_help
    ldr r2,=0x200a74b0
    ldr r4,=0x00552f50
    str r4,[r2]
    ldr r4,=0xe0d50df8
    str r4,[r2,#4]
    ldr r4,=0x00810001
    str r4,[r2,#8]
    ldr r4,=0x004d7705
    str r4,[r2,#12]
    movs r6,#3
append_last:
#endif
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
#ifdef EVO_HOME_RESTORE_15
    cmp r6,#3
    bne copy_only_last
    ldr r1,=0x200a74b0
    ldr r2,=0x200e6460
    movs r3,#12
    b copy_grid
copy_only_last:
#endif
    ldr r1,=0x200a74d0
    ldr r2,=0x200e6480
    movs r3,#4
copy_grid:
    ldr r4,[r1],#4
    str r4,[r2],#4
    subs r3,#1
    bne copy_grid
#ifdef EVO_HOME_ICON_PROVIDER_RAM
    ldr r4,=EVO_HOME_ICON_PROVIDER_RAM
    ldr r4,[r4]
    str r4,[r2,#-4]
#elif defined(EVO_HOME_ICON_PROVIDER)
    /* The copied grid descriptor's final word is the icon provider. */
    ldr r4,=EVO_HOME_ICON_PROVIDER
    str r4,[r2,#-4]
#endif
#ifdef EVO_HOME18_GUEST
    /* Guest-only experiment: alias launcher index 0 in the next bounded
     * descriptor, then expose a five-row grid with two final-row tiles. */
    ldr r1,=0x200a74d0
    ldr r2,=0x200a74e0
    movs r3,#4
home18_source:
    ldr r4,[r1],#4
    str r4,[r2],#4
    subs r3,#1
    bne home18_source
    ldr r1,=0x200e6480
    ldr r2,=0x200e6490
    movs r3,#4
home18_grid:
    ldr r4,[r1],#4
    str r4,[r2],#4
    subs r3,#1
    bne home18_grid
    ldr r4,=0x20141811
    str r4,[r2,#-4]
    ldr r1,=0x200a74f0
    movs r4,#18
    strh r4,[r1]
    ldr r1,=0x200e6508
    strh r4,[r1]
    ldr r4,=0x00050002
    str r4,[r1,#4]
#else
    ldr r1,=0x200e6508
    movs r4,#17
    strh r4,[r1]
    ldr r4,=0x00050001
    str r4,[r1,#4]
#endif
    ldr r1,=0x200a7f98
    ldr r2,=0x2012a000
    str r2,[r1]
chain:
#ifdef EVO_HOME18_GUEST
    /* Remember the focus before Home clears the grid on index-0 launch. */
    ldr r0,=0x200e6508
    ldrh r1,[r0]
    cmp r1,#18
    bne home18_latch_done
    ldr r0,=0x200e650c
    ldr r1,[r0]
    ldr r2,=0x00050002
    cmp r1,r2
    bne home18_latch_done
    ldr r0,=0x200e6504
    ldrh r1,[r0]
    cmp r1,#16
    beq home18_capture
    cmp r1,#17
    beq home18_capture
    /* Clear stale focus while Home is still live. Once Home tears down the
     * grid, the count/shape guard above keeps the last origin intact. */
    movs r1,#0
home18_capture:
    ldr r0,=0x2014050c
    str r1,[r0]
home18_latch_done:
#endif
#ifdef EVO_GC_REFRESH_INLINE
    pop {r0-r7}
#else
    pop {r0-r4}
#endif
    /* LDR pc uses a word-aligned PC; added icon code can shift this tail. */
    .align 2
    ldr.w pc,[pc,#0]
    .word 0x00100711


