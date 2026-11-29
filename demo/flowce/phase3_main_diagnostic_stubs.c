// Diagnostic-only unresolved services for reaching upstream main1() startup.
// Most are placeholders. The opt-in Archive trial provides session and theme
// persistence, but several OS settings and power services remain placeholders.
// Callback graph keys are polled from the observed keypad rows in the guest;
// their physical timing and behavior are unverified.
// Never put this object into a hardware package or call its link a full port.
#include <stdint.h>
#include <stddef.h>
#include <string.h>

extern void focus_status(void);
extern void focus_status_msg(const char *);
extern void evo_main_fiber_done(void) __attribute__((noreturn));
extern uint32_t evo4_ticks_32768(void);

void *_atexit_functions;
volatile char oom_hit, oom_soft;
void *oom_reserve;
char end;
volatile unsigned evo_diagnostic_missing_calls;
volatile unsigned evo_diagnostic_file_reads;
volatile unsigned evo_diagnostic_file_writes;
volatile unsigned evo_diagnostic_stops;
char evo_diagnostic_stop_reason[64];
static void (*quit_handler)(void);
#ifdef EVO_MAIN_RTC_SET_TRIAL
volatile unsigned evo_rtc_set_calls;
volatile uint32_t evo_rtc_set_before;
volatile uint32_t evo_rtc_set_after;
#endif

