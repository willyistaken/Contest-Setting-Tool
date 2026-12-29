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
    int secret;
    const auto [next, error] = std::from_chars(token.data(), end, secret);
    if (error != std::errc{} || next != end || secret < 1 || secret > 1'000'000) {
        std::cerr << "Expected an integer in [1, 1000000].\n";
        return 1;
    }
}
