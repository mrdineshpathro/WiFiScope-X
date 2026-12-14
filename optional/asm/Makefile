CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -Werror
ARCH := $(shell uname -m)
ifeq ($(ARCH),x86_64)
CORE := counter_delta_x86_64.S
else
CORE := counter_delta_fallback.c
endif

.PHONY: test clean
test: harness
	./harness

harness: harness.c $(CORE)
	$(CC) $(CFLAGS) -o $@ harness.c $(CORE)

clean:
	rm -f harness
