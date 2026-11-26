#include "logic/average_window.h"

void AverageWindow::reset()
{
    for (int f = 0; f < kFieldCount; ++f) {
        sum_[f] = 0.0;
        n_[f] = 0;
    }
    minutes_ = 0;
}

void AverageWindow::add(const Record& minute)
{
    for (int f = 0; f < kFieldCount; ++f) {
        if (!minute.has[f]) {
            continue;
        }
        sum_[f] += minute.value[f];
        ++n_[f];
    }
    ++minutes_;
}

Record AverageWindow::result() const
{
    Record r;
    r.count = static_cast<uint16_t>(minutes_);
    for (int f = 0; f < kFieldCount; ++f) {
        if (n_[f] == 0) {
            continue;
        }
        r.value[f] = sum_[f] / n_[f];
        r.has[f] = true;
    }
    return r;
}
