// Emulator-only upstream main1() startup through the SmartPad callback.
// All storage and several OS settings are diagnostic placeholders.
#include <stddef.h>
#include <stdint.h>
#include "phase4_services.h"

extern uint8_t __data_start, __data_end, __data_load_start;
extern uint8_t __bss_start, __bss_end;
extern void (*__init_array_start[])(void);
extern void (*__init_array_end[])(void);
extern void evo_flowce_display_init(void);
#ifdef EVO_MAIN_PIC_OWNED_WORK_TRIAL
extern void evo_ui_set_owned_framebuffer(unsigned char *buffer);
#endif
extern void sync_screen(void);
extern void evo_flowce_stack_bounds(size_t bottom, size_t top);
extern void evo_main_fiber_start(void);
extern void evo_main_fiber_resume(void);
extern unsigned evo_main_fiber_state(void);
extern void evo_input_offer(uint16_t raw);
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
extern volatile char getkey_console;
#endif
extern int flowce_main1(void) __asm__("_Z5main1v");

#ifdef EVO_MAIN_ON_TRIAL
// IRQ 0 calls the ON callback through this firmware-owned keypad slot. Chain
// the original so the OS still receives its event. This is an emulator trial;
// the pointer and its lifetime have not been confirmed on physical hardware.
#define EVO_ON_SLOT ((volatile uintptr_t *)0x200102b4u)
#define EVO_ON_ORIGINAL 0x0015f121u
static uintptr_t evo_on_callback_address;
volatile unsigned evo_on_presses;
volatile unsigned evo_on_consumed;
volatile unsigned evo_on_install_failures;
__attribute__((used, noinline)) static void evo_on_irq_body(void) {
    ++evo_on_presses;
}
// The firmware may enter IRQ 0 with r9 set for its own code. Save that value
// and load the current category-0 allocation's data base before calling PIC C.
// The descriptor slot points eight bytes before the user data in OS 7.1.0.4421.
// Chain the original callback only after the interrupted r9 is restored.
__attribute__((naked, noinline)) static void evo_on_irq(void) {
    __asm volatile(
        "push {r4, r5, r9, lr}\n"
        "ldr r4, =0x2009b21c\n"
        "ldr r4, [r4]\n"
        "cbz r4, 1f\n"
        "add.w r9, r4, #8\n"
        "bl evo_on_irq_body\n"
        "1:\n"
        "ldmia.w sp!, {r4, r5, r9, lr}\n"
        "ldr r3, =0x0015f121\n"
        "bx r3\n");
}
void evo_on_reset(void) { evo_on_consumed = evo_on_presses; }
int evo_on_take(void) {
    if (evo_on_consumed == evo_on_presses) return 0;
    evo_on_consumed = evo_on_presses;
    return 1;
}
static void evo_on_install(void) {
    if (*EVO_ON_SLOT != EVO_ON_ORIGINAL) {
        ++evo_on_install_failures;
        return;
    }
    // The PIC loader has already relocated function pointers obtained in C.
    evo_on_callback_address = (uintptr_t)evo_on_irq;
    *EVO_ON_SLOT = evo_on_callback_address;
}
static void evo_on_restore(void) {
    if (*EVO_ON_SLOT == evo_on_callback_address)
        *EVO_ON_SLOT = EVO_ON_ORIGINAL;
}
#endif

#define MARKER (*(volatile uint32_t *)0x2009c798u)
#ifdef EVO_MAIN_IRQ13_MASK_TRIAL
/* Diagnostic direct-poll mode: the app reads keypad rows itself while its
 * SmartPad callback stays active. Keep the firmware's matrix IRQ 13 from
 * re-entering keypad work during that interval, then restore its enable bit.
 * The ON-key IRQ 0 and every other interrupt remain unchanged. */
