#ifndef FLOWCE_EVO_PHASE4_SERVICES_H
#define FLOWCE_EVO_PHASE4_SERVICES_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

enum { EVO4_SCREEN_WIDTH = 320, EVO4_SCREEN_HEIGHT = 240 };
enum { EVO4_KEY_UP = 0xe004, EVO4_KEY_DOWN = 0xe005,
       EVO4_KEY_ENTER = 0xe41c, EVO4_KEY_QUIT = 0xe0c8 };

uint16_t evo4_rgb555_to_rgb565(uint16_t color);
uint16_t evo4_event_key(const uint8_t *event);
uint32_t evo4_rtc_seconds(void);
uint32_t evo4_ticks_32768(void);
void evo4_fill(int x, int y, int width, int height, uint16_t rgb565);
void evo4_line(int x0, int y0, int x1, int y1, uint16_t rgb565);
void evo4_text(int x, int y, const char *text, uint16_t rgb565);
void evo4_number(int x, int y, unsigned value, uint16_t rgb565);
int evo4_flowce_text(int x, int baseline, const char *utf8,
                     uint16_t background, uint16_t ink);
int evo4_flowce_width(const char *utf8, unsigned bytes);

#ifdef __cplusplus
}
#endif
#endif
