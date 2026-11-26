// Sensirion SPS30 (I2C 0x69). Measures continuously; each read() takes
// the latest value (the sensor refreshes it every second).
#pragma once

#include "sensors/i2c_bus.h"
#include "sensors/sensor.h"

class Sps30 : public Sensor {
public:
    explicit Sps30(I2cBus& bus) : bus_(bus) {}
    const char* name() const override { return "sps30"; }
    bool begin() override;
    ReadResult read(Sample& out) override;

private:
    I2cBus& bus_;
    i2c_master_dev_handle_t dev_ = nullptr;
};
