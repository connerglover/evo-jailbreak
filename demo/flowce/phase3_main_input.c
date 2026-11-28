// FlowCE keyboard adapter for SmartPad callback events on OS 7.1.0.4421.
// The scheduler supplies evo_input_yield() while getkey waits on its fiber.
#include <stdint.h>
#include "k_defs.h"

extern void evo_input_yield(void);
#ifdef EVO_MAIN_DIRECT_POLL
extern void sync_screen(void);
#endif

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

#ifdef EVO_MAIN_DIRECT_POLL
// Diagnostic takeover of the BSP-scanned, guest-visible keypad rows. The
// most ordinary positions mirror the OS 7.1.0.4421 callback-token audit;
// Y= is a candidate F1 mapping. Modifiers, ON, repeat and full menu behavior
// are not yet at parity.
static uint16_t direct_raw(void) {
    static const uint16_t token[8][8] = {
        {0, 0, 0, 0, 0, 0, 0, 0},
        {0xe0c3u, 0xe680u, 0xe02du, 0xe0c7u, 0xe025u, 0xffffu, 0xe0c4u, 0xe00eu},
        {0, 0xe41du, 0xe43bu, 0xe43du, 0xe41fu, 0xe42cu, 0xe031u, 0xfffeu},
        {0xe401u, 0xe402u, 0xe405u, 0xe408u, 0xe417u, 0xe43fu, 0xe6c2u, 0xe817u},
        {0xe40bu, 0xe403u, 0xe406u, 0xe409u, 0xe410u, 0xe441u, 0xe02cu, 0xe030u},
        {0xe42eu, 0xe404u, 0xe407u, 0xe40au, 0xe411u, 0xe443u, 0xe034u, 0},
        {0xe41cu, 0xe104u, 0xe428u, 0xe429u, 0xe42au, 0xe42bu, 0xe00bu, 0},
        {0xe005u, 0xe003u, 0xe002u, 0xe004u, 0, 0, 0, 0},
    };
    volatile const uint16_t *rows = (volatile const uint16_t *)0x40103010u;
#if defined(EVO_MAIN_RAM_RESTORE_TRIAL) || defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
    if ((rows[1] & ((1u << 4) | (1u << 5))) == ((1u << 4) | (1u << 5)))
        return 0xfffdu; // Trial-only: 2nd + Y= injects the upstream kill command.
#endif
    for (unsigned row = 1; row < 8; ++row) {
        unsigned bits = rows[row];
        for (unsigned col = 0; col < 8; ++col)
            if (bits & (1u << col)) return token[row][col];
    }
    return 0;
}
static unsigned direct_latched;
#if defined(EVO_MAIN_RAM_RESTORE_TRIAL) || defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
static unsigned trial_kill_index;
#endif
#endif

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
    case 0xe104u: return KEY_CTRL_FRACCNVRT;
    case 0xe817u: return KEY_CTRL_XTT;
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
    case 0xe025u: return KEY_CTRL_F1;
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
#ifdef EVO_MAIN_DIRECT_POLL
    sync_screen();
    ++evo_input_waits;
    for (;;) {
#if defined(EVO_MAIN_RAM_RESTORE_TRIAL) || defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
        if (trial_kill_index) {
            static const int sequence[] = {'k', 'i', 'l', 'l', KEY_CTRL_EXE};
            int code = sequence[trial_kill_index++ - 1];
            if (trial_kill_index > sizeof sequence / sizeof sequence[0])
                trial_kill_index = 0;
            evo_input_last_code = code;
            ++evo_input_returns;
            return code;
        }
#endif
        uint16_t raw = direct_raw();
        if (!raw) {
            direct_latched = 0;
            continue;
        }
        if (direct_latched) continue;
        direct_latched = 1;
#if defined(EVO_MAIN_RAM_RESTORE_TRIAL) || defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
        if (raw == 0xfffdu) {
            trial_kill_index = 1;
            continue;
        }
#endif
        int code = (raw == 0xffffu ? KEY_CTRL_SHIFT :
                    raw == 0xfffeu ? KEY_CTRL_ALPHA : evo_input_map(raw));
        evo_input_last_code = code;
        ++evo_input_returns;
        return code;
    }
#else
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
#endif
}

void GetKey(int *key) { if (key) *key = getkey(0); }
