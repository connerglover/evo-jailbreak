#include "evo_native.h"

evo_obj_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    return EVO_INT(42);
}
