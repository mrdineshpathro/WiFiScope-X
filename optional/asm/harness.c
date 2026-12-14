#include <stdint.h>
#include <stdio.h>

uint64_t wifiscope_counter_delta(uint64_t previous, uint64_t current);

int main(void) {
    if (wifiscope_counter_delta(100, 150) != 50) return 1;
    if (wifiscope_counter_delta(150, 10) != 10) return 1;
    if (wifiscope_counter_delta(0, UINT64_MAX) != UINT64_MAX) return 1;
    puts("assembly counter delta self-test: ok");
    return 0;
}
