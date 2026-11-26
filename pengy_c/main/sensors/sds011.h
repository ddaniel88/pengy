// Nova Fitness SDS011 over UART (9600 8N1), sends a frame every second.
//
// Duty-cycle mode (duty=true, default): in each 60 s cycle the sensor
// runs for 30 s, and samples are accepted only after 15 s of warm-up; for the rest
// of the time it sleeps so that the laser and fan last longer.
// duty=false: runs continuously, samples after 15 s from start.
#pragma once

#include <cstdint>

#include "sensors/sensor.h"

class Sds011 : public Sensor {
public:
    Sds011(int uart_num, int tx_pin, int rx_pin, bool duty)
        : uart_(uart_num), tx_(tx_pin), rx_(rx_pin), duty_(duty) {}
    const char* name() const override { return "sds011"; }
    bool begin() override;
    ReadResult read(Sample& out) override;

private:
    void send_mode(bool work);
    void drain_uart();

    int uart_;
    int tx_;
    int rx_;
    bool duty_;
    bool installed_ = false;
    bool awake_ = false;
    int64_t cycle_start_us_ = 0;
    int64_t last_frame_us_ = 0;
    int64_t last_used_us_ = 0;
    double pm25_ = 0;
    double pm10_ = 0;
    uint8_t buf_[64] = {};
    int len_ = 0;
};
