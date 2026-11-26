#include "sensors/bme280.h"

namespace {
constexpr uint8_t kRegChipId = 0xD0;
constexpr uint8_t kRegReset = 0xE0;
constexpr uint8_t kRegCtrlHum = 0xF2;
constexpr uint8_t kRegCtrlMeas = 0xF4;
constexpr uint8_t kRegConfig = 0xF5;
constexpr uint8_t kRegData = 0xF7;
constexpr uint8_t kChipBme280 = 0x60;
constexpr uint8_t kChipBmp280 = 0x58;

uint16_t u16le(const uint8_t* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }
int16_t s16le(const uint8_t* p) { return static_cast<int16_t>(u16le(p)); }
}  // namespace

bool Bme280::write_reg(uint8_t reg, uint8_t value)
{
    const uint8_t buf[2] = {reg, value};
    return i2c_write(dev_, buf, 2);
}

bool Bme280::read_regs(uint8_t reg, uint8_t* buf, size_t len)
{
    return i2c_write_read(dev_, &reg, 1, buf, len);
}

bool Bme280::load_calibration()
{
    uint8_t c[24];
    if (!read_regs(0x88, c, sizeof c)) {
        return false;
    }
    t1_ = u16le(&c[0]);
    t2_ = s16le(&c[2]);
    t3_ = s16le(&c[4]);
    p1_ = u16le(&c[6]);
    p2_ = s16le(&c[8]);
    p3_ = s16le(&c[10]);
    p4_ = s16le(&c[12]);
    p5_ = s16le(&c[14]);
    p6_ = s16le(&c[16]);
    p7_ = s16le(&c[18]);
    p8_ = s16le(&c[20]);
    p9_ = s16le(&c[22]);

    if (!is_bme_) {
        return true;
    }

    uint8_t h[7];
    if (!read_regs(0xA1, &h1_, 1) || !read_regs(0xE1, h, sizeof h)) {
        return false;
    }
    h2_ = s16le(&h[0]);
    h3_ = h[2];
    h4_ = static_cast<int16_t>((static_cast<int8_t>(h[3]) * 16) | (h[4] & 0x0F));
    h5_ = static_cast<int16_t>((static_cast<int8_t>(h[5]) * 16) | (h[4] >> 4));
    h6_ = static_cast<int8_t>(h[6]);
    return true;
}

bool Bme280::begin()
{
    if (dev_ == nullptr) {
        dev_ = bus_.add_device(address_);
    }
    if (dev_ == nullptr) {
        return false;
    }

    uint8_t id = 0;
    if (!read_regs(kRegChipId, &id, 1)) {
        return false;
    }
    if (id != kChipBme280 && id != kChipBmp280) {
        return false;
    }
    is_bme_ = (id == kChipBme280);

    write_reg(kRegReset, 0xB6);
    delay_ms(10);
    if (!load_calibration()) {
        return false;
    }

    // Order per the datasheet: ctrl_hum, config (in sleep mode), then ctrl_meas.
    // Oversampling x1 for all, standby 1000 ms, no filter, normal mode.
    if (is_bme_ && !write_reg(kRegCtrlHum, 0x01)) {
        return false;
    }
    if (!write_reg(kRegConfig, 0xA0)) {
        return false;
    }
    return write_reg(kRegCtrlMeas, 0x27);
}

ReadResult Bme280::read(Sample& out)
{
    if (dev_ == nullptr) {
        return ReadResult::Error;
    }

    uint8_t d[8];
    if (!read_regs(kRegData, d, sizeof d)) {
        return ReadResult::Error;
    }

    const int32_t adc_p = (int32_t(d[0]) << 12) | (int32_t(d[1]) << 4) | (d[2] >> 4);
    const int32_t adc_t = (int32_t(d[3]) << 12) | (int32_t(d[4]) << 4) | (d[5] >> 4);
    const int32_t adc_h = (int32_t(d[6]) << 8) | d[7];
    if (adc_t == 0x80000) {  // no measurement yet
        return ReadResult::NoData;
    }

    // Temperature (Bosch, 32-bit)
    int32_t var1 = ((((adc_t >> 3) - (int32_t(t1_) << 1))) * int32_t(t2_)) >> 11;
    int32_t var2 = (((((adc_t >> 4) - int32_t(t1_)) * ((adc_t >> 4) - int32_t(t1_))) >> 12) * int32_t(t3_)) >> 14;
    const int32_t t_fine = var1 + var2;
    const double temperature = ((t_fine * 5 + 128) >> 8) / 100.0;
    if (temperature < -40.0 || temperature > 85.0) {
        return ReadResult::Error;
    }
    out.set(Field::Temperature, temperature);

    // Pressure (Bosch, 64-bit), result in Pa * 256
    if (adc_p != 0x80000) {
        int64_t p1 = int64_t(t_fine) - 128000;
        int64_t p2 = p1 * p1 * int64_t(p6_);
        p2 = p2 + ((p1 * int64_t(p5_)) << 17);
        p2 = p2 + (int64_t(p4_) << 35);
        p1 = ((p1 * p1 * int64_t(p3_)) >> 8) + ((p1 * int64_t(p2_)) << 12);
        p1 = ((int64_t(1) << 47) + p1) * int64_t(p1_) >> 33;
        if (p1 != 0) {
            int64_t p = 1048576 - adc_p;
            p = (((p << 31) - p2) * 3125) / p1;
            p1 = (int64_t(p9_) * (p >> 13) * (p >> 13)) >> 25;
            p2 = (int64_t(p8_) * p) >> 19;
            p = ((p + p1 + p2) >> 8) + (int64_t(p7_) << 4);
            out.set(Field::Pressure, p / 25600.0);  // hPa
        }
    }

    // Humidity (Bosch, 32-bit), BME280 only
    if (is_bme_ && adc_h != 0x8000) {
        int32_t v = t_fine - 76800;
        v = (((((adc_h << 14) - (int32_t(h4_) << 20) - (int32_t(h5_) * v)) + 16384) >> 15) *
             (((((((v * int32_t(h6_)) >> 10) * (((v * int32_t(h3_)) >> 11) + 32768)) >> 10) + 2097152) *
                   int32_t(h2_) + 8192) >> 14));
        v = v - (((((v >> 15) * (v >> 15)) >> 7) * int32_t(h1_)) >> 4);
        if (v < 0) {
            v = 0;
        }
        if (v > 419430400) {
            v = 419430400;
        }
        out.set(Field::Humidity, (v >> 12) / 1024.0);
    }
    return ReadResult::Ok;
}
