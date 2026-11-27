// Link-only placeholders for CE screen, key, clock, and AppVar services.
// These deliberately do not make the image executable on an Evo guest.
#include "giacPCH.h"
#include <stdint.h>

bool freeze = false;
bool freezeturtle = false;
bool isalpha(char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }
void dConsolePut(const char *) {}
void dConsolePutChar(char) {}
void dConsoleRedraw() {}
int confirm(const char *, const char *, bool) { return 0; }
int inputline(const char *, const char *, std::string &, bool, int) { return 0; }
void draw_line(int, int, int, int, int, unsigned short) {}
void draw_circle(int, int, int, int, bool, bool, bool, bool) {}
void draw_filled_circle(int, int, int, int, bool, bool) {}
void draw_rectangle(int, int, int, int, unsigned short) {}
void draw_polygon(std::vector<std::vector<int>> &, int) {}
std::string get_tivar(const char *) { return ""; }

extern "C" {
#ifndef EVO_MAIN_DISPLAY
int clip_ymin;
void clear_screen() {}
int os_draw_string_small(int x, int, int, int, const char *, int) { return x; }
int os_get_pixel(int, int) { return 0; }
void os_set_pixel(int, int, int) {}
#endif
void os_wait_1ms(int) {}
#ifndef EVO_MAIN_DISPLAY
void sync_screen() {}
#endif
void set_time(int, int) {}
#ifndef EVO_MAIN_CLOCK
double millis() { return 0; }
#endif
#ifndef EVO_MAIN_INPUT
void GetKey(int *key) { *key = 0; }
#endif
int iskeydown(int) { return 0; }
int ctrl_c_interrupted(int exception) { return exception; }
volatile uint8_t hostgiac_kb_Data[8];
void _fini() {}
}
