/* Emulator-only boot entry: restore launcher index 0 and chain SysTick.
 * The 512-byte boot record places this entry at data offset 112 and SysTick
 * at 352. The builder supplies its Archive VMAs and prior record count.
 */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
#ifndef EVO_HOME_TITLE_VMA
#define EVO_HOME_TITLE_VMA 0x00fffef4
#endif
#ifndef EVO_HOME_TICK_VMA
#define EVO_HOME_TICK_VMA 0x00ffff35
#endif
#ifndef EVO_ARCHIVE_RECORDS_ABOVE
#define EVO_ARCHIVE_RECORDS_ABOVE 1
#endif
evo_entry:
    ldr r0,=0x200a75c0
#ifdef EVO_UNSIGNED_APP_RECORD
    ldr r1,=EVO_UNSIGNED_APP_RECORD
    str r1,[r0]
#ifdef EVO_REPLACE_SMARTPAD_RECORD
    /* Research variant: keep two independent OS launcher entries. The
     * caller supplies a relocated signature-free SmartPad record for slot 8. */
    ldr r1,=EVO_REPLACE_SMARTPAD_RECORD
    str r1,[r0,#32]
#endif
#else
    ldr r1,[r0]
    cbnz r1,vector_copy
    ldr r1,=0x2009c7a0
    movs r2,#0xb9
    str r2,[r1]
    ldr r2,=0x005c64ba
    str r2,[r1,#4]
    ldr r2,=0x006743d1
    str r2,[r1,#8]
    ldr r2,=0x00ffff05
    str r2,[r1,#12]
    ldr r2,=0x00674485
    str r2,[r1,#16]
    str r1,[r0]
#endif
vector_copy:
    /* Preserve all 0x54ab stock locale entries, including Python's format
     * strings, then append our title at the first empty slot. */
    ldr r0,=0x005165bc
    ldr r1,=0x2012a000
    movw r2,#0x54ab
copy_locale:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_locale
    ldr r3,=EVO_HOME_TITLE_VMA
    str r3,[r1]
    ldr r0,=0x00100400
    ldr r1,=0x20140000
    mov.w r2,#256
copy_next:
    ldr r3,[r0],#4
    str r3,[r1],#4
    subs r2,#1
    bne copy_next
    ldr r0,=0x2014003c
    ldr r1,=EVO_HOME_TICK_VMA
    str r1,[r0]
    ldr r0,=0xe000ed08
    ldr r1,=0x20140000
    str r1,[r0]
resume:
    movs r1,#85
    mov ip,r1
    movs r0,#1
    movs r1,#3
    mov r8,r1
    ldr r3,=0x003824e1
    str r3,[sp,#32]
#ifdef EVO_ARCHIVE_CONTINUE
    /* Error unwind replaced the archive loop's saved r4-r6. Rebuild the
     * iterator over guest Archive headers, skip this forged record, and let
     * the OS construct the records below it. OS 7.1.0.4421 only. */
    ldr r4,=0x200f2320
    ldr r5,=EVO_ARCHIVE_BOOT_HEADER
    ldr r3,=0x00382715
    blx r3
    /* Skip the forged record after accounting for earlier Archive headers. */
#ifdef EVO_DYNAMIC_ARCHIVE_COUNT
    /* Count still-active records above this header on each boot. A user may
     * retire an older Archive variable after the installer was built. */
    ldr r1,=0x00ffffd4
    movs r6,#0
count_above:
    cmp r1,r5
    beq counted_above
    ldrb r2,[r1,#4]
    cmp r2,#255
    bne next_above
    adds r6,#1
next_above:
    ldr r2,[r1,#16]
    adds r2,#3
    bic r2,r2,#3
    subs r1,r1,r2
    subs r1,#44
    b count_above
counted_above:
    subs r6,r0,r6
#else
    subs r6,r0,#EVO_ARCHIVE_RECORDS_ABOVE
#endif
    ldr r3,=0x00382537
    bx r3
#else
    mov lr,r3
    bx r3
#endif

