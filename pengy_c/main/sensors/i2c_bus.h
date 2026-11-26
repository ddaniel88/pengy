// Thin wrapper around the ESP-IDF I2C master driver. Each operation has a timeout
// of 100 ms, so a stuck sensor cannot stall the system.
#pragma once

#include <cstddef>
#include <cstdint>

#include "driver/i2c_master.h"

class I2cBus {
public:
    bool init(int port, int sda, int scl);
    bool ready() const { return bus_ != nullptr; }
    // Returns nullptr if the device cannot be added.
    i2c_master_dev_handle_t add_device(uint8_t address, uint32_t speed_hz = 100000);

private:
    i2c_master_bus_handle_t bus_ = nullptr;
};

bool i2c_write(i2c_master_dev_handle_t dev, const uint8_t* data, size_t len);
bool i2c_read(i2c_master_dev_handle_t dev, uint8_t* data, size_t len);
// Register write followed by a read (repeated start), e.g. BME280.
bool i2c_write_read(i2c_master_dev_handle_t dev, const uint8_t* w, size_t wlen, uint8_t* r, size_t rlen);

void delay_ms(int ms);
