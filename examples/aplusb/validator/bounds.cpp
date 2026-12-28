#include <charconv>
#include <iostream>
#include <string>
#include <system_error>

bool in_bounds(const std::string& token) {
    constexpr long long limit = 1'000'000'000;
    const char* end = token.data() + token.size();
    long long value;
    const auto [next, error] = std::from_chars(token.data(), end, value);
    return error == std::errc{} && next == end && value >= -limit && value <= limit;
}

int main() {
    std::string a, b, extra;
    if (!(std::cin >> a >> b) || !in_bounds(a) || !in_bounds(b) || (std::cin >> extra)) {
        std::cerr << "Expected exactly two integers in [-1000000000, 1000000000].\n";
        return 1;
    }
}
