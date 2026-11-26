#include <stdint.h>

/* A less trivial C payload to exercise a stack frame and a loop. */
uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    volatile uint32_t sum = 0;
    for (uint32_t i = 1; i <= 42; ++i) {
        sum += i;
    }
    return (((sum * 2u) / 43u) << 1) | 1u;
}
