#include "sensors/sps30.h"

#include <cstring>

#include "sensors/sensirion.h"

namespace {
constexpr uint8_t kAddress = 0x69;

float word_pair_to_float(const uint8_t* p)
{
    // p: [b0 b1 crc b2 b3 crc] -> big-endian float b0 b1 b2 b3
    const uint32_t raw = (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[3]) << 8) | p[4];
    float f;
    std::memcpy(&f, &raw, sizeof f);
    return f;
}
}  // namespace

bool Sps30::begin()
{
    if (dev_ == nullptr) {
        dev_ = bus_.add_device(kAddress);
    }
    if (dev_ == nullptr) {
        return false;
    }

    // Start Measurement (0x0010), format: big-endian float (0x03 0x00).
    // If the ESP32 restarts while the sensor stays powered, it is already
    // measuring and Start may be rejected; so the success criterion is that
    // the sensor answers Data-Ready.
    uint8_t cmd[5] = {0x00, 0x10, 0x03, 0x00, 0};
    cmd[4] = sensirion_crc8(&cmd[2], 2);
    i2c_write(dev_, cmd, sizeof cmd);
    delay_ms(20);

    const uint8_t ready_cmd[2] = {0x02, 0x02};
    uint8_t ready[3];
    return i2c_write(dev_, ready_cmd, 2) && i2c_read(dev_, ready, 3) && sensirion_words_ok(ready, 3);
}

ReadResult Sps30::read(Sample& out)
{
    if (dev_ == nullptr) {
        return ReadResult::Error;
    }

    // Read Data-Ready Flag (0x0202)
    const uint8_t ready_cmd[2] = {0x02, 0x02};
    uint8_t ready[3];
    if (!i2c_write(dev_, ready_cmd, 2) || !i2c_read(dev_, ready, 3)) {
        return ReadResult::Error;
    }
    if (!sensirion_words_ok(ready, 3)) {
        return ReadResult::Error;
    }
    if (ready[1] != 1) {
        return ReadResult::NoData;
    }

    // Read Measured Values (0x0300): 10 float values, each 6 bytes with CRC
    const uint8_t values_cmd[2] = {0x03, 0x00};
    uint8_t buf[60];
    if (!i2c_write(dev_, values_cmd, 2) || !i2c_read(dev_, buf, sizeof buf)) {
        return ReadResult::Error;
    }
    if (!sensirion_words_ok(buf, sizeof buf)) {
        return ReadResult::Error;
    }

    // The first four are mass concentrations in µg/m³.
    out.set(Field::Pm1, word_pair_to_float(&buf[0]));
    out.set(Field::Pm25, word_pair_to_float(&buf[6]));
    out.set(Field::Pm4, word_pair_to_float(&buf[12]));
    out.set(Field::Pm10, word_pair_to_float(&buf[18]));
    return ReadResult::Ok;
}
