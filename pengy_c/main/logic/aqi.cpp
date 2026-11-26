#include "logic/aqi.h"

namespace {
const double kPm25Limits[5] = {10, 20, 25, 50, 75};
const double kPm10Limits[5] = {20, 35, 50, 100, 150};

int level_for(double value, const double* limits)
{
    for (int i = 0; i < 5; ++i) {
        if (value <= limits[i]) {
            return i;
        }
    }
    return 5;
}
}  // namespace

int aqi_level(const Record& minute)
{
    int level = -1;
    if (minute.has_field(Field::Pm25)) {
        level = level_for(minute.get(Field::Pm25), kPm25Limits);
    }
    if (minute.has_field(Field::Pm10)) {
        const int l10 = level_for(minute.get(Field::Pm10), kPm10Limits);
        if (l10 > level) {
            level = l10;
        }
    }
    return level;
}
