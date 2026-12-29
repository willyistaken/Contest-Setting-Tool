// CMS manager: manager FROM_SOLUTION TO_SOLUTION, with the test input on stdin.
// Score (0 to 1) goes to stdout, the message to stderr.
//
// Protocol: "? y" asks whether the secret is at most y and is answered "1" or
// "0"; "! x" is the final answer.
#include <csignal>
#include <fstream>
#include <iostream>

int main(int argc, char* argv[]) {
    if (argc != 3) {
        return 1;
    }
    std::signal(SIGPIPE, SIG_IGN);
    int secret;
    std::cin >> secret;

    // Open in this order: the solution opens its input first, then its output.
    std::ofstream to_solution(argv[2]);
    std::ifstream from_solution(argv[1]);

    bool correct = false;
    int queries = 0;
    char kind;
    int value;
    while (from_solution >> kind >> value) {
        if (kind == '?' && ++queries <= 20) {
            to_solution << (secret <= value) << std::endl;
        } else {
            correct = kind == '!' && value == secret;
            break;
        }
    }
    std::cout << (correct ? 1 : 0) << '\n';
    std::cerr << (correct ? "translate:success" : "translate:wrong") << '\n';
}
