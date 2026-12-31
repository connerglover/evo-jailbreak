/* Place the guarded prompt/Home helper in a 768-byte bank and keep the
 * existing header-minus-255 entry convention with a four-byte branch.
 * Disposable emulator candidate only.
 */
#define EVO_PROMPT_BANK 1
#define EVO_PROMPT_ARCHIVE_HELPER 1
#define evo_entry helper_main
#include "reset_prompt_auto_evop_guest.S"
#undef evo_entry
.org 768
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    b.w helper_main
