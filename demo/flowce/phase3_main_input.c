// FlowCE keyboard adapter for SmartPad callback events on OS 7.1.0.4421.
// The scheduler supplies evo_input_yield() while getkey waits on its fiber.
#include <stdint.h>
#include "k_defs.h"

extern void evo_input_yield(void);
#ifdef EVO_MAIN_DIRECT_POLL
extern void sync_screen(void);
extern uint32_t evo4_ticks_32768(void);
extern void focus_idle(void);
extern void focus_warm(void);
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
#ifdef EVO_MAIN_DIRECT_POLL
volatile unsigned evo_input_idle_calls;
volatile unsigned evo_input_warm_calls;
volatile unsigned evo_input_draw_captures;
#endif
static uint8_t shift, alpha, alpha_lock;

int os_key_flags(void) {
    return (shift ? 1 : 0) | (alpha ? 2 : 0) |
           (alpha_lock ? 4 : 0) | (alpha == 2 ? 8 : 0);
}

int GetSetupSetting(int setting) {
    if (setting != 0x14) return -1;
    if (!alpha) return shift ? 1 : 0;
    if (!alpha_lock) return alpha == 2 ? 8 : 4;
    return alpha == 2 ? 0x88 : 0x84;
}

void lock_alpha(void) { alpha = 2; alpha_lock = 1; shift = 0; }
void reset_kbd(void) { shift = alpha = alpha_lock = 0; }
int handle_f5(void) {
    alpha_lock = alpha_lock ? 3 - alpha_lock : 2;
    alpha = 1;
    return alpha;
}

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
// Y= is a candidate F1 mapping. Selected modifier transitions are checked;
// ON, repeat and full menu behavior are not yet at parity.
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
#ifdef EVO_MAIN_BOOL_LATCH_CONTROL_TRIAL
static unsigned direct_latched;
#else
static uint16_t direct_last_raw;
#endif
#if defined(EVO_MAIN_RAM_RESTORE_TRIAL) || defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
static unsigned trial_kill_index;
#endif
static uint16_t direct_capture(void) {
    uint16_t raw = direct_raw();
#ifdef EVO_MAIN_BOOL_LATCH_CONTROL_TRIAL
    // Reproduce the earlier diagnostic for a same-source comparison.
    if (!raw) direct_latched = 0;
    else if (!direct_latched) {
        direct_latched = 1;
        evo_input_offer(raw);
    }
#else
    if (raw != direct_last_raw) {
        // A release-and-next-press can happen during drawing, before this
        // reader observes an empty matrix. Retain the changed key anyway.
        direct_last_raw = raw;
        if (raw) evo_input_offer(raw);
    }
#endif
    return raw;
}
#endif

int key_waiting(void) {
#ifdef EVO_MAIN_DIRECT_POLL
    unsigned before = count;
    (void)direct_capture();
    if (count > before) ++evo_input_draw_captures;
#endif
    return count ? queue[0] : 0;
}
void key_discard(void) { if (count) (void)take(); }
void key_latch(void) {
#ifdef EVO_MAIN_DIRECT_POLL
    unsigned before = count;
    (void)direct_capture();
    if (count > before) ++evo_input_draw_captures;
#endif
}

