#include <stdint.h>

/* MicroPython small integer 42 on this 32-bit object representation. */
uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    return (42u << 1) | 1u;
}
