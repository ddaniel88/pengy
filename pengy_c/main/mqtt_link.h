// A single MQTT connection (HiveMQ, TLS). esp-mqtt runs in its own task: it
// connects on its own, sends keepalives and reconnects after a disconnect.
//
// Topics: <base_topic>/<uid>/<suffix>
//   minute, agg, diag, ota_status  - device output
//   status                          - "online"/"offline" (retained, LWT)
//   cmd/#                           - commands to the device
#pragma once

#include <cstdint>
#include <string>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

struct MqttSettings {
    std::string host;
    int port = 8883;
    bool tls = true;
    std::string user;
    std::string password;
    std::string base_topic;
    std::string uid;
    int keepalive_s = 60;
};

// Command received on cmd/# (JSON text, null-terminated).
struct CommandMsg {
    char json[512];
};

void mqtt_start(const MqttSettings& s, QueueHandle_t command_queue);
bool mqtt_started();
bool mqtt_connected();

// Queues a message for sending (QoS 1). If there is no connection, the message
// is dropped (returns -1). Otherwise returns msg_id.
int mqtt_publish(const char* suffix, const char* payload, bool retain);

// Whether the broker acknowledged the message with this msg_id (remembers the last 16).
bool mqtt_acked(int msg_id);

// Seconds since the last acknowledged message (or since boot if there is none yet).
uint32_t mqtt_seconds_since_ack();

uint32_t mqtt_disconnects();
uint32_t mqtt_dropped();
