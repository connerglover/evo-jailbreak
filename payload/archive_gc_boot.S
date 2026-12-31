/* Relocatable GCBOOT continuation for OS 7.1.0.4421.
 * r5 is the current GCBOOT header, supplied by the stack-copied entry.
 * ICOAPP stays in Archive; its EvoColor launcher record is rebased into RAM.
 * The stock signed SmartPad launcher remains in slot 8.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
#ifdef EVO_GC_RETIRE_OLD_PREFIX_FNV
    /* During a two-active-record commit, finish retiring the preceding
     * GCFIXB record before this new GCFIXC hook takes over Home. */
    ldr r6,=0x00ffffd4
retire_scan:
    cmp r6,r5
    beq retire_done
    ldr r0,[r6]
    ldr r1,=0x23455432
    cmp r0,r1
    bne resume
    ldr r0,[r6,#28]
    ldr r1,=0xe802e806
    cmp r0,r1
    bne retire_next
    ldr r0,[r6,#32]
    ldr r1,=0xe808e805
    cmp r0,r1
    bne retire_next
    ldr r0,[r6,#36]
#ifdef EVO_GC_RETIRE_OLD_GCFIXE
    ldr r1,=0xe804e817
#elif defined(EVO_GC_RETIRE_OLD_GCFIXD)
    ldr r1,=0xe803e817
#else
    ldr r1,=0xe801e817
#endif
    cmp r0,r1
    bne retire_next
    /* The guest migration leaves its original 4 KiB GCFIXB retired above
     * the resident 12 KiB GCFIXB. Ignore that older record here. */
    ldrb r0,[r6,#4]
    cmp r0,#0
    bne retire_check_resident
    ldr r0,[r6,#16]
    ldr r1,=4096
    cmp r0,r1
    beq retire_next
retire_check_resident:
    ldr r0,[r6,#16]
    ldr r1,=12288
    cmp r0,r1
    bne resume
    ldrb r0,[r6,#4]
    cmp r0,#0
    beq retire_done
    cmp r0,#255
    bne resume
    ldr r0,=0x811c9dc5
    ldr r1,=0x01000193
    ldr r2,=8192
    subs r3,r6,r2
retire_hash:
    ldrb r4,[r3],#1
    eors r0,r4
    muls r0,r1
    subs r2,#1
    bne retire_hash
    ldr r1,=EVO_GC_RETIRE_OLD_PREFIX_FNV
    cmp r0,r1
    bne resume
    ldr r1,[r6,#4]
    bic r1,r1,#255
    sub sp,#4
    str r1,[sp]
    cpsid i
    ldr r0,=0xe000ed08
    ldr r1,=0x00100400
    str r1,[r0]
    dsb
    isb
    cpsie i
    add r0,r6,#4
    mov r1,sp
    movs r2,#4
    ldr r3,=0x001038a9
    blx r3
    add sp,#4
    cmp r0,#0
    beq resume
    ldrb r0,[r6,#4]
    cmp r0,#0
    bne resume
    b retire_done
retire_next:
    ldr r0,[r6,#16]
    adds r0,#3
    bic r0,r0,#3
    subs r6,r6,r0
    subs r6,#44
    b retire_scan
retire_done:
#endif
    ldr r6,=0x00ffffd4
find_holder:
    cmp r6,r5
    beq resume
    ldr r0,[r6]
    ldr r1,=0x23455432
    cmp r0,r1
    bne resume
    ldr r0,[r6,#28]
    ldr r1,=0xe802e808  /* I,C */
    cmp r0,r1
    bne next_header
    ldrb r0,[r6,#4]
    cmp r0,#255
    bne next_header
    ldr r0,[r6,#16]
    ldr r1,=4096
    cmp r0,r1
    bne resume
    subs r7,r6,r1
    ldr r0,[r7,#128]
    ldr r1,=0x96f3b83d
    cmp r0,r1
    bne resume
    ldr r0,[r7,#192]
    cmp r0,#0xb9
    bne resume
    b register_app
next_header:
    ldr r0,[r6,#16]
    adds r0,#3
    bic r0,r0,#3
    subs r6,r6,r0
    subs r6,#44
    b find_holder

register_app:
    /* All four EvoColor launcher pointers refer into this same image. */
    add.w r0,r7,#192
    ldr r1,=0x20140600
    ldr r2,=0x00fc15a8
    subs r2,r0,r2
    ldr r3,[r0],#4
    str r3,[r1],#4
    movs r4,#4
copy_record:
    ldr r3,[r0],#4
    add r3,r2
    str r3,[r1],#4
    subs r4,#1
    bne copy_record
#ifdef EVO_GC_RUNNER_WORDS
    /* The Apps memory-management list invokes launcher callback 4 and copies
     * 196 information bytes. Give it a RAM-resident descriptor and callback. */
#ifndef EVO_GC_APP_INFO_OFFSET
#define EVO_GC_APP_INFO_OFFSET 3824
#endif
    ldr r0,[r5,#16]
    subs r0,r5,r0
    add.w r0,r0,#EVO_GC_APP_INFO_OFFSET
    ldr r1,=0x20140660
    movs r2,#51
copy_app_info:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_app_info
    ldr r0,=0x20140610
    ldr r1,=0x20140661
    str r1,[r0]
#endif
    ldr r0,=0x200a75c0
    ldr r1,=0x20140600
    str r1,[r0]
    /* Home may redraw the icon at any time. Decode from a RAM copy whose
     * palette the focus routine can change before each redraw. */
#ifdef EVO_HOME18_ASSETS_GUEST
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#6144
    add r0,r2
#else
    add.w r0,r7,#2048
#endif
    ldr r1,=0x20163000
    mov.w r2,#512
copy_icon:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_icon
#ifdef EVO_HOME18_GUEST
#ifdef EVO_HOME18_ASSETS_GUEST
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#8192
    add r0,r2
    ldr r1,=0x20163800
    mov.w r2,#512
copy_second_icon:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_second_icon
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#10256
    add r0,r2
    ldr r1,=0x20164000
    movs r2,#4
copy_second_title:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_second_title
#else
    /* Derive a second 64x64 RLE image from the pinned diamond asset. Its
     * original center becomes a smaller green diamond, while the former
     * outer ring becomes background. Both images stay in RAM through GC. */
    ldr r0,=0x20163000
    ldr r1,=0x20163800
    mov.w r2,#512
copy_second_icon:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_second_icon
    ldr r0,=0x2016380c
    ldr r1,=0x07e0
    strh r1,[r0]
    ldr r0,=0x20163811
    movs r2,#151
reshape_second_icon:
    ldrb r1,[r0]
    cmp r1,#1
    bne second_center
    movs r1,#0
    strb r1,[r0]
    b second_next
second_center:
    cmp r1,#2
    bne second_next
    movs r1,#1
    strb r1,[r0]
second_next:
    adds r0,#2
    subs r2,#1
    bne reshape_second_icon
    ldr r0,=0x20163980
    ldr r1,=0x65657247
    str r1,[r0]
    ldr r1,=0x6e61506e
    str r1,[r0,#4]
    ldr r1,=0x00006c65
    str r1,[r0,#8]
#endif
#endif
#ifdef EVO_HOME18_RUNTIME_EVIC_GUEST
    /* Rebuild both Home icon RAM buffers from active EVIC Archive records.
     * The guest-only decoder validates both before replacing either. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#EVO_GC_EVIC_LOADER_OFFSET
    add r0,r2
    adds r0,#1
    ldr r1,=0x20164830
    str r0,[r1]
    mov r3,r0
    movs r0,#0
    blx r3
#endif
    ldr r1,=0x20163000
    ldr r0,=0x20140630
    str r1,[r0]
    ldr r0,=0x20140638
    str r6,[r0]

    /* Build the locale and vector tables anew on every boot. */
    ldr r0,=0x005165bc
    ldr r1,=0x2012a000
    movw r2,#0x54ab
copy_locale:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_locale
    mov r4,r1
    ldr r0,[r5,#16]
    subs r0,r5,r0
#ifdef EVO_GC_SELECTOR_WORDS
    movw r2,#EVO_GC_TITLE_OFFSET
    add r0,r2
#else
    add.w r0,r0,#EVO_GC_TITLE_OFFSET
#endif
    ldr r1,=0x20140640
#ifdef EVO_HOME18_ASSETS_GUEST
    movs r2,#4
#else
    movs r2,#3
#endif
copy_title:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_title
    ldr r3,=0x20140640
    str r3,[r4]

    ldr r0,=0x00100400
    ldr r1,=0x20140000
    mov.w r2,#256
copy_vector:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_vector
    /* Keep the interrupt and icon callback executable while GC moves flash. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
#if defined(EVO_GC_SELECTOR_WORDS) || defined(EVO_GC_WIDE_OFFSETS)
    movw r2,#EVO_GC_TICK_OFFSET
    add r0,r2
#else
    add.w r0,r0,#EVO_GC_TICK_OFFSET
#endif
    ldr r1,=0x20140800
    movs r2,#EVO_GC_TICK_WORDS
copy_tick:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_tick
#ifdef EVO_GC_PROMPT_HELPER_RAM
    /* The SysTick prompt helper must execute from RAM while Archive flash
     * moves during GarbageCollect. Copy its complete final bank first. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#EVO_GC_PROMPT_HELPER_OFFSET
    add r0,r2
    ldr r1,=EVO_GC_PROMPT_HELPER_RAM
    movw r2,#256
copy_prompt_helper:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_prompt_helper
#endif
    ldr r0,[r5,#16]
    subs r0,r5,r0
#ifdef EVO_GC_SELECTOR_WORDS
    movw r2,#EVO_GC_PROVIDER_OFFSET
    add r0,r2
#else
    add.w r0,r0,#EVO_GC_PROVIDER_OFFSET
#endif
#ifdef EVO_HOME18_GUEST
    ldr r1,=0x20141800
#else
    ldr r1,=0x20140520
#endif
    movs r2,#EVO_GC_PROVIDER_WORDS
copy_provider:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_provider
    ldr r0,=0x2014003c
    ldr r1,=0x20140801
    str r1,[r0]
    ldr r0,=0x20140634
#ifdef EVO_HOME18_GUEST
    ldr r1,=0x20141801
#else
    ldr r1,=0x20140521
#endif
    str r1,[r0]
    /* Copy the unsigned SmartPad image into fixed RAM before exposing slot 8. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
    add.w r0,r0,#1536
    ldr r1,=0x20150000
    movw r2,#384
copy_smartpad:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_smartpad
    ldr r0,=0x200a75e0
    ldr r1,=0x20150040
    str r1,[r0]
#ifdef EVO_GC_RUNNER_WORDS
    /* The slot-0 callback becomes a RAM runner. Preserve EvoColor as the
     * fallback while no independently transferred EVOP program is present. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
    add.w r0,r0,#3072
    ldr r1,=0x20160000
    ldr r2,=EVO_GC_RUNNER_WORDS
copy_runner:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_runner
    ldr r0,=0x2014060c
    ldr r1,[r0]
    ldr r2,=0x20140650
    str r1,[r2]
    ldr r1,=0x20160001
    str r1,[r0]
#endif
#ifdef EVO_GC_RECOVERY_RESTORE_WORDS
    /* Emulator recovery experiment: callbacks and restore code stay in RAM
     * while Archive flash moves. Recopy them from this record on every boot. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#EVO_GC_RECOVERY_RESTORE_OFFSET
    add r0,r2
    ldr r1,=EVO_GC_RECOVERY_RESTORE_RAM
    movw r2,#EVO_GC_RECOVERY_RESTORE_WORDS
copy_recovery_restore:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_recovery_restore
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#EVO_GC_RECOVERY_WRAPPER_OFFSET
    add r0,r2
    ldr r1,=EVO_GC_RECOVERY_WRAPPER_RAM
    movw r2,#EVO_GC_RECOVERY_WRAPPER_WORDS
copy_recovery_wrapper:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_recovery_wrapper
#endif
#ifdef EVO_GC_RECOVERY_STAGE_WORDS
    /* Copy the optional stage runner from this relocatable Archive record. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r2,#EVO_GC_RECOVERY_STAGE_OFFSET
    add r0,r2
    ldr r1,=EVO_GC_RECOVERY_STAGE_RAM
    movw r2,#EVO_GC_RECOVERY_STAGE_WORDS
copy_recovery_stage:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_recovery_stage
#endif
    ldr r0,=0xe000ed08
    ldr r1,=0x20140000
    str r1,[r0]
#ifdef EVO_HOME_RESTORE_15
    ldr r0,=0x2014063c
    str r5,[r0]
#endif
#ifdef EVO_GC_SELECTOR_WORDS
    /* Experimental boot checkpoint selection. Keep the selector in this
     * record's extension and run a RAM copy before resuming the OS walker. */
    ldr r0,[r5,#16]
    subs r0,r5,r0
    movw r3,#EVO_GC_SELECTOR_OFFSET
    add r0,r3
    ldr r1,=EVO_GC_SELECTOR_RAM
    movw r2,#EVO_GC_SELECTOR_WORDS
copy_selector:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_selector
    movs r0,#0
    movs r1,#0
    movs r2,#0
    ldr r4,=(EVO_GC_SELECTOR_RAM + 1)
    blx r4
    ldr r1,=0x20140658
    str r0,[r1]
#endif

resume:
    /* Recreate the Archive iterator state for records below this hook. */
    movs r1,#85
    mov ip,r1
    movs r0,#1
    movs r1,#3
    mov r8,r1
    ldr r3,=0x003824e1
    str r3,[sp,#32]
    ldr r4,=0x200f2320
    ldr r3,=0x00382715
    blx r3
    ldr r1,=0x00ffffd4
    movs r6,#0
count_above:
    cmp r1,r5
    beq counted
    ldrb r2,[r1,#4]
    cmp r2,#255
    bne count_next
    adds r6,#1
count_next:
    ldr r2,[r1,#16]
    adds r2,#3
    bic r2,r2,#3
    subs r1,r1,r2
    subs r1,#44
    b count_above
counted:
    subs r6,r0,r6
    ldr r3,=0x00382537
    bx r3
.ltorg
