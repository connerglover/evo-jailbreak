#ifndef EVO_NATIVE_H
#define EVO_NATIVE_H

#include <stdint.h>

/* The tested guest is a 32-bit MicroPython build. The shell calls evo_entry()
 * with no Python arguments and displays its return value as a Python object.
 * This tag helper is for small integers only; 42 becomes 85 (0x55).
 */
typedef uint32_t evo_obj_t;
#define EVO_INT(value) ((evo_obj_t)(((uint32_t)(value) << 1) | 1u))

/* Keep this symbol at offset zero in .text. The builder checks it. */
evo_obj_t evo_entry(void *self, uint32_t nargs, uint32_t nkw);

#endif
