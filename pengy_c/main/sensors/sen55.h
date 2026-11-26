// Sensirion SEN55 (I2C 0x69): PM, temperature, humidity, VOC and NOx index.
// Measures CONTINUOUSLY: a Stop/Start every minute (as in the MicroPython version)
// resets the VOC/NOx algorithm, so the indices never become stable.
#pragma once

#include "sensors/i2c_bus.h"
#include "sensors/sensor.h"

class Sen55 : public Sensor {
public:
    explicit Sen55(I2cBus& bus) : bus_(bus) {}
    const char* name() const override { return "sen55"; }
    bool begin() override;
    ReadResult read(Sample& out) override;

private:
    I2cBus& bus_;
    i2c_master_dev_handle_t dev_ = nullptr;
};
