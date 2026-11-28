.syntax unified
.thumb
.section .text.evo_main_fiber_enter,"ax",%progbits
.global evo_main_fiber_enter
.type evo_main_fiber_enter,%function
.thumb_func
evo_main_fiber_enter:
#ifndef EVO_MAIN_CALLBACK_FIBER_TRIAL
    ldr sp, =0x20160000
#endif
    bl evo_fiber_body
    bl evo_main_fiber_done
1:  b 1b
.size evo_main_fiber_enter, .-evo_main_fiber_enter

// void evo_context_switch(evo_context *save, const evo_context *restore)
// Layout: r4-r11, sp, return PC. Caller-saved registers obey the ARM ABI.
.section .text.evo_context_switch,"ax",%progbits
.global evo_context_switch
.type evo_context_switch,%function
.thumb_func
evo_context_switch:
    stmia r0, {r4-r11}
    str sp, [r0, #32]
    str lr, [r0, #36]
    ldmia r1, {r4-r11}
    ldr sp, [r1, #32]
    ldr r12, [r1, #36]
    bx r12
.size evo_context_switch, .-evo_context_switch
