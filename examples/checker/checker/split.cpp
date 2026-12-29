// CMS comparator: checker INPUT ANSWER OUTPUT.
// Score (0 to 1) goes to stdout, the message to stderr.
#include <fstream>
#include <iostream>
#include <string>

int main(int argc, char* argv[]) {
    if (argc != 4) {
        return 1;
    }
    std::ifstream input(argv[1]), output(argv[3]);
    long long n, a, b;
    std::string extra;
    input >> n;
    const bool correct = output >> a >> b && !(output >> extra)
        && a >= 1 && a < n && b == n - a;
    std::cout << (correct ? 1 : 0) << '\n';
    std::cerr << (correct ? "translate:success" : "translate:wrong") << '\n';
}
