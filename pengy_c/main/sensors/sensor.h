// Common sensor interface. Each read() reads ONE sample and returns
// quickly (milliseconds); there is no multi-second waiting as in the MicroPython version.
#pragma once

#include "logic/measurement.h"

enum class ReadResult {
    Ok,      // sample written to out
    NoData,  // the sensor works, but there is no new data right now
    Error,   // communication or CRC error
};

class Sensor {
public:
    virtual ~Sensor() = default;
    virtual const char* name() const = 0;
    // Starts measurement. Called at startup and after a series of errors.
    virtual bool begin() = 0;
    virtual ReadResult read(Sample& out) = 0;
};