#define EVO_NVIC_ISER0 ((volatile uint32_t *)0xe000e100u)
#define EVO_NVIC_ICER0 ((volatile uint32_t *)0xe000e180u)
#define EVO_MATRIX_IRQ_BIT (1u << 13)
static unsigned evo_irq13_was_enabled;
volatile unsigned evo_irq13_mask_count;
volatile unsigned evo_irq13_restore_count;
static void evo_mask_matrix_irq(void) {
    evo_irq13_was_enabled = (*EVO_NVIC_ISER0 & EVO_MATRIX_IRQ_BIT) != 0;
    if (evo_irq13_was_enabled) {
        *EVO_NVIC_ICER0 = EVO_MATRIX_IRQ_BIT;
        __asm volatile("dsb\n isb" ::: "memory");
        ++evo_irq13_mask_count;
    }
}
static void evo_restore_matrix_irq(void) {
    if (evo_irq13_was_enabled) {
        *EVO_NVIC_ISER0 = EVO_MATRIX_IRQ_BIT;
        __asm volatile("dsb\n isb" ::: "memory");
        ++evo_irq13_restore_count;
    }
}
#endif
#ifndef EVO_MAIN_HEAP_BYTES
#define EVO_MAIN_HEAP_BYTES 100000u
#endif
volatile unsigned evo_main_startup_phase;
volatile int evo_main_return_code;
volatile unsigned evo_main_guest_events;
volatile unsigned evo_main_guest_key_events;
volatile unsigned evo_main_last_event_word;
volatile unsigned evo_main_last_raw_key;

void *_sbrk(ptrdiff_t increment) {
#ifdef EVO_MAIN_PIC_OWNED_WORK_TRIAL
    static uintptr_t cursor;
    uintptr_t base;
    __asm volatile("mov %0, r9" : "=r"(base));
    uintptr_t heap_start = base + (uintptr_t)(&__bss_end - &__data_start) + 76800u;
    if (!cursor) cursor = heap_start;
    uintptr_t limit = heap_start + EVO_MAIN_HEAP_BYTES;
#else
    // Indexed framebuffer is [0x200b2000, 0x200c4c00).
    static uintptr_t cursor = 0x200c4c00u;
    uintptr_t limit = 0x200f0000u;
#endif
    uintptr_t old = cursor;
    uintptr_t next = (old + (uintptr_t)increment + 7u) & ~7u;
    if (increment < 0 || next < old || next > limit) return (void *)-1;
    cursor = next;
#ifdef EVO_MAIN_OOM_TRIAL
    extern void evo_oom_heap_pressure(uintptr_t cursor, uintptr_t limit);
    evo_oom_heap_pressure(next, limit);
#endif
    return (void *)old;
}

// FlowCE's CE allocator answers malloc(0xffffff) with free heap bytes. Newlib
// does not implement that private query. Report only never-allocated space;
// freed Newlib blocks are omitted, so this can decline optional preparation
// early but cannot overstate the contiguous room available to _sbrk.
int evo_heap_free_bytes(void) {
#ifdef EVO_MAIN_PIC_OWNED_WORK_TRIAL
    uintptr_t base;
    __asm volatile("mov %0, r9" : "=r"(base));
    uintptr_t limit = base + (uintptr_t)(&__bss_end - &__data_start) +
                      76800u + EVO_MAIN_HEAP_BYTES;
#else
    uintptr_t limit = 0x200f0000u;
#endif
    uintptr_t cursor = (uintptr_t)_sbrk(0);
    return cursor <= limit ? (int)(limit - cursor) : 0;
}

static void initialize_image(uintptr_t flash_delta) {
#ifndef EVO_MAIN_PIC_OWNED_DATA_TRIAL
    uint8_t *dst = &__data_start;
    const uint8_t *src = &__data_load_start;
    while (dst < &__data_end) *dst++ = *src++;
#endif
    for (uint8_t *dst = &__bss_start; dst < &__bss_end; ++dst) *dst = 0;
#ifdef EVO_MAIN_PIC_OWNED_WORK_TRIAL
    uintptr_t base;
    __asm volatile("mov %0, r9" : "=r"(base));
    evo_ui_set_owned_framebuffer((unsigned char *)(base +
        (uintptr_t)(&__bss_end - &__data_start)));
#endif
    for (void (**ctor)(void) = __init_array_start;
         ctor < __init_array_end; ++ctor) {
#ifdef EVO_MAIN_XIP_RELOC_TRIAL
        ((void (*)(void))((uintptr_t)*ctor + flash_delta))();
#else
        (*ctor)();
#endif
    }
}

