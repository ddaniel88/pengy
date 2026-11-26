// Measurement fields and structures passed between sensors, windows and sending.
// This file does not depend on ESP-IDF (it can be tested on a PC).
#pragma once

#include <cstdint>

// Canonical fields. Output names are the same as in the MicroPython version with
// SPS30 + BME280 (pm1, pm2_5, pm4, pm10, temperature, humidity, pressure),
// so the database does not have to change. SEN55 and SDS011 now use the same names.
enum class Field : uint8_t {
    Pm1,
    Pm25,
    Pm4,
    Pm10,
    Temperature,  // °C
    Humidity,     // %
    Pressure,     // hPa
    VocIndex,
    NoxIndex,
    Count
};

constexpr int kFieldCount = static_cast<int>(Field::Count);

inline int field_index(Field f) { return static_cast<int>(f); }

inline const char* field_name(Field f)
{
    static const char* const kNames[kFieldCount] = {
        "pm1", "pm2_5", "pm4", "pm10",
        "temperature", "humidity", "pressure",
        "voc_index", "nox_index",
    };
    return kNames[field_index(f)];
}

inline bool is_pm(Field f) { return field_index(f) <= field_index(Field::Pm10); }

// One sample (one reading of all sensors). A field that was not measured has has=false.
struct Sample {
    double value[kFieldCount] = {};
    bool has[kFieldCount] = {};

    void set(Field f, double v)
    {
        value[field_index(f)] = v;
        has[field_index(f)] = true;
    }

    bool empty() const
    {
        for (bool h : has) {
            if (h) {
                return false;
            }
        }
        return true;
    }
};

// Result of a minute or of an average over several minutes.
struct Record {
    int64_t ts = 0;          // unix seconds (minute: start of the minute)
    uint16_t count = 0;      // number of samples (minute) or number of minutes (average)
    bool pm_rejected = false;  // PM group omitted under the PM rule
    double value[kFieldCount] = {};
    bool has[kFieldCount] = {};

    bool has_field(Field f) const { return has[field_index(f)]; }
    double get(Field f) const { return value[field_index(f)]; }

    bool has_any() const
    {
        for (bool h : has) {
            if (h) {
                return true;
            }
        }
        return false;
    }

    bool has_pm() const
    {
        return has_field(Field::Pm1) || has_field(Field::Pm25) ||
               has_field(Field::Pm4) || has_field(Field::Pm10);
    }
};
