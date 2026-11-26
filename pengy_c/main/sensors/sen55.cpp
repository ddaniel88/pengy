#include "sensors/sen55.h"

#include "sensors/sensirion.h"

namespace {
constexpr uint8_t kAddress = 0x69;

uint16_t word_at(const uint8_t* buf, int group)
{
    return static_cast<uint16_t>((buf[group * 3] << 8) | buf[group * 3 + 1]);
}

// uint16 value; 0xFFFF means "unknown".
void set_unsigned(Sample& out, Field f, uint16_t raw, double scale)
{
    if (raw != 0xFFFF) {
        out.set(f, raw / scale);
    }
}

// int16 value; 0x7FFF means "unknown".
void set_signed(Sample& out, Field f, uint16_t raw, double scale)
{
    if (raw != 0x7FFF) {
        out.set(f, static_cast<int16_t>(raw) / scale);
    }
}
}  // namespace

bool Sen55::begin()
{
    if (dev_ == nullptr) {
        dev_ = bus_.add_device(kAddress);
    }
    if (dev_ == nullptr) {
        return false;
    }

    // Start Measurement (0x0021): PM + RH/T + VOC + NOx.
    // As with SPS30: success = the sensor answers Data-Ready, even if
    // Start is rejected because the sensor is already measuring (ESP32
    // restart without powering off the sensor).
    const uint8_t cmd[2] = {0x00, 0x21};
    i2c_write(dev_, cmd, 2);
    delay_ms(50);

    const uint8_t ready_cmd[2] = {0x02, 0x02};
    uint8_t ready[3];
    if (!i2c_write(dev_, ready_cmd, 2)) {
        return false;
    }
    delay_ms(20);
    return i2c_read(dev_, ready, 3) && sensirion_words_ok(ready, 3);
}

ReadResult Sen55::read(Sample& out)
{
    if (dev_ == nullptr) {
        return ReadResult::Error;
    }

    // Read Data-Ready Flag (0x0202), execution time 20 ms
    const uint8_t ready_cmd[2] = {0x02, 0x02};
    uint8_t ready[3];
    if (!i2c_write(dev_, ready_cmd, 2)) {
        return ReadResult::Error;
    }
    delay_ms(20);
    if (!i2c_read(dev_, ready, 3) || !sensirion_words_ok(ready, 3)) {
        return ReadResult::Error;
    }
    if ((ready[1] & 0x01) == 0) {
        return ReadResult::NoData;
    }

    // Read Measured Values (0x03C4), execution time 20 ms, 8 words with CRC
    const uint8_t values_cmd[2] = {0x03, 0xC4};
    uint8_t buf[24];
    if (!i2c_write(dev_, values_cmd, 2)) {
        return ReadResult::Error;
    }
    delay_ms(20);
    if (!i2c_read(dev_, buf, sizeof buf) || !sensirion_words_ok(buf, sizeof buf)) {
        return ReadResult::Error;
    }

    set_unsigned(out, Field::Pm1, word_at(buf, 0), 10.0);
    set_unsigned(out, Field::Pm25, word_at(buf, 1), 10.0);
    set_unsigned(out, Field::Pm4, word_at(buf, 2), 10.0);
    set_unsigned(out, Field::Pm10, word_at(buf, 3), 10.0);
    set_signed(out, Field::Humidity, word_at(buf, 4), 100.0);
    set_signed(out, Field::Temperature, word_at(buf, 5), 200.0);
    set_signed(out, Field::VocIndex, word_at(buf, 6), 10.0);
    set_signed(out, Field::NoxIndex, word_at(buf, 7), 10.0);
    return ReadResult::Ok;
}