#ifdef EVO_MAIN_RAM_RESTORE_TRIAL
// The trial's temporary copy uses 0x20130000..0x20143400. One observed
// prelaunch state had nonzero data beginning at 0x20143850, just beyond it.
// The zero guard is a diagnostic precondition, not OS ownership.
#define TRIAL_WORK_SCRATCH ((uint8_t *)0x20130000u)
#define TRIAL_HEAP_START ((uint8_t *)0x200c4c00u)
// The graph path advanced _sbrk to 0x200d5000; preserve that whole interval.
#define TRIAL_HEAP_BYTES 0x10400u
#define TRIAL_STACK_START ((uint8_t *)0x2016d000u)
#define TRIAL_STACK_BYTES 0x3000u

static void trial_copy_work(int restore) {
    uint8_t *scratch = TRIAL_WORK_SCRATCH;
    if (!restore)
        for (size_t i = 0; i < TRIAL_HEAP_BYTES + TRIAL_STACK_BYTES; ++i)
            if (scratch[i]) __asm volatile("bkpt #0");
    for (size_t i = 0; i < TRIAL_HEAP_BYTES; ++i) {
        if (restore) {
            TRIAL_HEAP_START[i] = scratch[i];
            scratch[i] = 0;
        } else scratch[i] = TRIAL_HEAP_START[i];
    }
    if (!restore)
        for (size_t i = 0; i < TRIAL_STACK_BYTES; ++i)
            scratch[TRIAL_HEAP_BYTES + i] = TRIAL_STACK_START[i];
    // The stack copy-back runs in evo_entry after SP returns to the OS stack.
}

static void trial_copy_ram(int restore) {
    // Diagnostic only: refuse to use scratch RAM already populated before
    // startup. Full-double gen expands this image past the observed data at
    // 0x2011ad20; the next measured empty span starts at 0x20122000.
    // Zero bytes are still not an OS-backed reservation.
    uint8_t *image = &__data_start;
    uint8_t *scratch = (uint8_t *)0x20122000u;
    size_t length = (size_t)((uintptr_t)&__bss_end - (uintptr_t)image);
    if (length > 0x10000u) __asm volatile("bkpt #0");
    if (!restore)
        for (size_t i = 0; i < length; ++i)
            if (scratch[i]) __asm volatile("bkpt #0");
    for (size_t i = 0; i < length; ++i)
        if (restore) {
            image[i] = scratch[i];
            scratch[i] = 0;
        } else scratch[i] = image[i];
}
#endif

void evo_fiber_body(void) {
    evo_main_startup_phase = 2;
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
    uintptr_t stack_now;
    __asm volatile("mov %0, sp" : "=r"(stack_now));
    evo_flowce_stack_bounds(stack_now - 0x7000u, stack_now);
#else
    evo_flowce_stack_bounds(0x20120000u, 0x20160000u);
#endif
    evo_main_return_code = flowce_main1();
    evo_main_startup_phase = 3;
}

