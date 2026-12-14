#include "logic/minute_window.h"

#include <cmath>

namespace {
constexpr double kPmMax = 1000.0;
constexpr double kPmLow = 1.0;
}

bool pm_value_valid(double v)
{
    return std::isfinite(v) && v >= 0.0 && v <= kPmMax;
}

double trimmed_mean(const double* values, int n, bool trim)
{
    double sorted[MinuteWindow::kMaxSamples];
    if (n > MinuteWindow::kMaxSamples) {
        n = MinuteWindow::kMaxSamples;
    }

    // Insertion sort: n is small (at most 64).
    for (int i = 0; i < n; ++i) {
        double v = values[i];
        int j = i - 1;
        while (j >= 0 && sorted[j] > v) {
            sorted[j + 1] = sorted[j];
            --j;
        }
        sorted[j + 1] = v;
    }

    int first = 0;
    int last = n;  // exclusive
    if (trim && n > 2) {
        first = 1;
        last = n - 1;
    }
    double sum = 0.0;
    for (int i = first; i < last; ++i) {
        sum += sorted[i];
    }
    return sum / (last - first);
}

void MinuteWindow::reset()
{
    for (int f = 0; f < kFieldCount; ++f) {
        count_[f] = 0;
    }
    samples_ = 0;
    pm_rejected_ = false;
}

bool pm_sample_valid(const Sample& s)
{
    for (int f = 0; f < kFieldCount; ++f) {
        if (s.has[f] && is_pm(static_cast<Field>(f)) && !pm_value_valid(s.value[f])) {
            return false;
        }
    }
    // PM1, PM2.5 and PM10 all present and strictly below 1 µg/m³: reject the
    // whole PM group as well. A missing channel never triggers this rule.
    const int p1 = field_index(Field::Pm1);
    const int p25 = field_index(Field::Pm25);
    const int p10 = field_index(Field::Pm10);
    return !(s.has[p1] && s.has[p25] && s.has[p10] &&
             s.value[p1] < kPmLow && s.value[p25] < kPmLow && s.value[p10] < kPmLow);
}

void MinuteWindow::add(const Sample& s)
{
    if (s.empty()) {
        return;
    }

    // First apply the PM rule to the whole sample.
    const bool pm_ok = pm_sample_valid(s);
    if (!pm_ok) {
        pm_rejected_ = true;
    }

    for (int f = 0; f < kFieldCount; ++f) {
        if (!s.has[f]) {
            continue;
        }
        const bool pm = is_pm(static_cast<Field>(f));
        if (pm && !pm_ok) {
            continue;
        }
        if (!std::isfinite(s.value[f])) {
            continue;
        }
        if (count_[f] < kMaxSamples) {
            values_[f][count_[f]++] = s.value[f];
        }
    }
    ++samples_;
}

Record MinuteWindow::close(bool trim) const
{
    Record r;
    r.count = static_cast<uint16_t>(samples_);
    r.pm_rejected = pm_rejected_;
    for (int f = 0; f < kFieldCount; ++f) {
        if (count_[f] == 0) {
            continue;
        }
        if (pm_rejected_ && is_pm(static_cast<Field>(f))) {
            continue;
        }
        r.value[f] = trimmed_mean(values_[f], count_[f], trim);
        r.has[f] = true;
    }
    return r;
}