int evo_input_map(uint16_t raw) {
    if (raw >= 0xe401u && raw <= 0xe40au)
        return KEY_CHAR_0 + raw - 0xe401u;
    // SmartPad delivers completed 2nd+digit tokens, unlike direct polling.
    // Its first six list tokens are contiguous; L7-L9 occupy a second range.
    if (raw >= 0xe830u && raw <= 0xe835u)
        return KEY_LIST1 + raw - 0xe830u;
    if (raw >= 0xe870u && raw <= 0xe872u)
        return KEY_LIST1 + 6 + raw - 0xe870u;
    // X/T/theta has a token inside the A-Z range. Preserve its FlowCE
    // context-sensitive key code before applying the letter fallback.
    if (raw == 0xe817u) return KEY_CTRL_XTT;
    // Evo sends a completed A-Z token after Alpha. FlowCE's first Alpha
    // press produces lowercase letters (k_csdk.c: decal=32); retain that
    // editor behavior even though the Evo token itself is uppercase.
    if (raw >= 0xe800u && raw <= 0xe819u)
        return KEY_CHAR_A + raw - 0xe800u + 32;
    switch (raw) {
    case 0xe41cu: return KEY_CTRL_EXE;
    case 0xe104u: return KEY_CTRL_FRACCNVRT;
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
    // Stock Evo editor confirms these completed 2nd+operator tokens:
    // subtract/plus are brackets; multiply/divide are e and pi.
    case 0xe412u: return KEY_CHAR_LBRCKT;
    case 0xe413u: return KEY_CHAR_RBRCKT;
    case 0xe40fu: return KEY_CHAR_EXP;
    case 0xe40du: return KEY_CHAR_PI;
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
    // The guest OS folds 2nd+0 into this completed Catalog token.
    case 0xe03du: return KEY_CTRL_CATALOG;
    // Observed completed 2nd chords, translated to the pinned FlowCE codes.
    case 0xe0cau: return KEY_CTRL_F7;
    case 0xe0d4u: return KEY_CTRL_F8;
    case 0xe03au: return KEY_CTRL_F9;
    case 0xe0c9u: return KEY_CTRL_F10;
    case 0xe0c0u: return KEY_EQW_TEMPLATE;
    case 0xe02eu: return KEY_CTRL_F15;
    case 0xe00cu: return KEY_CTRL_PASTE;
    case 0xe00fu: return KEY_SHIFT_ANS;
    case 0xe43cu: return KEY_CHAR_EXPN;
    case 0xe43eu: return KEY_CHAR_EXPN10;
    case 0xe439u: return KEY_CHAR_ROOT;
    case 0xe42du: return KEY_CHAR_POWROOT;
    case 0xe032u: return KEY_CHAR_EQUAL;
    case 0xe40cu: return KEY_CHAR_E;
    case 0xe440u: return KEY_CHAR_ASIN;
    case 0xe442u: return KEY_CHAR_ACOS;
    case 0xe444u: return KEY_CHAR_ATAN;
    case 0xe40eu: return KEY_CHAR_IMGNRY;
    case 0xe414u: return KEY_CHAR_LBRACE;
    case 0xe415u: return KEY_CHAR_RBRACE;
    case 0xe039u: return KEY_CHAR_LIST;
    case 0xe81bu: return KEY_CHAR_ANS;
    case 0xe010u: return KEY_CHAR_CR;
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

#ifdef EVO_MAIN_DIRECT_POLL
// Use Evo's verified alpha legends, rather than the CE's different physical
// positions. State transitions follow the pinned FlowCE k_csdk.c getkey().
static int direct_alpha(uint16_t raw) {
    static const struct { uint16_t raw; int code; } letters[] = {
        {0xe031u, 'A'}, {0xe6c2u, 'B'}, {0xe02cu, 'C'}, {0xe42cu, 'D'},
        {0xe43fu, 'E'}, {0xe441u, 'F'}, {0xe443u, 'G'}, {0xe42bu, 'H'},
        {0xe41fu, 'I'}, {0xe417u, 'J'}, {0xe410u, 'K'}, {0xe411u, 'L'},
        {0xe42au, 'M'}, {0xe43du, 'N'}, {0xe408u, 'O'}, {0xe409u, 'P'},
        {0xe40au, 'Q'}, {0xe429u, 'R'}, {0xe43bu, 'S'}, {0xe405u, 'T'},
        {0xe406u, 'U'}, {0xe407u, 'V'}, {0xe428u, 'W'}, {0xe41du, 'X'},
        {0xe402u, 'Y'}, {0xe403u, 'Z'},
    };
    for (unsigned i = 0; i < sizeof letters / sizeof letters[0]; ++i)
        if (raw == letters[i].raw)
            return letters[i].code + (alpha == 2 ? 32 : 0);
    switch (raw) {
    case 0xe025u: return KEY_CTRL_F11;
    case 0xe0c7u: return KEY_CTRL_F12;
    case 0xe02du: return KEY_CTRL_F13;
    case 0xe680u: return KEY_CTRL_F14;
    case 0xe0c3u: return KEY_CTRL_F15;
    case 0xe404u: return KEY_CHAR_THETA;
    case 0xe401u: return KEY_CHAR_SPACE;
    case 0xe40bu: return ':';
    case 0xe42eu: return '?';
    case 0xe104u: return '"';
    default: return evo_input_map(raw);
    }
}

static int direct_shift(uint16_t raw) {
    if (raw >= 0xe402u && raw <= 0xe40au)
        return KEY_LIST1 + raw - 0xe402u;
    switch (raw) {
    case 0xe025u: return KEY_CTRL_F6;
    case 0xe0c7u: return KEY_CTRL_F7;
    case 0xe02du: return KEY_CTRL_F8;
    case 0xe680u: return KEY_CTRL_F9;
    case 0xe0c3u: return KEY_CTRL_F10;
    case 0xe817u: return KEY_EQW_TEMPLATE;
    case 0xe02cu: return KEY_CTRL_F15;
    case 0xe0c4u: return KEY_CTRL_QUIT;
    case 0xe00eu: return KEY_CTRL_PASTE;
    case 0xe005u: return KEY_CTRL_PAGEDOWN;
    case 0xe003u: return KEY_SHIFT_LEFT;
    case 0xe002u: return KEY_SHIFT_RIGHT;
    case 0xe004u: return KEY_CTRL_PAGEUP;
    case 0xe41cu: return KEY_CHAR_CR;
    case 0xe030u: return KEY_CHAR_LIST;
    case 0xe031u: return KEY_CHAR_EQUAL;
    case 0xe43fu: return KEY_CHAR_ASIN;
    case 0xe441u: return KEY_CHAR_ACOS;
    case 0xe443u: return KEY_CHAR_ATAN;
    case 0xe42cu: return KEY_CHAR_POWROOT;
    case 0xe41fu: return KEY_CHAR_ROOT;
    case 0xe417u: return KEY_CHAR_E;
    case 0xe410u: return KEY_CHAR_LBRACE;
    case 0xe411u: return KEY_CHAR_RBRACE;
    case 0xe43du: return KEY_CHAR_EXPN10;
    case 0xe43bu: return KEY_CHAR_EXPN;
    case 0xe429u: return KEY_CHAR_LBRCKT;
    case 0xe428u: return KEY_CHAR_RBRCKT;
    case 0xe42au: return KEY_CHAR_EXP;
    case 0xe42bu: return KEY_CHAR_PI;
    case 0xe41du: return KEY_SHIFT_ANS;
    case 0xe401u: return KEY_CTRL_CATALOG;
    case 0xe40bu: return KEY_CHAR_IMGNRY;
    case 0xe42eu: return KEY_CHAR_ANS;
    default: return evo_input_map(raw);
    }
}

static int direct_translate(uint16_t raw) {
    int was_alpha = alpha, was_shift = shift;
    shift = 0;
    if (!alpha_lock) alpha = 0;
    if (raw == 0xfffeu) {
        if (alpha_lock) alpha = alpha_lock = 0;
        else if (was_shift) alpha = alpha_lock = 2;
        else {
            alpha = 2;
            if (was_alpha) alpha_lock = alpha = was_alpha;
        }
        return KEY_CTRL_ALPHA;
    }
    if (raw == 0xffffu) {
        if (alpha_lock) alpha = 3 - alpha;
        else shift = !was_shift;
        return KEY_CTRL_SHIFT;
    }
    if (was_alpha) {
        // The letter case belongs to the state before this key was consumed.
        int next_alpha = alpha;
        alpha = was_alpha;
        int code = direct_alpha(raw);
        alpha = next_alpha;
        return code;
    }
    return was_shift ? direct_shift(raw) : evo_input_map(raw);
}
#endif

int getkey(int allow_suspend) {
    (void)allow_suspend;
#ifdef EVO_MAIN_DIRECT_POLL
    sync_screen();
    ++evo_input_waits;
    uint32_t last_idle = evo4_ticks_32768();
    uint32_t last_warm = last_idle;
    unsigned idle_poll = 0;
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
        uint16_t pressed = direct_capture();
        if (count) {
            uint16_t raw = take();
#if defined(EVO_MAIN_RAM_RESTORE_TRIAL) || defined(EVO_MAIN_PIC_OWNED_WORK_TRIAL)
            if (raw == 0xfffdu) {
                trial_kill_index = 1;
                continue;
            }
#endif
            int code = direct_translate(raw);
            evo_input_last_code = code;
            ++evo_input_returns;
            return code;
        }
        if (!pressed) {
            if (!(++idle_poll & 4095u)) {
                uint32_t now = evo4_ticks_32768();
                if (getkey_console && (uint32_t)(now - last_warm) >= 10486u) {
                    focus_warm();
                    ++evo_input_warm_calls;
                    last_warm = now;
                }
                if ((uint32_t)(now - last_idle) >= 5u * 32768u) {
                    focus_idle();
                    sync_screen();
                    ++evo_input_idle_calls;
                    last_idle = now;
                }
            }
            continue;
        }
    }
#else
    for (;;) {
        ++getkey_polls;
        if (count) {
            uint16_t raw = take();
            /* The callback supplies internal Exit for nested screens and
               Quit for FlowCE's normal console/session-save path. */
            int code = raw == 0xfffdu ? KEY_CTRL_QUIT :
                       raw == 0xfffcu ? KEY_CTRL_EXIT : evo_input_map(raw);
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
