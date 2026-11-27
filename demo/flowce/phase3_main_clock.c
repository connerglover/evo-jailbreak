// FlowCE time reads from the Evo OS 7.1.0.4421 guest-visible RTC and timer.
// Setting the OS clock remains a separate, unresolved service.
#include <stdint.h>
#include "phase4_services.h"

void get_time(int *hours, int *minutes) {
    uint32_t seconds = evo4_rtc_seconds();
    if (hours) *hours = (int)(seconds / 3600u);
    if (minutes) *minutes = (int)((seconds / 60u) % 60u);
}

int evo_rtc_hours(void) {
    int hours;
    get_time(&hours, 0);
    return hours;
}

int evo_rtc_minutes(void) {
    int minutes;
    get_time(0, &minutes);
    return minutes;
}

double millis(void) {
    // Keep unsigned wrap semantics. The caller can subtract nearby samples.
    return (double)evo4_ticks_32768() * (1000.0 / 32768.0);
}
