/* Inline SysTick check: repair EvoColor's RAM pointers after Archive moves. */
    ldr r4,=0x20140638
    ldr r5,[r4]
    ldr r0,[r5]
    ldr r1,=0x23455432
    cmp r0,r1
    bne gc_scan_start
    ldr r0,[r5,#28]
    ldr r1,=0xe802e808
    cmp r0,r1
    bne gc_scan_start
    ldrb r0,[r5,#4]
    cmp r0,#255
    beq gc_refresh_done
gc_scan_start:
    ldr r5,=0x00ffffd4
gc_scan:
    ldr r0,[r5]
    ldr r1,=0x23455432
    cmp r0,r1
    bne gc_refresh_done
    ldr r0,[r5,#28]
    ldr r1,=0xe802e808
    cmp r0,r1
    bne gc_next
    ldrb r0,[r5,#4]
    cmp r0,#255
    bne gc_next
    ldr r0,[r5,#16]
    ldr r1,=4096
    cmp r0,r1
    bne gc_refresh_done
    subs r6,r5,r1
    ldr r0,[r6,#128]
    ldr r1,=0x96f3b83d
    cmp r0,r1
    bne gc_refresh_done
    ldr r0,[r6,#192]
    cmp r0,#0xb9
    bne gc_refresh_done
    add.w r0,r6,#192
    ldr r1,=0x20140600
    ldr r2,=0x00fc15a8
    subs r2,r0,r2
    ldr r3,[r0],#4
    str r3,[r1],#4
    movs r7,#4
gc_copy_record:
    ldr r3,[r0],#4
    add r3,r2
    str r3,[r1],#4
    subs r7,#1
    bne gc_copy_record
#ifdef EVO_GC_RUNNER
    /* The moved launcher still has the old flash App-info callback. Keep the
     * RAM descriptor callback installed for the live post-GC Apps list. */
    ldr r0,=0x20140610
    ldr r1,=0x20140661
    str r1,[r0]
    ldr r0,=0x2014060c
    ldr r1,[r0]
    ldr r2,=0x20140650
    str r1,[r2]
    ldr r1,=0x20160001
    str r1,[r0]
#endif
    add.w r0,r6,#2048
    ldr r1,=0x20163000
    mov.w r2,#512
gc_copy_icon:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne gc_copy_icon
    ldr r0,=0x20163000
    ldr r1,=0x20140630
    str r0,[r1]
    str r5,[r4]
    b gc_refresh_done
gc_next:
    ldr r0,[r5,#16]
    adds r0,#3
    bic r0,r0,#3
    subs r5,r5,r0
    subs r5,#44
    b gc_scan
gc_refresh_done:
