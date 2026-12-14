// Sensirion SPS30 (I2C 0x69). Measures continuously; each read() takes
// the latest value (the sensor refreshes it every second).
//
// It also implements Sps30Port for the on-demand diagnostics (sps30_probe.h):
// version, product, serial, auto-cleaning interval, status register, stop,
// reset, start and manual fan cleaning. Only the sampler task calls these.
#pragma once

#include "sensors/i2c_bus.h"
#include "sensors/sensor.h"
#include "sps30_probe.h"

class Sps30 : public Sensor, public Sps30Port {
public:
    explicit Sps30(I2cBus& bus) : bus_(bus) {}
    const char* name() const override { return "sps30"; }
    bool begin() override;
    ReadResult read(Sample& out) override;

    bool read_version(int& major, int& minor) override;
    bool read_product(std::string& out) override;
    bool read_serial(std::string& out) override;
    bool read_cleaning_interval(uint32_t& seconds) override;
    bool read_status(uint32_t& raw) override;
    int data_ready() override;
    bool read_frame(Sps30Frame& out) override;
    bool stop_measurement() override;
    bool reset_sensor() override;
    bool start_measurement() override;
    bool start_fan_cleaning() override;
    bool measuring() const override { return measuring_; }

private:
    // Sends a 2-byte command and reads len bytes ([b b crc]...); checks every CRC.
    bool read_words(uint16_t command, uint8_t* out, int len);
    bool send_command(uint16_t command);

    I2cBus& bus_;
    i2c_master_dev_handle_t dev_ = nullptr;
    bool measuring_ = false;
};
