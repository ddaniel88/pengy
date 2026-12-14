// Measurement task: every sample_interval_s seconds it reads one sample from
// each sensor, accumulates them into a minute window and at the minute boundary
// (by the clock, e.g. 12:34:00) sends a Record to the queue. Nothing here waits
// on the network.
#pragma once

#include <cstdint>
#include <string>

#include "app_config.h"
#include "board.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "sps30_probe.h"

struct SensorStatus {
    const char* name = "";
    bool started = false;
    uint32_t ok = 0;
    uint32_t no_data = 0;
    uint32_t errors = 0;
    uint32_t restarts = 0;
};

constexpr int kMaxSensors = 4;

// out_queue receives Record (the per-minute result).
void sampler_start(const AppConfig& cfg, const BoardPins& pins, QueueHandle_t out_queue);

// Sensor state for diagnostics (read from another task; counters only).
int sampler_status(const SensorStatus** list);

// SPS30 diagnostics ("sps30_diag", see sps30_probe.h). Called from the main task;
// the probe itself runs in the sampler task, which is the only user of I2C.
bool sampler_has_sps30();
bool sampler_sps30_can_queue();                     // room for one more request
bool sampler_sps30_request(const Sps30Request& r);  // false if the queue is full
// Next report (JSON object for sensor_diagnostics.Sps30Sensor), if one is waiting.
// After sending it, the main task must call sampler_sps30_delivered().
bool sampler_sps30_take_report(std::string& json);
void sampler_sps30_delivered(bool ok);
