#include <stddef.h>
#include <stdint.h>

// Fixed, guarded Phase 2 SRAM arena. The loader copies .data and clears .bss.
extern "C" {
uint32_t initial_value = 7;
uint32_t zero_value = 0;
void (*relocated_action)() = nullptr;
}
static uint8_t heap[128];
static uint32_t heap_used;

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

extern "C" void phase2_action() {
    *reinterpret_cast<volatile uint32_t *>(0x2009c798u) = 42;
}

extern "C" void evo_app_main(void *event, void *context) {
    (void)event;
    (void)context;
    if (initial_value == 7 && zero_value == 0 &&
        constructed.value == 12 && relocated_action && heap_used == 0) {
        uint32_t *number = new uint32_t;
        if (number) {
            *reinterpret_cast<volatile uint32_t *>(number) = 23;
            if (*reinterpret_cast<volatile uint32_t *>(number) == 23 &&
                heap_used == 4) relocated_action();
        }
    }
}
