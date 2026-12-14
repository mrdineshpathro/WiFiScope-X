CC ?= cc
CFLAGS ?= -O2 -std=c11 -Wall -Wextra -Werror

.PHONY: all clean
all: ifstats

ifstats: ifstats.c
	$(CC) $(CFLAGS) -o $@ $<

clean:
	rm -f ifstats
