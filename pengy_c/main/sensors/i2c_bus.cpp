#include "sensors/i2c_bus.h"

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {
const char* TAG = "i2c";
constexpr int kTimeoutMs = 100;
}

bool I2cBus::init(int port, int sda, int scl)
{
    if (bus_ != nullptr) {
        return true;
    }
    i2c_master_bus_config_t cfg = {};
    cfg.i2c_port = port;
    cfg.sda_io_num = static_cast<gpio_num_t>(sda);
    cfg.scl_io_num = static_cast<gpio_num_t>(scl);
    cfg.clk_source = I2C_CLK_SRC_DEFAULT;
    cfg.glitch_ignore_cnt = 7;
    cfg.flags.enable_internal_pullup = 1;
    const esp_err_t err = i2c_new_master_bus(&cfg, &bus_);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "bus init failed: %s", esp_err_to_name(err));
        bus_ = nullptr;
        return false;
    }
    return true;
}

i2c_master_dev_handle_t I2cBus::add_device(uint8_t address, uint32_t speed_hz)
{
    if (bus_ == nullptr) {
        return nullptr;
    }
    i2c_device_config_t cfg = {};
    cfg.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    cfg.device_address = address;
    cfg.scl_speed_hz = speed_hz;
    i2c_master_dev_handle_t dev = nullptr;
    if (i2c_master_bus_add_device(bus_, &cfg, &dev) != ESP_OK) {
        return nullptr;
    }
    return dev;
}

bool i2c_write(i2c_master_dev_handle_t dev, const uint8_t* data, size_t len)
{
    return dev != nullptr && i2c_master_transmit(dev, data, len, kTimeoutMs) == ESP_OK;
}

bool i2c_read(i2c_master_dev_handle_t dev, uint8_t* data, size_t len)
{
    return dev != nullptr && i2c_master_receive(dev, data, len, kTimeoutMs) == ESP_OK;
}

bool i2c_write_read(i2c_master_dev_handle_t dev, const uint8_t* w, size_t wlen, uint8_t* r, size_t rlen)
{
    return dev != nullptr && i2c_master_transmit_receive(dev, w, wlen, r, rlen, kTimeoutMs) == ESP_OK;
}

void delay_ms(int ms)
{
    TickType_t ticks = pdMS_TO_TICKS(ms);
    if (ticks == 0) {
        ticks = 1;
    }
    vTaskDelay(ticks);
}
