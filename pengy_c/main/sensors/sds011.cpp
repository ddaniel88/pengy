#include "sensors/sds011.h"

#include <cstring>

#include "driver/uart.h"
#include "esp_timer.h"

namespace {
constexpr int64_t kSecond = 1000000;
constexpr int64_t kCycle = 60 * kSecond;
constexpr int64_t kAwake = 30 * kSecond;
constexpr int64_t kWarmup = 15 * kSecond;
constexpr int64_t kSilentIsError = 10 * kSecond;
}  // namespace

bool Sds011::begin()
{
    if (!installed_) {
        uart_config_t cfg = {};
        cfg.baud_rate = 9600;
        cfg.data_bits = UART_DATA_8_BITS;
        cfg.parity = UART_PARITY_DISABLE;
        cfg.stop_bits = UART_STOP_BITS_1;
        cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
        cfg.source_clk = UART_SCLK_DEFAULT;
        const auto port = static_cast<uart_port_t>(uart_);
        if (uart_driver_install(port, 512, 0, 0, nullptr, 0) != ESP_OK) {
            return false;
        }
        if (uart_param_config(port, &cfg) != ESP_OK) {
            return false;
        }
        if (uart_set_pin(port, tx_, rx_, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) != ESP_OK) {
            return false;
        }
        installed_ = true;
    }
    send_mode(true);
    cycle_start_us_ = esp_timer_get_time();
    return true;
}

void Sds011::send_mode(bool work)
{
    // AA B4 06 01 <0=sleep,1=work> 00x10 FF FF <checksum> AB
    uint8_t cmd[19] = {};
    cmd[0] = 0xAA;
    cmd[1] = 0xB4;
    cmd[2] = 0x06;
    cmd[3] = 0x01;
    cmd[4] = work ? 0x01 : 0x00;
    cmd[15] = 0xFF;
    cmd[16] = 0xFF;
    uint8_t sum = 0;
    for (int i = 2; i <= 16; ++i) {
        sum += cmd[i];
    }
    cmd[17] = sum;
    cmd[18] = 0xAB;
    uart_write_bytes(static_cast<uart_port_t>(uart_), cmd, sizeof cmd);
    awake_ = work;
}

void Sds011::drain_uart()
{
    const auto port = static_cast<uart_port_t>(uart_);
    size_t avail = 0;
    uart_get_buffered_data_len(port, &avail);
    while (avail > 0) {
        const int room = static_cast<int>(sizeof buf_) - len_;
        const int want = avail < static_cast<size_t>(room) ? static_cast<int>(avail) : room;
        const int got = uart_read_bytes(port, buf_ + len_, want, 0);
        if (got <= 0) {
            break;
        }
        len_ += got;
        avail -= got;

        // Look for frames AA C0 d1..d6 checksum AB (10 bytes).
        int i = 0;
        while (len_ - i >= 10) {
            const uint8_t* f = buf_ + i;
            if (f[0] != 0xAA || f[1] != 0xC0 || f[9] != 0xAB) {
                ++i;
                continue;
            }
            uint8_t sum = 0;
            for (int k = 2; k <= 7; ++k) {
                sum += f[k];
            }
            if (sum == f[8]) {
                pm25_ = ((f[3] << 8) | f[2]) / 10.0;
                pm10_ = ((f[5] << 8) | f[4]) / 10.0;
                last_frame_us_ = esp_timer_get_time();
            }
            i += 10;
        }
        std::memmove(buf_, buf_ + i, len_ - i);
        len_ -= i;
        if (len_ == static_cast<int>(sizeof buf_)) {  // garbage without a frame
            len_ = 0;
        }
    }
}

ReadResult Sds011::read(Sample& out)
{
    if (!installed_) {
        return ReadResult::Error;
    }
    const int64_t now = esp_timer_get_time();
    int64_t elapsed = now - cycle_start_us_;

    if (duty_) {
        if (elapsed >= kCycle) {
            cycle_start_us_ = now;
            elapsed = 0;
            send_mode(true);
        } else if (elapsed >= kAwake && awake_) {
            send_mode(false);
        }
    }

    drain_uart();

    if (!awake_ || elapsed < kWarmup) {
        return ReadResult::NoData;
    }
    if (now - last_frame_us_ > kSilentIsError) {
        return ReadResult::Error;
    }
    if (last_frame_us_ <= last_used_us_) {
        return ReadResult::NoData;
    }

    last_used_us_ = last_frame_us_;
    out.set(Field::Pm25, pm25_);
    out.set(Field::Pm10, pm10_);
    return ReadResult::Ok;
}
