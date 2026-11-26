// Bosch BME280 / BMP280 (I2C 0x76 or 0x77). Runs in "normal" mode
// (measures on its own every ~1 s); read() only reads the latest result.
// BMP280 has no humidity, so it is omitted in that case.
#pragma once

#include <cstdint>

#include "sensors/i2c_bus.h"
#include "sensors/sensor.h"

class Bme280 : public Sensor {
public:
    Bme280(I2cBus& bus, uint8_t address) : bus_(bus), address_(address) {}
    const char* name() const override { return "bme280"; }
    bool begin() override;
    ReadResult read(Sample& out) override;

private:
    bool write_reg(uint8_t reg, uint8_t value);
    bool read_regs(uint8_t reg, uint8_t* buf, size_t len);
    bool load_calibration();

    I2cBus& bus_;
    uint8_t address_;
    i2c_master_dev_handle_t dev_ = nullptr;
    bool is_bme_ = false;

    uint16_t t1_ = 0;
    int16_t t2_ = 0, t3_ = 0;
    uint16_t p1_ = 0;
    int16_t p2_ = 0, p3_ = 0, p4_ = 0, p5_ = 0, p6_ = 0, p7_ = 0, p8_ = 0, p9_ = 0;
    uint8_t h1_ = 0, h3_ = 0;
    int16_t h2_ = 0, h4_ = 0, h5_ = 0;
    int8_t h6_ = 0;
};
