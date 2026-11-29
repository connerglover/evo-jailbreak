#include <stddef.h>
#include <stdint.h>

/* Callback-lifetime probe. The Phase 2 loader's small RAM arena is trial
 * storage; only the separate allocation is OS-owned. */

#ifndef EVO_CALLBACK_LIFETIME_BYTES
#define EVO_CALLBACK_LIFETIME_BYTES 32768u
#endif

extern "C" {
uint32_t initial_value = 7;
uint32_t zero_value = 0;
void (*relocated_action)() = nullptr;
}
static uint8_t heap[128];
static uint32_t heap_used;
static uint32_t handle_saved;
static uint32_t data_saved;
static uint32_t callback_count;

void *operator new(size_t bytes) noexcept {
    bytes = (bytes + 3u) & ~3u;
    if (bytes > sizeof(heap) - heap_used) return nullptr;
    void *result = heap + heap_used;
    heap_used += bytes;
    return result;
}

struct Constructed {
    uint32_t value;
    Constructed() : value(initial_value + 5u) {}
};
static Constructed constructed;

typedef uint32_t (*allocate_fn)(uint32_t kind, uint32_t bytes);
typedef void (*release_fn)(uint32_t handle);

extern "C" void phase2_action() {
    volatile uint32_t *marker = (volatile uint32_t *)0x2009c798u;
    volatile uint32_t *descriptor = (volatile uint32_t *)0x2009b21cu;
    ++callback_count;
    if (callback_count == 1) {
        allocate_fn allocate = (allocate_fn)0x00451021u;
        handle_saved = allocate(0u, EVO_CALLBACK_LIFETIME_BYTES);
        if (!handle_saved) { *marker = 1; return; }
        data_saved = *(volatile uint32_t *)handle_saved;
        if (*descriptor != data_saved - 8u) { *marker = 2; return; }
        *(volatile uint32_t *)data_saved = 0x47524142u;
        *marker = 92;
        return;
    }
    if (callback_count == 2) {
        if (*descriptor != data_saved - 8u) { *marker = 3; return; }
        if (*(volatile uint32_t *)handle_saved != data_saved ||
            *(volatile uint32_t *)data_saved != 0x47524142u) {
            *marker = 4;
            return;
        }
        release_fn release = (release_fn)0x0044ec6du;
        release(handle_saved);
        if (*descriptor != 0) { *marker = 5; return; }
        *marker = 95;
    }
}

extern "C" void evo_app_main(void *event, void *context) {
    (void)event;
    (void)context;
    if (initial_value == 7 && zero_value == 0 &&
        constructed.value == 12 && relocated_action)
        relocated_action();
}