void _fini(void) {}
void SetQuitHandler(void (*handler)(void)) { quit_handler = handler; }
#if defined(EVO_MAIN_BATTERY_CACHE_TRIAL)
// OS 7.1.0.4421 power check writes this class (0 = full, 7 = lowest).
// A separate firmware threshold callback reads it to restore GPIO pins.
// Reading the byte avoids changing the comparator outputs inside FlowEVO.
volatile unsigned evo_battery_cache_reads;
volatile unsigned evo_battery_cache_raw;
volatile unsigned evo_battery_cache_invalid;
int evo_battery_level(void) {
    unsigned raw = *(volatile const uint8_t *)0x20013600u;
    ++evo_battery_cache_reads;
    evo_battery_cache_raw = raw;
    if (raw > 7u) { ++evo_battery_cache_invalid; return 4; }
    return (int)(((7u - raw) * 4u + 3u) / 7u);
}
#elif defined(EVO_MAIN_BATTERY_TRIAL)
// OS 7.1.0.4421 image 0, NS alias. The stock firmware calls this routine
// from its battery UI at 0x00104da2 and 0x00104e58. It samples GPIO 11
// after selecting thresholds on pins 5/7/12 and returns a 0..5 level.
// FlowCE's status icon accepts 0..4, so only the full-scale 5 is clamped.
volatile unsigned evo_battery_reads;
volatile int evo_battery_raw;
int evo_battery_level(void) {
    int (*read_level)(void) = (int (*)(void))0x001051d1u;
    int raw = read_level();
    ++evo_battery_reads;
    evo_battery_raw = raw;
    if (raw < 0) return 0;
    return raw > 4 ? 4 : raw;
}
#else
int evo_battery_level(void) { ++evo_diagnostic_missing_calls; return 4; }
#endif
// OS 7.1.0.4421's Mode page has three one-hot selection bytes. The firmware
// image references each address; guest Mode/Calculator/Home state comparisons
// identify their order. All zero is the observed untouched default (radians).
// This address binding is an emulator trial until read on physical hardware.
int evo_get_angle_mode(void) {
    volatile const uint8_t *radian = (volatile const uint8_t *)0x200a89f8u;
    volatile const uint8_t *degree = (volatile const uint8_t *)0x200a8a04u;
    volatile const uint8_t *gradian = (volatile const uint8_t *)0x200a8a10u;
    if (*degree == 1u && *radian == 0u && *gradian == 0u) return 1;
    if (*gradian == 1u && *radian == 0u && *degree == 0u) return 2;
    return 0;
}
int os_get_angle_unit(void) { return evo_get_angle_mode() == 0; }
int iskeydown(int key) { (void)key; ++evo_diagnostic_missing_calls; return 0; }
void evo_keyboard_scan(void) {
#if defined(EVO_MAIN_DIRECT_POLL) || defined(EVO_MAIN_CALLBACK_FIBER_TRIAL)
    // The CE graph's hold loop repaints for every scan. Cap this diagnostic
    // path at roughly 60 frames/s instead of running as fast as the emulator.
    static uint32_t last_scan;
    if (last_scan)
        while ((uint32_t)(evo4_ticks_32768() - last_scan) < 546u) {}
    last_scan = evo4_ticks_32768();
#else
    ++evo_diagnostic_missing_calls;
#endif
}
unsigned evo_keyboard_row(int group) {
#if defined(EVO_MAIN_DIRECT_POLL) || defined(EVO_MAIN_CALLBACK_FIBER_TRIAL)
    volatile const uint16_t *rows = (volatile const uint16_t *)0x40103010u;
    if (group == 7) return rows[7] & 15u; // Down, Left, Right, Up
    if (group == 6) return (rows[6] >> 1) & 6u; // + and - for FlowCE zoom
#else
    (void)group;
    ++evo_diagnostic_missing_calls;
#endif
    return 0u;
}
void os_wait_1ms(int ms) {
#if defined(EVO_MAIN_DIRECT_POLL) || defined(EVO_MAIN_CALLBACK_FIBER_TRIAL)
    if (ms <= 0) return;
    uint32_t start = evo4_ticks_32768();
    uint32_t duration = (uint32_t)ms * 32768u / 1000u;
    while ((uint32_t)(evo4_ticks_32768() - start) < duration) {}
#else
    (void)ms;
    ++evo_diagnostic_missing_calls;
#endif
}
void set_time(int hour, int minute) {
#ifdef EVO_MAIN_RTC_SET_TRIAL
    if ((unsigned)hour >= 24u || (unsigned)minute >= 60u) return;
    volatile uint32_t *rtc_time = (volatile uint32_t *)0x40102044u;
    uint32_t before = *rtc_time;
    uint32_t next = (before & ~((31u << 12) | (63u << 6))) |
                    ((uint32_t)hour << 12) | ((uint32_t)minute << 6);
    *rtc_time = next;
    ++evo_rtc_set_calls;
    evo_rtc_set_before = before;
    evo_rtc_set_after = *rtc_time;
#else
    (void)hour; (void)minute; ++evo_diagnostic_missing_calls;
#endif
}
void statusline(int mode) { (void)mode; focus_status(); }
void statuslinemsg(const char *message, int color) {
    (void)color;
    focus_status_msg(message);
}
#ifdef EVO_MAIN_RAM_FILE_TRIAL
// Diagnostic session and theme buffers. Without Archive mode they vanish on
// Quit; the opt-in Archive adapter writes the corresponding OS modules.
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
extern int evo_archive_save_session(const char *data, unsigned length);
extern int evo_archive_load_session(char *destination, unsigned capacity, unsigned *length);
extern int evo_archive_save_theme(const char *data, unsigned length);
extern int evo_archive_load_theme(char *destination, unsigned capacity, unsigned *length);
extern const char *evo_archive_read_named(const char *name);
extern int evo_archive_read_named_bytes(const char *name, const unsigned char **data,
                                        int *length);
extern int evo_archive_exists_named(const char *name);
extern int evo_archive_save_named(const char *name, const char *data, unsigned length);
extern int evo_archive_list_named(const char *extension, const char **names, int maximum);
static int evo_archive_checked;
static int evo_theme_archive_checked;
#endif
#define EVO_SESSION_CAPACITY 24576u
static char evo_session_bytes[EVO_SESSION_CAPACITY + 1u];
static char evo_theme_bytes[9];
volatile unsigned evo_session_length;
volatile unsigned evo_theme_length;
volatile unsigned evo_file_rejected_writes;

