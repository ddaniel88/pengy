// Collects the samples of one minute and computes the average per field.
//
// PM rule (same as in the MicroPython version): if at least one PM value in the
// minute is outside 0..1000 µg/m³ or is not a finite number, the whole PM group
// of that minute is omitted. The value is not clamped to 1000 and not replaced with zero.
// Meteo fields are still sent. 0 and 1000 are valid values.
// Since 2026-12-14_01: if PM1, PM2.5 and PM10 are all present in a sample and all
// strictly below 1 µg/m³, the whole PM group of that minute is omitted the same way.
// Exactly 1 is valid; a sensor without one of the three channels is not affected.
#pragma once

#include "logic/measurement.h"

bool pm_value_valid(double v);

// PM rule for one sample: false if the PM group of this sample must be omitted
// (any PM value outside 0..1000 or not finite, or PM1, PM2.5 and PM10 all < 1).
// Used by MinuteWindow::add() and by the SPS30 diagnostics (sps30_probe).
bool pm_sample_valid(const Sample& s);

// Average of the sorted values; if trim=true and there are more than 2 values,
// one smallest and one largest value are discarded. n must be > 0.
double trimmed_mean(const double* values, int n, bool trim);

class MinuteWindow {
public:
    static constexpr int kMaxSamples = 64;

    void reset();
    void add(const Sample& s);
    Record close(bool trim) const;  // does not clear the window; the caller sets ts
    int samples() const { return samples_; }

private:
    double values_[kFieldCount][kMaxSamples] = {};
    int count_[kFieldCount] = {};
    int samples_ = 0;
    bool pm_rejected_ = false;
};
