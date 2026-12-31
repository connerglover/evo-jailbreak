/* The boot hook refreshes this pointer after every Archive relocation. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
#ifdef EVO_RESTORE_PROVIDER_CODE
    /* Emulator experiment: run a late Home callback, then return the icon. */
    push {r4,lr}
    ldr r4,=0x20140630
    ldr r4,[r4]
    ldr r0,=EVO_RESTORE_PROVIDER_CODE
    blx r0
    ldr r1,=0x2014065c
    str r0,[r1]
    mov r0,r4
    pop {r4,pc}
#else
    ldr r1,=0x20140630
    ldr r0,[r1]
    bx lr
#endif
.ltorg

#ifdef EVO_HOME18_GUEST
/* The eighteenth Home descriptor has its own icon callback, but retains the
 * guarded index-0 launcher. This RAM asset is synthesized at each boot. */
.org 16
.global evo_icon_second
.type evo_icon_second,%function
.thumb_func
evo_icon_second:
    ldr r0,=0x20163800
    bx lr
.ltorg
#endif

/* Home decodes the icon only when the fifth row is built. Focus moves do not
 * call the provider again. Its landscape drawing buffer at 0x2006d800 is
 * repeatedly copied to the LCD's portrait framebuffer; recolor that source
 * buffer so subsequent redraws retain the focus color. The unchanged corner
 * and 17-tile grid gate this to Home. This code is copied to RAM before GC.
 */
#ifndef EVO_HOVER_CORNER
#define EVO_HOVER_CORNER 0x182d
#endif
#ifndef EVO_HOVER_SELECTED
#define EVO_HOVER_SELECTED 0x07ff
#endif
#ifndef EVO_HOVER_IDLE
#define EVO_HOVER_IDLE 0x035a
#endif
#ifndef EVO_HOVER_PALETTE_OFFSET
#define EVO_HOVER_PALETTE_OFFSET 12
#endif
#ifndef EVO_HOVER_SECOND_CORNER
#define EVO_HOVER_SECOND_CORNER EVO_HOVER_CORNER
#endif
#ifndef EVO_HOVER_SECOND_SELECTED
#define EVO_HOVER_SECOND_SELECTED 0x07e0
#endif
#ifndef EVO_HOVER_SECOND_IDLE
#define EVO_HOVER_SECOND_IDLE 0x03e0
#endif
#ifndef EVO_HOVER_SECOND_PALETTE_OFFSET
#define EVO_HOVER_SECOND_PALETTE_OFFSET 12
#endif
.org 32
.global evo_hover_draw
.type evo_hover_draw,%function
.thumb_func
evo_hover_draw:
#ifdef EVO_HOME18_GUEST
    ldr r0,=0x20140508
    ldr r1,[r0]
    adds r1,#1
    str r1,[r0]
    ldr r0,=0x200e6508
    ldrh r1,[r0]
    cmp r1,#18
    bne draw_done
    ldr r0,=0x200879ae
    ldrh r1,[r0]
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
    ldr r2,=0x20164800
    ldrh r2,[r2]
#else
    ldr r2,=EVO_HOVER_CORNER
#endif
    cmp r1,r2
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
    bne draw_restore
#else
    bne draw_done
#endif
    ldr r0,=0x20087a3a
    ldrh r1,[r0]
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
    ldr r2,=0x20164808
    ldrh r2,[r2]
#elif defined(EVO_HOME18_ASSETS_GUEST)
    ldr r2,=EVO_HOVER_SECOND_CORNER
#endif
    cmp r1,r2
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
    bne draw_restore
#else
    bne draw_done
#endif
    push {lr}
    ldr r1,=0x200e6504
    ldrh r7,[r1]
    /* The locale table uses one slot-0 title pointer. Switch its Home label
     * with focus while keeping the App-info callback's single identity. */
    ldr r0,=0x2013f2ac
    ldr r1,=0x20140640
    cmp r7,#17
    it eq
#ifdef EVO_HOME18_ASSETS_GUEST
    ldreq r1,=0x20164000
#else
    ldreq r1,=0x20163980
