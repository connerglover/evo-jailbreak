#include <stdint.h>

/* OS 7.1.0.4421 only: the launcher dispatch table observed in SRAM. */
#define PYTHON_SLOT ((volatile uint32_t *)0x200a75d8u)
#define PYTHON_RECORD 0x00647e6cu
#define CONICS_RECORD 0x00672bf4u

/* Replace Python's launcher target with a built-in app for one boot.
 * This is a probe of dispatch, not a third-party app installer. */
uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    if (*PYTHON_SLOT != PYTHON_RECORD) {
        return 1u; /* MicroPython small integer zero: layout differed. */
    }
    *PYTHON_SLOT = CONICS_RECORD;
    return (42u << 1) | 1u;
}
