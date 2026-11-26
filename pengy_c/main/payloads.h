// JSON messages with measurements. The format is the same as in the MicroPython version:
//   minute: {"device":"<uid>","ts":<unix>,"data":{"pm2_5":4.68,...}}
//   agg:    {"device":"<uid>","ts":<unix>,"minutes":10,"count":10,"data":{...}}
// Differences: minute ts is the start of the minute (12:34:00), agg ts is the end of the window,
// "count" is the number of minutes that actually went into the average. Values to 2 decimals.
#pragma once

#include <string>

#include "logic/measurement.h"

std::string payload_minute(const std::string& uid, const Record& minute);
std::string payload_agg(const std::string& uid, const Record& average, int window_minutes);
