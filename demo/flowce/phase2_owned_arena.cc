#include <stddef.h>
#include <stdint.h>

/* A one-shot SmartPad callback probe. It preserves the Phase 2 image ABI. */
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

typedef uint32_t (*allocate_fn)(uint32_t kind, uint32_t bytes);
typedef void (*release_fn)(uint32_t handle);

extern "C" void phase2_action() {
    volatile uint32_t *marker = (volatile uint32_t *)0x2009c798u;
    allocate_fn allocate = (allocate_fn)0x00451021u;
    release_fn release = (release_fn)0x0044ec6du;
    uint32_t handle = allocate(0u, 0x8000u);
    if (!handle) { *marker = 1; return; }
    if (handle < 0x20000000u || handle > 0x201ffffcu) {
        *marker = 2;
        return;
    }
    uint32_t address = *(volatile uint32_t *)handle;
    if (address < 0x20000000u || address > 0x201f8000u ||
        (address & 3u) != 0u) {
        release(handle);
        *marker = 3;
        return;
    }
    volatile uint32_t *payload = (volatile uint32_t *)address;
    uint32_t previous = payload[0];
    payload[0] = 0x42c0ffeeu;
    uint32_t written = payload[0];
    payload[0] = previous;
    release(handle);
    if (written != 0x42c0ffeeu) { *marker = 4; return; }
    if (*(volatile uint32_t *)0x2009b21cu != 0u) {
        *marker = 5;
        return;
    }
    *marker = 91;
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
