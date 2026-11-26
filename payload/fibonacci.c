#include <stdint.h>

/* Sample downloaded native app: the twelfth Fibonacci number, tagged for
 * the shell's small-integer ABI. */
uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    volatile uint32_t steps = 12;
    uint32_t a = 0, b = 1;
    for (uint32_t i = 0; i < steps; ++i) {
        uint32_t next = a + b;
        a = b;
        b = next;
    }
    return (a << 1) | 1u;
}
