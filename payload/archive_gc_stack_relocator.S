/* Stack-copied entry for GCBOOT. It finds this record after compaction. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    ldr r0,=0x00ffffd4
scan:
    ldr r1,[r0]
    ldr r2,=0x23455432
    cmp r1,r2
    bne failed
#if defined(EVO_GC_STUB_GCFIXC) || defined(EVO_GC_STUB_GCFIXD) || defined(EVO_GC_STUB_GCFIXE)
    /* In a two-active-record commit window, select the exact new record. */
    ldr r1,[r0,#36]
#ifdef EVO_GC_STUB_GCFIXD
    ldr r2,=0xe803e817  /* X,D */
#elif defined(EVO_GC_STUB_GCFIXE)
    ldr r2,=0xe804e817  /* X,E */
#else
    ldr r2,=0xe802e817  /* X,C */
#endif
#else
    ldr r1,[r0,#28]
    ldr r2,=0xe802e806  /* G,C */
#endif
    cmp r1,r2
    bne advance
    ldrb r1,[r0,#4]
    cmp r1,#255
    beq found
advance:
    ldr r1,[r0,#16]
    adds r1,#3
    bic r1,r1,#3
    subs r0,r0,r1
    subs r0,#44
    b scan
found:
    mov r5,r0
    ldr r1,[r0,#16]
    subs r0,r0,r1
    adds r0,#112
    orr r0,#1
    bx r0
failed:
    b failed
.ltorg
