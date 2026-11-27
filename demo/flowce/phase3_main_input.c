// FlowCE keyboard adapter for SmartPad callback events on OS 7.1.0.4421.
// The scheduler supplies evo_input_yield() while getkey waits on its fiber.
#include <stdint.h>
#include "k_defs.h"

extern void evo_input_yield(void);

static uint16_t queue[8];
static unsigned count;
volatile char getkey_console;
volatile unsigned getkey_polls;
volatile unsigned evo_input_dropped;
volatile unsigned evo_input_unmapped;
volatile unsigned evo_input_waits;
volatile unsigned evo_input_returns;
volatile int evo_input_last_code;

void evo_input_offer(uint16_t raw) {
    if (!raw) return;
    if (count == sizeof queue / sizeof queue[0]) {
        ++evo_input_dropped;
        return;
    }
    queue[count++] = raw;
}

static uint16_t take(void) {
    uint16_t raw = queue[0];
    for (unsigned i = 1; i < count; ++i) queue[i - 1] = queue[i];
    --count;
    return raw;
}

int key_waiting(void) { return count ? queue[0] : 0; }
void key_discard(void) { if (count) (void)take(); }
void key_latch(void) { /* callbacks already retain every offered press */ }

int evo_input_map(uint16_t raw) {
    if (raw >= 0xe401u && raw <= 0xe40au)
        return KEY_CHAR_0 + raw - 0xe401u;
    if (raw >= 0xe800u && raw <= 0xe819u)
        return KEY_CHAR_A + raw - 0xe800u;
    switch (raw) {
    case 0xe41cu: return KEY_CTRL_EXE;
    case 0xe00eu: return KEY_CTRL_DEL;
    case 0xe00bu: return KEY_CTRL_AC;
    case 0xe003u: return KEY_CTRL_LEFT;
    case 0xe002u: return KEY_CTRL_RIGHT;
    case 0xe004u: return KEY_CTRL_UP;
    case 0xe005u: return KEY_CTRL_DOWN;
    case 0xe428u: return KEY_CHAR_PLUS;
    case 0xe429u: return KEY_CHAR_MINUS;
    case 0xe42au: return KEY_CHAR_MULT;
    case 0xe42bu: case 0xe6c2u: return KEY_CHAR_DIV;
    case 0xe42cu: return KEY_CHAR_POW;
    case 0xe42eu: return KEY_CHAR_PMINUS;
    case 0xe40bu: return KEY_CHAR_DP;
    case 0xe410u: return KEY_CHAR_LPAR;
    case 0xe411u: return KEY_CHAR_RPAR;
    case 0xe417u: return KEY_CHAR_COMMA;
    case 0xe41du: return KEY_CHAR_STORE;
    case 0xe41fu: return KEY_CHAR_SQUARE;
    case 0xe43du: return KEY_CHAR_LOG;
    case 0xe43bu: return KEY_CHAR_LN;
    case 0xe43fu: return KEY_CHAR_SIN;
    case 0xe441u: return KEY_CHAR_COS;
    case 0xe443u: return KEY_CHAR_TAN;
    case 0xe031u: return KEY_CTRL_SYMB;
    case 0xe034u: return KEY_CTRL_VARS;
    case 0xe02cu: return KEY_CTRL_PRGM;
    case 0xe030u: return KEY_CTRL_STATS;
    case 0xe0c4u: return KEY_CTRL_SETUP;
    case 0xe0c7u: return KEY_CTRL_F2;
    case 0xe02du: return KEY_CTRL_F3;
    case 0xe680u: return KEY_CTRL_F4;
    case 0xe0c3u: return KEY_CTRL_F5;
    case 0xe0c8u: return KEY_CTRL_EXIT;
    default: ++evo_input_unmapped; return KEY_CTRL_NOP;
    }
}

int getkey(int allow_suspend) {
    (void)allow_suspend;
    for (;;) {
        ++getkey_polls;
        if (count) {
            int code = evo_input_map(take());
            evo_input_last_code = code;
            ++evo_input_returns;
            return code;
        }
        ++evo_input_waits;
        evo_input_yield();
    }
}

void GetKey(int *key) { if (key) *key = getkey(0); }
