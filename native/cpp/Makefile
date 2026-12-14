CXX ?= c++
CXXFLAGS ?= -O2 -std=c++17 -Wall -Wextra -Werror

.PHONY: all clean
all: stream_aggregator

stream_aggregator: stream_aggregator.cpp
	$(CXX) $(CXXFLAGS) -o $@ $<

clean:
	rm -f stream_aggregator
