#include <stddef.h>
#include <stdint.h>

// Bounded OS 7.1.0.4421 angle-indicator probe, not the large FlowEVO image.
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
    volatile const uint8_t *radian = (volatile const uint8_t *)0x200a89f8u;
    volatile const uint8_t *degree = (volatile const uint8_t *)0x200a8a04u;
    volatile const uint8_t *gradian = (volatile const uint8_t *)0x200a8a10u;
    volatile uint32_t *marker = (volatile uint32_t *)0x2009c798u;
    if (*degree == 1u && *radian == 0u && *gradian == 0u) *marker = 92u;
    else if (*gradian == 1u && *radian == 0u && *degree == 0u) *marker = 93u;
    else if (*radian == 1u && *degree == 0u && *gradian == 0u) *marker = 91u;
    else if (*radian == 0u && *degree == 0u && *gradian == 0u) *marker = 91u;
    else *marker = 94u; // Unrecognized or conflicting OS state.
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
