#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define COUNTER_COUNT 16

static int parse_line(const char *line, char *name, size_t name_size,
                      uint64_t *rx_bytes, uint64_t *tx_bytes) {
    const char *colon = strchr(line, ':');
    if (colon == NULL) return 0;
    size_t raw_length = (size_t)(colon - line);
    while (raw_length > 0 && line[raw_length - 1] == ' ') raw_length--;
    size_t start = 0;
    while (start < raw_length && line[start] == ' ') start++;
    size_t length = raw_length - start;
    if (length == 0 || length >= name_size) return 0;
    memcpy(name, line + start, length);
    name[length] = '\0';

    unsigned long long values[COUNTER_COUNT];
    size_t count = 0;
    const char *cursor = colon + 1;
    while (*cursor != '\0' && count < COUNTER_COUNT) {
        while (*cursor == ' ' || *cursor == '\t') cursor++;
        if (*cursor == '\n' || *cursor == '\r' || *cursor == '\0') break;
        errno = 0;
        char *end = NULL;
        unsigned long long value = strtoull(cursor, &end, 10);
        if (errno != 0 || end == cursor) return 0;
        values[count++] = value;
        cursor = end;
    }
    if (count < 9) return 0;
    *rx_bytes = (uint64_t)values[0];
    *tx_bytes = (uint64_t)values[8];
    return 1;
}

static void json_string(const char *value) {
    putchar('"');
    for (const unsigned char *p = (const unsigned char *)value; *p; p++) {
        if (*p == '"' || *p == '\\') { putchar('\\'); putchar(*p); }
        else if (*p < 0x20) printf("\\u%04x", (unsigned)*p);
        else putchar(*p);
    }
    putchar('"');
}

static int self_test(void) {
    char name[64];
    uint64_t rx = 0, tx = 0;
    const char *fixture = "  test0: 1234 2 0 0 0 0 0 0 9876 3 0 0 0 0 0 0\n";
    if (!parse_line(fixture, name, sizeof(name), &rx, &tx)) return 1;
    if (strcmp(name, "test0") != 0 || rx != 1234 || tx != 9876) return 1;
    puts("ifstats parser self-test: ok");
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "--self-test") == 0) return self_test();
    if (argc != 1 && !(argc == 3 && strcmp(argv[1], "--file") == 0)) {
        fprintf(stderr, "usage: %s [--file /proc/net/dev]\n", argv[0]);
        return 2;
    }
    const char *path = argc == 3 ? argv[2] : "/proc/net/dev";
    FILE *input = fopen(path, "r");
    if (input == NULL) {
        fprintf(stderr, "cannot open %s: %s\n", path, strerror(errno));
        return 1;
    }
    char *line = NULL;
    size_t capacity = 0;
    unsigned line_number = 0;
    int first = 1;
    putchar('[');
    while (getline(&line, &capacity, input) != -1) {
        if (line_number++ < 2) continue;
        char name[128];
        uint64_t rx, tx;
        if (!parse_line(line, name, sizeof(name), &rx, &tx) || strcmp(name, "lo") == 0) continue;
        if (!first) putchar(',');
        first = 0;
        printf("{\"interface\":");
        json_string(name);
        printf(",\"rx_bytes\":%" PRIu64 ",\"tx_bytes\":%" PRIu64 "}", rx, tx);
    }
    free(line);
    fclose(input);
    puts("]");
    return ferror(stdout) ? 1 : 0;
}
