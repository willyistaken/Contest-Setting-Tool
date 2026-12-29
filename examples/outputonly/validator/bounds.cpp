#include <charconv>
#include <iostream>
#include <string>
#include <system_error>

int main() {
    std::string token, extra;
    if (!(std::cin >> token) || (std::cin >> extra)) {
        std::cerr << "Expected exactly one integer.\n";
        return 1;
    }
    const char* end = token.data() + token.size();
    int n;
    const auto [next, error] = std::from_chars(token.data(), end, n);
    if (error != std::errc{} || next != end || n < 1 || n > 1'000'000'000) {
        std::cerr << "Expected an integer in [1, 1000000000].\n";
        return 1;
    }
}