int evo_app_main(uint8_t *event, void *context, uintptr_t flash_delta) {
    volatile uint32_t *guard = (volatile uint32_t *)0x2009c7b8u;
#ifdef EVO_MAIN_RAM_RESTORE_TRIAL
    if (*guard != 0x4d41494eu) {
        trial_copy_ram(0);
        trial_copy_work(0);
    }
#else
    (void)context;
#endif
    ++evo_main_guest_events;
    if (event) evo_main_last_event_word = (unsigned)event[0] | (unsigned)event[1] << 8 |
                                          (unsigned)event[2] << 16 | (unsigned)event[3] << 24;
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
    if (*guard == 0x4d41494eu &&
        (evo4_event_key(event) == 0xe0c8u ||
         evo4_event_key(event) == 0xe02fu)) {
        /* Menus and viewers close on Exit. Once the console is waiting,
           send Quit so upstream main1() saves before returning. */
        for (unsigned attempts = 0;
             attempts < 3u && evo_main_fiber_state() == 1; ++attempts) {
            evo_input_offer(getkey_console ? 0xfffdu : 0xfffcu);
            evo_main_fiber_resume();
        }
        *(volatile uint32_t *)0x2009c798u =
            evo_main_fiber_state() == 2 ? 0x71u : 0x72u;
#ifdef EVO_MAIN_ON_TRIAL
        evo_on_restore();
#endif
        *(volatile uint32_t *)0x2009c7bcu = 0x52535452u;
        volatile uint32_t *slot = (volatile uint32_t *)0x200a75e0u;
        if (*slot == 0x2009c7a0u) *slot = 0x00674390u;
        if (context) *(volatile uint16_t *)context = 0xec07u;
        return 1;
    }
#endif
    if (*guard != 0x4d41494eu) {
        initialize_image(flash_delta);
        *guard = 0x4d41494eu;
#ifdef EVO_MAIN_ON_TRIAL
        evo_on_install();
#endif
        evo_main_startup_phase = 1;
        evo_flowce_display_init();
#ifdef EVO_MAIN_DIRECT_POLL
#ifdef EVO_MAIN_IRQ13_MASK_TRIAL
        evo_mask_matrix_irq();
#endif
        evo_main_startup_phase = 2;
#if defined(EVO_MAIN_OS_STACK_TRIAL) || defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
        uintptr_t stack_now;
        __asm volatile("mov %0, sp" : "=r"(stack_now));
        evo_flowce_stack_bounds(stack_now - 0x7000u, stack_now);
#else
        evo_flowce_stack_bounds(0x20160000u, 0x20170000u);
#endif
        evo_main_return_code = flowce_main1();
        evo_main_startup_phase = 3;
#ifdef EVO_MAIN_IRQ13_MASK_TRIAL
        evo_restore_matrix_irq();
#endif
#ifdef EVO_MAIN_RAM_RESTORE_TRIAL
        trial_copy_work(1);
        trial_copy_ram(1);
        *(volatile uint32_t *)0x2009c7bcu = 0x52535452u; // RSTR
        volatile uint32_t *slot = (volatile uint32_t *)0x200a75e0u;
        if (*slot == 0x2009c7a0u) *slot = 0x00674390u;
        if (context) *(volatile uint16_t *)context = 0xec07u;
        return 1;
#elif defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
#ifdef EVO_MAIN_ON_TRIAL
        evo_on_restore();
#endif
        *(volatile uint32_t *)0x2009c7bcu = 0x52535452u; // RSTR
        volatile uint32_t *slot = (volatile uint32_t *)0x200a75e0u;
        if (*slot == 0x2009c7a0u) *slot = 0x00674390u;
        if (context) *(volatile uint16_t *)context = 0xec07u;
        return 1;
#endif
#else
        evo_main_fiber_start();
#endif
#ifndef EVO_MAIN_DIRECT_POLL
    } else if (evo_main_fiber_state() == 1) {
        uint16_t raw = evo4_event_key(event);
        evo_main_last_raw_key = raw;
        if (raw) {
            ++evo_main_guest_key_events;
            evo_input_offer(raw);
            evo_main_fiber_resume();
        }
#endif
    }
#ifdef EVO_MAIN_CALLBACK_FIBER_TRIAL
    if (evo_main_fiber_state() == 2) {
#ifdef EVO_MAIN_ON_TRIAL
        evo_on_restore();
#endif
        *(volatile uint32_t *)0x2009c7bcu = 0x52535452u;
        volatile uint32_t *slot = (volatile uint32_t *)0x200a75e0u;
        if (*slot == 0x2009c7a0u) *slot = 0x00674390u;
        if (context) *(volatile uint16_t *)context = 0xec07u;
        return 1;
    }
#endif
    sync_screen();
    MARKER = 0x4fu;
    return 0;
}
