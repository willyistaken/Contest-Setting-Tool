#include <cstdlib>
#include <iostream>

#include "guess.h"

bool at_most(int y) {
    std::cout << "? " << y << std::endl;
    int reply;
    // The manager stops answering after too many questions.
    if (!(std::cin >> reply)) {
        std::exit(0);
    }
    return reply == 1;
}

int main() {
    const int secret = find_secret(1'000'000);
    std::cout << "! " << secret << std::endl;
}
