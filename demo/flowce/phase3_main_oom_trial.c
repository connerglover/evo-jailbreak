/* Emulator-only Newlib allocation bridge for FlowCE's OOM reserve.
 * The pinned CE allocator frees this reserve and asks Giac to unwind rather
 * than returning NULL into uSTL. This trial applies the same first recovery
 * step to Newlib calls without claiming its full allocator semantics.
 * Pressure detection is experimental; the bounded heap must still survive
 * the whole evaluation and return path before this can be used in a build.
 */
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

extern void *oom_reserve;
extern volatile char oom_hit, oom_soft;
extern void oom_interrupt(void);
extern void *__real_malloc(size_t size);
extern void *__real_realloc(void *pointer, size_t size);
extern void *__real_calloc(size_t count, size_t size);

volatile unsigned evo_oom_reserve_releases;
volatile unsigned evo_oom_retry_failures;
volatile unsigned evo_oom_trigger_size;
volatile unsigned evo_oom_pressure_triggers;
volatile unsigned evo_oom_free_at_trigger;

#ifndef EVO_MAIN_OOM_HEADROOM
#define EVO_MAIN_OOM_HEADROOM 24576u
#endif

void evo_oom_heap_pressure(uintptr_t cursor, uintptr_t limit) {
    // Giac needs spare space to unwind its vectors and render an OOM result.
    if (cursor > limit || limit - cursor >= EVO_MAIN_OOM_HEADROOM || !oom_reserve || oom_hit ||
        oom_soft) return;
    void *reserve = oom_reserve;
    oom_reserve = NULL;
    free(reserve);
    evo_oom_free_at_trigger = (unsigned)(limit - cursor);
    ++evo_oom_pressure_triggers;
    ++evo_oom_reserve_releases;
    oom_hit = 1;
    oom_interrupt();
}

static int release_reserve(size_t size) {
    // The CE custom allocator uses these three sentinel sizes as heap queries.
    // Newlib returns NULL for them in this diagnostic; they are not Giac OOM.
    if (!oom_reserve || oom_soft || size == 0 ||
        (size >= 0xfffffdu && size <= 0xffffffu)) return 0;
    void *reserve = oom_reserve;
    oom_reserve = NULL;
    free(reserve);
    evo_oom_trigger_size = (unsigned)size;
    ++evo_oom_reserve_releases;
    oom_hit = 1;
    oom_interrupt();
    return 1;
}

void *__wrap_malloc(size_t size) {
    void *result = __real_malloc(size);
    if (result || !release_reserve(size)) return result;
    result = __real_malloc(size);
    if (!result) ++evo_oom_retry_failures;
    return result;
}

void *__wrap_realloc(void *pointer, size_t size) {
    void *result = __real_realloc(pointer, size);
    if (result || !release_reserve(size)) return result;
    result = __real_realloc(pointer, size);
    if (!result) ++evo_oom_retry_failures;
    return result;
}

void *__wrap_calloc(size_t count, size_t size) {
    void *result = __real_calloc(count, size);
    if (result || count == 0 || size > (size_t)-1 / count ||
        !release_reserve(count * size)) return result;
    result = __real_calloc(count, size);
    if (!result) ++evo_oom_retry_failures;
    return result;
}
