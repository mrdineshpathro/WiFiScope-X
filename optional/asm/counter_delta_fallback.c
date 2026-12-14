#include <stdint.h>

/* Portable fallback for targets without the optional x86-64 assembly routine. */
uint64_t wifiscope_counter_delta(uint64_t previous, uint64_t current) {
    return current >= previous ? current - previous : current;
}
