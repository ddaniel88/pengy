// Sending to Sensor.Community in a separate task, so that HTTP waiting does not
// affect measurement and MQTT. One attempt per window (145 s); a failure is only
// counted.
//
// Same format as the MicroPython version: PM on X-Pin 1 (P0=PM1, P2=PM2.5,
// P1=PM10, P4=PM4), meteo on X-Pin 11 (temperature, humidity, pressure).
#pragma once

#include <cstdint>

#include "app_config.h"
#include "logic/measurement.h"

void sc_start(const AppConfig& cfg);
// Submits the window average; if the previous one has not been sent yet, it replaces it.
void sc_submit(const Record& average);

uint32_t sc_ok_count();
uint32_t sc_fail_count();
