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
    measuring_ = i2c_write(dev_, ready_cmd, 2) && i2c_read(dev_, ready, 3) && sensirion_words_ok(ready, 3);
    return measuring_;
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

// --- diagnostics (Sps30Port), used only by sps30_probe in the sampler task ---

bool Sps30::send_command(uint16_t command)
{
    if (dev_ == nullptr) {
        return false;
    }
    const uint8_t cmd[2] = {static_cast<uint8_t>(command >> 8), static_cast<uint8_t>(command & 0xFF)};
    return i2c_write(dev_, cmd, 2);
}

bool Sps30::read_words(uint16_t command, uint8_t* out, int len)
{
    return send_command(command) && i2c_read(dev_, out, len) && sensirion_words_ok(out, len);
}

namespace {

// Text from [c c crc]... words, up to the first NUL; non-printable characters become '?'.
std::string words_to_text(const uint8_t* buf, int len)
{
    std::string s;
    for (int i = 0; i + 2 < len; i += 3) {
        for (int k = 0; k < 2; ++k) {
            const char c = static_cast<char>(buf[i + k]);
            if (c == '\0') {
                return s;
            }
            s += (c >= 0x20 && c < 0x7F) ? c : '?';
        }
    }
    return s;
}

uint32_t words_to_u32(const uint8_t* p)
{
    return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[3]) << 8) | p[4];
}

}  // namespace

bool Sps30::read_version(int& major, int& minor)
{
    uint8_t buf[3];
    if (!read_words(0xD100, buf, sizeof buf)) {
        return false;
    }
    major = buf[0];
    minor = buf[1];
    return true;
}

bool Sps30::read_product(std::string& out)
{
    uint8_t buf[12];
    if (!read_words(0xD002, buf, sizeof buf)) {
        return false;
    }
    out = words_to_text(buf, sizeof buf);
    return true;
}

bool Sps30::read_serial(std::string& out)
{
    uint8_t buf[48];
    if (!read_words(0xD033, buf, sizeof buf)) {
        return false;
    }
    out = words_to_text(buf, sizeof buf);
    return true;
}

bool Sps30::read_cleaning_interval(uint32_t& seconds)
{
    uint8_t buf[6];
    if (!read_words(0x8004, buf, sizeof buf)) {
        return false;
    }
    seconds = words_to_u32(buf);
    return true;
}

bool Sps30::read_status(uint32_t& raw)
{
    // Read Device Status Register (0xD206); the register is not cleared here.
    uint8_t buf[6];
    if (!read_words(0xD206, buf, sizeof buf)) {
        return false;
    }
    raw = words_to_u32(buf);
    return true;
}

int Sps30::data_ready()
{
    uint8_t buf[3];
    if (!send_command(0x0202) || !i2c_read(dev_, buf, sizeof buf)) {
        return -1;
    }
    if (!sensirion_words_ok(buf, sizeof buf) || buf[0] != 0 || buf[1] > 1) {
        return -2;
    }
    return buf[1];
}

bool Sps30::read_frame(Sps30Frame& out)
{
    uint8_t buf[60];
    if (!send_command(0x0300) || !i2c_read(dev_, buf, sizeof buf)) {
        return false;
    }
    for (int i = 0; i < kSps30FrameValues; ++i) {
        const uint8_t* p = &buf[i * 6];
        out.crc_ok[i] = sensirion_crc8(p, 2) == p[2] && sensirion_crc8(p + 3, 2) == p[5];
        out.value[i] = out.crc_ok[i] ? word_pair_to_float(p) : 0.0;
    }
    return true;
}

bool Sps30::stop_measurement()
{
    if (!send_command(0x0104)) {
        return false;
    }
    measuring_ = false;
    delay_ms(20);
    return true;
}

bool Sps30::reset_sensor()
{
    if (!send_command(0xD304)) {
        return false;
    }
    measuring_ = false;
    delay_ms(100);  // datasheet: wait 100 ms after Device Reset
    return true;
}

bool Sps30::start_measurement()
{
    if (dev_ == nullptr) {
        return false;
    }
    uint8_t cmd[5] = {0x00, 0x10, 0x03, 0x00, 0};
    cmd[4] = sensirion_crc8(&cmd[2], 2);
    if (!i2c_write(dev_, cmd, sizeof cmd)) {
        return false;
    }
    measuring_ = true;
    delay_ms(20);
    return true;
}

bool Sps30::start_fan_cleaning()
{
    // Start Fan Cleaning (0x5607): only in measurement mode; the sensor cleans for ~10 s.
    return measuring_ && send_command(0x5607);
}
