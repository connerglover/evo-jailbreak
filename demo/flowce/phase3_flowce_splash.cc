// Execute the pinned FlowCE splash renderer in the Evo guest once.
// This is a final-frame probe; normal FlowCE key and timing services are not here.
#include <stdint.h>
#include "ui_gfx.h"
#include "focus.h"
#include "phase4_services.h"

extern "C" unsigned short *ui_host_palette(void);
extern "C" int key_waiting(void) { return 1; }
extern "C" void key_discard(void) {}
void focus_invalidate() {}

extern "C" volatile unsigned evo_flowce_splash_calls;
volatile unsigned evo_flowce_splash_calls;

extern "C" void evo_flowce_present(void) {
    const unsigned short *palette = ui_host_palette();
    volatile uint16_t *draw = (volatile uint16_t *)0x2006d800u;
    for (unsigned i = 0; i < UI_W * UI_H; ++i)
        draw[i] = evo4_rgb555_to_rgb565(palette[ui_fb[i]]);
}

extern "C" void evo_flowce_splash(void) {
    ui_set_theme(&ui_theme_paper);
    focus_splash(1);
    evo_flowce_present();
    ++evo_flowce_splash_calls;
}
