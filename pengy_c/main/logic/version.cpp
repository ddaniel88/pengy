#include "logic/version.h"

#include <cstring>

namespace {
bool is_digit(char c) { return c >= '0' && c <= '9'; }
}

bool version_is_valid(const char* v)
{
    if (v == nullptr || std::strlen(v) != 13) {
        return false;
    }
    // YYYY-MM-DD_NN
    for (int i = 0; i < 13; ++i) {
        const char c = v[i];
        if (i == 4 || i == 7) {
            if (c != '-') {
                return false;
            }
        } else if (i == 10) {
            if (c != '_') {
                return false;
            }
        } else if (!is_digit(c)) {
            return false;
        }
    }
    return true;
}

bool version_is_newer(const char* candidate, const char* current)
{
    if (!version_is_valid(candidate)) {
        return false;
    }
    if (!version_is_valid(current)) {
        return true;
    }
    return std::strcmp(candidate, current) > 0;
}
