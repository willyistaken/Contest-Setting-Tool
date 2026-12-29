// Wrong: the sum of the large test does not fit in 32 bits.
#include <cstdint>
#include <iostream>

int main() {
    std::uint32_t n;
    std::cin >> n;
    std::cout << static_cast<std::uint32_t>(n * (n + 1) / 2) << '\n';
}
