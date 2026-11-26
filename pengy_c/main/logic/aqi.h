// AQI level 0..5 for the LED (same thresholds as aqi_utils.py in the MicroPython version).
#pragma once

#include "logic/measurement.h"

// Returns 0 (best) .. 5 (worst), or -1 if the minute has neither PM2.5 nor PM10.
int aqi_level(const Record& minute);
