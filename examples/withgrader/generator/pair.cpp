#include <iostream>

int main(int argc, char* argv[]) {
    if (argc != 3) {
        return 1;
    }
    std::cout << argv[1] << ' ' << argv[2] << '\n';
}
