// Wrong: asks too many questions.
#include "guess.h"

int find_secret(int n) {
    for (int y = 1; y < n; ++y) {
        if (at_most(y)) {
            return y;
        }
    }
    return n;
}