#endif
    str r1,[r0]
    ldr r0,=0x200879ae
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
    ldr r5,=0x20164800
    ldrh r1,[r5,#6]
    ldr r2,=0x20163000
    add r1,r2
    ldrh r2,[r5,#2]
    ldrh r3,[r5,#4]
#else
    ldr r1,=(0x20163000 + EVO_HOVER_PALETTE_OFFSET)
    ldr r2,=EVO_HOVER_SELECTED
    ldr r3,=EVO_HOVER_IDLE
#endif
    movs r4,#16
    bl repaint_icon
    ldr r0,=0x20087a3a
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
    ldr r5,=0x20164808
    ldrh r1,[r5,#6]
    ldr r2,=0x20163800
    add r1,r2
    ldrh r2,[r5,#2]
    ldrh r3,[r5,#4]
#else
    ldr r1,=(0x20163800 + EVO_HOVER_SECOND_PALETTE_OFFSET)
    ldr r2,=EVO_HOVER_SECOND_SELECTED
    ldr r3,=EVO_HOVER_SECOND_IDLE
#endif
    movs r4,#17
    bl repaint_icon
    pop {pc}
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
draw_restore:
    push {r0-r7,lr}
    sub sp,#4
    movs r0,#1
    ldr r1,=0x20164830
    ldr r1,[r1]
    blx r1
    add sp,#4
    pop {r0-r7,pc}
#endif
repaint_icon:
    cmp r7,r4
    ite eq
    moveq r5,r2
    movne r5,r3
    strh r5,[r1]
    movs r5,#64
repaint_row:
    movs r6,#64
repaint_pixel:
    ldrh r1,[r0]
    cmp r7,r4
    bne repaint_idle
    cmp r1,r3
    bne repaint_next
    strh r2,[r0]
    b repaint_next
repaint_idle:
    cmp r1,r2
    bne repaint_next
    strh r3,[r0]
repaint_next:
    adds r0,#2
    subs r6,#1
    bne repaint_pixel
    add.w r0,r0,#512
    subs r5,#1
    bne repaint_row
    bx lr
draw_done:
    bx lr
.ltorg
#else
    ldr r0,=0x20140508
    ldr r1,[r0]
    adds r1,#1
    str r1,[r0]
    mov r7,r1
    ldr r0,=0x200e6508
    ldrh r1,[r0]
#ifdef EVO_HOME18_GUEST
    cmp r1,#18
#else
    cmp r1,#17
#endif
    bne draw_done
    ldr r0,=0x200879ae   /* pixel (23,167): 0x2006d800 + 2*(167*320+23) */
    ldrh r1,[r0]
    ldr r2,=EVO_HOVER_CORNER
    cmp r1,r2
    bne draw_done
    ldr r1,=0x200e6504
    ldrh r1,[r1]
    ldr r2,=EVO_HOVER_SELECTED
    ldr r3,=EVO_HOVER_IDLE
    cmp r1,#16
    ite eq
    moveq r6,r2
    movne r6,r3
    ldr r4,=(0x20163000 + EVO_HOVER_PALETTE_OFFSET)
    strh r6,[r4]
#ifdef EVO_HOVER_THROTTLED
    /* Legacy comparison path. A redraw between scans can expose the
     * selected accent briefly while the icon is idle. */
    tst r7,#15
    bne draw_done
#endif
    mov r7,r1
    movs r4,#64
draw_row:
    movs r5,#64
draw_pixel:
    ldrh r6,[r0]
    cmp r7,#16
    bne draw_idle
    cmp r6,r3
    bne draw_next
    strh r2,[r0]
    b draw_next
draw_idle:
    cmp r6,r2
    bne draw_next
    strh r3,[r0]
draw_next:
    adds r0,#2
    subs r5,#1
    bne draw_pixel
    add.w r0,r0,#512
    subs r4,#1
    bne draw_row
draw_done:
    bx lr
.ltorg
#endif

#ifdef EVO_GC_RUNNER
/* ABI tick source: the already chained SysTick counter. */
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
.org 768
#elif defined(EVO_HOME18_GUEST)
.org 240
#else
.org 160
#endif
.global evo_runner_ticks
.type evo_runner_ticks,%function
.thumb_func
evo_runner_ticks:
    ldr r0,=0x20140500
    ldr r0,[r0]
    bx lr
.ltorg
#endif
