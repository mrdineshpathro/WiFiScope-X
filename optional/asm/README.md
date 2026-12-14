# Optional counter delta optimization

The x86-64 implementation follows the System V ABI and returns `current - previous` when the counter is monotonic, or `current` after a reset. `counter_delta_fallback.c` provides the same behavior on other targets. The Python core uses its own portable implementation and does not load this helper.

Run `make test` with GCC. The makefile selects assembly on x86-64 and C elsewhere.
