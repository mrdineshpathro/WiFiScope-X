PYTHON ?= python3
export PYTHONPATH := src

.PHONY: test lint run build-c build-cpp test-native clean

test:
	$(PYTHON) -m unittest discover -s tests -v

lint:
	$(PYTHON) -m compileall -q src tests
	rm -rf src/wifiscope_x/__pycache__ src/wifiscope_x/*/__pycache__ tests/__pycache__

run:
	$(PYTHON) -m wifiscope_x.v2 --help

build-c:
	$(MAKE) -C native/c

build-cpp:
	$(MAKE) -C native/cpp

test-native: build-c build-cpp
	./native/c/ifstats --self-test
	printf '100 eth0 1000 2000\n101 eth0 1500 2600\n' | ./native/cpp/stream_aggregator --self-test
	$(MAKE) -C optional/asm test

clean:
	$(MAKE) -C native/c clean
	$(MAKE) -C native/cpp clean
	$(MAKE) -C optional/asm clean
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
