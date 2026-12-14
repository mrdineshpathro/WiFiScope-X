#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>

struct Counter {
    std::uint64_t rx = 0;
    std::uint64_t tx = 0;
    double timestamp = 0;
    bool initialized = false;
};

static std::string json_escape(const std::string &value) {
    std::ostringstream output;
    for (unsigned char ch : value) {
        switch (ch) {
            case '"': output << '\\' << '"'; break;
            case '\\': output << '\\' << '\\'; break;
            case '\n': output << '\\' << 'n'; break;
            case '\r': output << '\\' << 'r'; break;
            case '\t': output << '\\' << 't'; break;
            default:
                if (ch < 0x20) output << '\\' << 'u' << "00" << std::hex << std::setw(2) << std::setfill('0') << static_cast<unsigned>(ch) << std::dec;
                else output << static_cast<char>(ch);
        }
    }
    return output.str();
}

static bool parse_counter(const std::string &text, std::uint64_t &value) {
    if (text.empty() || text.front() == '-') return false;
    const char *begin = text.data();
    const char *end = begin + text.size();
    const auto parsed = std::from_chars(begin, end, value);
    return parsed.ec == std::errc{} && parsed.ptr == end;
}

static std::uint64_t delta(std::uint64_t previous, std::uint64_t current) {
    return current >= previous ? current - previous : current;
}

int main(int argc, char **argv) {
    bool self_test = argc == 2 && std::string(argv[1]) == "--self-test";
    if (argc > 2 || (argc == 2 && !self_test)) {
        std::cerr << "usage: " << argv[0] << " [--self-test]\n";
        return 2;
    }
    std::unordered_map<std::string, Counter> previous;
    std::string line;
    unsigned rows = 0;
    bool ok = true;
    while (std::getline(std::cin, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream input(line);
        double timestamp;
        std::string interface, rx_text, tx_text, extra;
        std::uint64_t rx, tx;
        if (!(input >> timestamp >> interface >> rx_text >> tx_text) || (input >> extra) ||
            !std::isfinite(timestamp) || timestamp < 0 || !parse_counter(rx_text, rx) || !parse_counter(tx_text, tx)) {
            std::cerr << "invalid sample at line " << (rows + 1) << '\n';
            return 1;
        }
        Counter &old = previous[interface];
        std::uint64_t rx_delta = old.initialized ? delta(old.rx, rx) : 0;
        std::uint64_t tx_delta = old.initialized ? delta(old.tx, tx) : 0;
        double elapsed = old.initialized ? std::max(0.0, timestamp - old.timestamp) : 0.0;
        double rx_rate = elapsed > 0 ? static_cast<double>(rx_delta) / elapsed : 0.0;
        double tx_rate = elapsed > 0 ? static_cast<double>(tx_delta) / elapsed : 0.0;
        old = Counter{rx, tx, timestamp, true};
        std::cout << std::setprecision(12)
                  << "{\"timestamp\":" << timestamp
                  << ",\"interface\":\"" << json_escape(interface) << "\""
                  << ",\"rx_delta_bytes\":" << rx_delta
                  << ",\"tx_delta_bytes\":" << tx_delta
                  << ",\"rx_bytes_per_second\":" << rx_rate
                  << ",\"tx_bytes_per_second\":" << tx_rate
                  << ",\"scope\":\"host_interface\"}\n";
        if (self_test && rows == 1 && (rx_delta != 500 || tx_delta != 600 || rx_rate != 500 || tx_rate != 600)) ok = false;
        ++rows;
    }
    if (self_test) {
        if (!ok || rows < 2) {
            std::cerr << "stream aggregator self-test failed\n";
            return 1;
        }
        std::cerr << "stream aggregator self-test: ok\n";
    }
    return 0;
}
