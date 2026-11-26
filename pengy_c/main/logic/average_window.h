// Average of several minute results (for the 10-minute aggregate and Sensor.Community).
// Each field is averaged only over the minutes in which it is present.
#pragma once

#include "logic/measurement.h"

class AverageWindow {
public:
    void reset();
    void add(const Record& minute);
    bool empty() const { return minutes_ == 0; }
    int minutes() const { return minutes_; }
    Record result() const;  // the caller sets ts

private:
    double sum_[kFieldCount] = {};
    int n_[kFieldCount] = {};
    int minutes_ = 0;
};
