#include "guess.h"

int find_secret(int n) {
    int low = 1, high = n;
    while (low < high) {
        const int middle = (low + high) / 2;
        if (at_most(middle)) {
            high = middle;
        } else {
            low = middle + 1;
        }
    }
    return low;
}