static int same_name(const char *a, const char *b) {
    if (!a || !b) return 0;
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

static int file_slot(const char *name) {
    if (same_name(name, "session.xw")) return 1;
    if (same_name(name, "FocusUI")) return 2;
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    if (name && name[0]) return 3;
#endif
    return 0;
}

int file_exists(const char *name) {
    ++evo_diagnostic_file_reads;
    int slot = file_slot(name);
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    if (slot == 1 && !evo_archive_checked) {
        evo_archive_checked = 1;
        evo_archive_load_session(evo_session_bytes, EVO_SESSION_CAPACITY,
                                 (unsigned *)&evo_session_length);
    }
    if (slot == 2 && !evo_theme_archive_checked) {
        evo_theme_archive_checked = 1;
        evo_archive_load_theme(evo_theme_bytes, sizeof evo_theme_bytes - 1u,
                               (unsigned *)&evo_theme_length);
    }
#endif
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    if (slot == 3) return evo_archive_exists_named(name);
#endif
    return slot == 1 ? evo_session_length != 0u :
           slot == 2 ? evo_theme_length != 0u : 0;
}
const char *read_file(const char *name) {
    ++evo_diagnostic_file_reads;
    int slot = file_slot(name);
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    if (slot == 1 && !evo_archive_checked) {
        evo_archive_checked = 1;
        evo_archive_load_session(evo_session_bytes, EVO_SESSION_CAPACITY,
                                 (unsigned *)&evo_session_length);
    }
    if (slot == 2 && !evo_theme_archive_checked) {
        evo_theme_archive_checked = 1;
        evo_archive_load_theme(evo_theme_bytes, sizeof evo_theme_bytes - 1u,
                               (unsigned *)&evo_theme_length);
    }
#endif
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    if (slot == 3) return evo_archive_read_named(name);
#endif
    if (slot == 1 && evo_session_length) return evo_session_bytes;
    if (slot == 2 && evo_theme_length) return evo_theme_bytes;
    return 0;
}
int write_file(const char *name, const char *data, int length) {
    ++evo_diagnostic_file_writes;
    int slot = file_slot(name);
    unsigned capacity = slot == 1 || slot == 3 ? EVO_SESSION_CAPACITY :
                        slot == 2 ? sizeof evo_theme_bytes - 1u : 0u;
    if (!data || length <= 0 || (unsigned)length > capacity) {
        ++evo_file_rejected_writes;
        return 0;
    }
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    if (slot == 3) return evo_archive_save_named(name, data, (unsigned)length);
#endif
    char *destination = slot == 1 ? evo_session_bytes : evo_theme_bytes;
    for (int i = 0; i < length; ++i) destination[i] = data[i];
    destination[length] = 0;
    if (slot == 1) {
        evo_session_length = (unsigned)length;
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
        evo_archive_checked = 1;
        if (!evo_archive_save_session(data, (unsigned)length)) return 0;
#endif
    }
    else {
        evo_theme_length = (unsigned)length;
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
        evo_theme_archive_checked = 1;
        if (!evo_archive_save_theme(data, (unsigned)length)) return 0;
#endif
    }
    return 1;
}
#else
int file_exists(const char *name) { (void)name; ++evo_diagnostic_file_reads; return 0; }
const char *read_file(const char *name) {
    (void)name;
    ++evo_diagnostic_file_reads;
    return 0;
}
int write_file(const char *name, const char *data, int length) {
    (void)name; (void)data; (void)length;
    ++evo_diagnostic_file_writes;
    return 0;
}
#endif
int os_file_browser(const char **names, int maximum, const char *extension, int storage) {
#ifdef EVO_MAIN_RAM_FILE_TRIAL
    (void)storage;
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    if (!evo_archive_checked) {
        evo_archive_checked = 1;
        evo_archive_load_session(evo_session_bytes, EVO_SESSION_CAPACITY,
                                 (unsigned *)&evo_session_length);
    }
#endif
    if (names && maximum > 1) {
        int count = 0;
        if (same_name(extension, "*.xw") && evo_session_length)
            names[count++] = "session.xw";
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
        count += evo_archive_list_named(extension, names + count, maximum - count);
#endif
        if (count) return count;
    }
#else
    (void)names; (void)maximum; (void)extension; (void)storage;
#endif
    ++evo_diagnostic_missing_calls;
    return 0;
}
int evo_equation_read(const char *name, const unsigned char **data, int *length) {
    if (data) *data = 0;
    if (length) *length = 0;
#ifdef EVO_MAIN_OS_EQUATION_TRIAL
    extern int evo_os_equation_read(const char *, const unsigned char **, int *);
    if (evo_os_equation_read(name, data, length)) return 1;
#endif
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    extern int evo_archive_read_named_bytes(const char *, const unsigned char **, int *);
    char archive_name[5];
    if (name && name[0] == '^' && (unsigned char)name[1] >= 0x10u &&
        (unsigned char)name[1] <= 0x19u && name[2] == 0) {
        const unsigned char *record_data = 0;
        int record_length = 0;
        archive_name[0] = 'E'; archive_name[1] = 'Q'; archive_name[2] = 'Y';
        archive_name[3] = (unsigned char)name[1] == 0x19u ? '0' :
                          '1' + (char)((unsigned char)name[1] - 0x10u);
        archive_name[4] = 0;
        ++evo_diagnostic_file_reads;
        if (!evo_archive_read_named_bytes(archive_name, &record_data, &record_length) ||
            record_length < 3 ||
            ((unsigned)record_data[0] | ((unsigned)record_data[1] << 8)) !=
                (unsigned)(record_length - 2)) return 0;
        if (data) *data = record_data + 2;
        if (length) *length = record_length - 2;
        return 1;
    }
#endif
    (void)name;
    ++evo_diagnostic_file_reads;
    return 0;
}
int evo_equation_write(const char *name, const unsigned char *data, unsigned length) {
#ifdef EVO_MAIN_OS_EQUATION_TRIAL
    extern int evo_os_equation_write(const char *, const unsigned char *, unsigned);
    int os_result = evo_os_equation_write(name, data, length);
    if (os_result > 0) {
#if defined(EVO_MAIN_OS_EQUATION_MIRROR_TRIAL) && defined(EVO_MAIN_ARCHIVE_FILE_TRIAL)
        extern int evo_archive_save_named(const char *, const char *, unsigned);
        extern volatile unsigned evo_os_equation_mirror_hits;
        extern volatile unsigned evo_os_equation_mirror_failures;
        char archive_name[5] = {'E', 'Q', 'Y',
            (char)('1' + (unsigned char)name[1] - 0x10u), 0};
        if (evo_archive_save_named(archive_name, (const char *)data, length))
            ++evo_os_equation_mirror_hits;
        else
            ++evo_os_equation_mirror_failures;
#endif
        ++evo_diagnostic_file_writes;
        return 1;
    }
    if (os_result < 0) {
        ++evo_diagnostic_file_writes;
        return 0;
    }
#endif
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
    extern int evo_archive_save_named(const char *, const char *, unsigned);
    char archive_name[5];
    if (name && name[0] == '^' && (unsigned char)name[1] >= 0x10u &&
        (unsigned char)name[1] <= 0x19u && name[2] == 0 && data && length) {
        if (length < 3 ||
            ((unsigned)data[0] | ((unsigned)data[1] << 8)) != length - 2u)
            return 0;
        archive_name[0] = 'E'; archive_name[1] = 'Q'; archive_name[2] = 'Y';
        archive_name[3] = (unsigned char)name[1] == 0x19u ? '0' :
                          '1' + (char)((unsigned char)name[1] - 0x10u);
        archive_name[4] = 0;
        ++evo_diagnostic_file_writes;
        return evo_archive_save_named(archive_name, (const char *)data, length);
    }
#endif
    (void)name; (void)data; (void)length;
    ++evo_diagnostic_file_writes;
    return 0;
}
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
/* FEVN named file MATA..MATJ contains EVM1, dimensions, then LE binary64
 * elements in row-major order. An upstream import calls dims before elements;
 * caching avoids scanning the full Archive for every cell. */
#ifdef EVO_MAIN_OS_MATRIX_TRIAL
extern int evo_os_matrix_dims(const char *, int *, int *);
extern int evo_os_matrix_element(const char *, int, int, double *);
static unsigned evo_matrix_is_os;
#endif
static const unsigned char *evo_matrix_data;
static char evo_matrix_name;
static unsigned evo_matrix_rows, evo_matrix_columns;

static int matrix_name(const char *name, char archive_name[5]) {
    if (!name || name[0] < 'A' || name[0] > 'J' || name[1]) return 0;
    archive_name[0] = 'M'; archive_name[1] = 'A';
    archive_name[2] = 'T'; archive_name[3] = name[0];
    archive_name[4] = 0;
    return 1;
}
#endif

int evo_matrix_dims(const char *name, int *rows, int *columns) {
    if (rows) *rows = 0;
    if (columns) *columns = 0;
    ++evo_diagnostic_file_reads;
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
#ifdef EVO_MAIN_OS_MATRIX_TRIAL
    evo_matrix_is_os = 0;
    if (evo_os_matrix_dims(name, rows, columns) == 0) {
        evo_matrix_is_os = 1;
        return 0;
    }
#endif
    evo_matrix_data = 0;
    evo_matrix_name = 0;
    evo_matrix_rows = evo_matrix_columns = 0;
    char archive_name[5];
    if (!matrix_name(name, archive_name)) return 1;
    const unsigned char *data = 0;
    int length = 0;
    if (!evo_archive_read_named_bytes(archive_name, &data, &length) ||
        !data || length < 16 || memcmp(data, "EVM1", 4) ||
        !data[4] || data[4] > 99 || !data[5] || data[5] > 99 ||
        data[6] || data[7] ||
        (unsigned)length != 8u + 8u * (unsigned)data[4] * (unsigned)data[5])
        return 1;
    evo_matrix_name = name[0];
    evo_matrix_rows = data[4];
    evo_matrix_columns = data[5];
    evo_matrix_data = data + 8;
    if (rows) *rows = (int)evo_matrix_rows;
    if (columns) *columns = (int)evo_matrix_columns;
    return 0;
#else
    (void)name;
    return 1;
#endif
}

int evo_matrix_element(const char *name, int row, int column, double *value) {
    if (value) *value = 0.0;
    ++evo_diagnostic_file_reads;
#ifdef EVO_MAIN_ARCHIVE_FILE_TRIAL
#ifdef EVO_MAIN_OS_MATRIX_TRIAL
    if (evo_matrix_is_os)
        return evo_os_matrix_element(name, row, column, value);
#endif
    if (!name || !value || name[0] != evo_matrix_name || name[1] ||
        !evo_matrix_data || row < 1 || column < 1 ||
        (unsigned)row > evo_matrix_rows ||
        (unsigned)column > evo_matrix_columns) return 1;
    const unsigned char *cell = evo_matrix_data +
        8u * ((unsigned)(row - 1) * evo_matrix_columns + (unsigned)(column - 1));
    /* Reject NaN and infinities; the CE real-number import expects a value. */
    if ((cell[7] & 0x7fu) == 0x7fu && (cell[6] & 0xf0u) == 0xf0u) return 1;
    memcpy(value, cell, sizeof *value);
    return 0;
#else
    (void)name; (void)row; (void)column;
    return 1;
#endif
}
__attribute__((noreturn)) void evo_flowce_stop(const char *reason) {
    unsigned i = 0;
    if (reason) {
        while (i + 1 < sizeof evo_diagnostic_stop_reason && reason[i]) {
            evo_diagnostic_stop_reason[i] = reason[i];
            ++i;
        }
    }
    evo_diagnostic_stop_reason[i] = 0;
    ++evo_diagnostic_stops;
#ifdef EVO_MAIN_DIRECT_POLL
    for (;;) __asm volatile("bkpt #0");
#else
    evo_main_fiber_done();
#endif
}
