# Pengy: Technical Documentation

Status as of 2026-12-14, firmware `2026-12-14_05`. Srpska verzija: [TEHNICKA_DOKUMENTACIJA.md](TEHNICKA_DOKUMENTACIJA.md).
Diagrams (Mermaid): [DIAGRAMS.md](DIAGRAMS.md).

> **Status.** The C++ firmware (`pengy_c`) builds for both boards, and 37 tests pass in the
> QEMU emulator. **Since 2026-12-14 it runs on one real board** (Rico, ESP32-S3 N16R8, on a
> desk, USB power): Wi-Fi, TLS to HiveMQ, the SPS30, Sensor.Community, the commands (`ping`,
> every `sps30_diag` action), OTA, rollback after 600 s without confirmation and rollback after
> a crash at start have been verified ([README, Dnevnik provera](../README.md#dnevnik-provera)).
> The BME280 on that board is faulty, so meteo data is not verified; the ESP32 devkit, field
> power and long runs are not verified. The field devices still run the MicroPython firmware
> from `c3_mini`. Unless stated otherwise, this document describes the **code**.

## Contents

1. [Purpose](#1-purpose)
2. [System overview](#2-system-overview)
3. [Repository](#3-repository)
4. [MicroPython firmware (c3_mini) in brief](#4-micropython-firmware-c3_mini-in-brief)
5. [C++ firmware: architecture](#5-c-firmware-architecture)
6. [Measurement and data processing](#6-measurement-and-data-processing)
7. [Sensors](#7-sensors)
8. [Networking: Wi-Fi, time, MQTT, Sensor.Community](#8-networking-wi-fi-time-mqtt-sensorcommunity)
9. [Commands](#9-commands)
10. [OTA update](#10-ota-update)
11. [Reliability and recovery](#11-reliability-and-recovery)
12. [Diagnostics](#12-diagnostics)
13. [LED](#13-led)
14. [Configuration](#14-configuration)
15. [Boards and partitions](#15-boards-and-partitions)
16. [Build, flashing and tools](#16-build-flashing-and-tools)
17. [Tests](#17-tests)
18. [Differences from the MicroPython firmware](#18-differences-from-the-micropython-firmware)
19. [Limitations and open questions](#19-limitations-and-open-questions)
20. [Source map](#20-source-map)

---

## 1. Purpose

Pengy is an air-quality monitor built on the ESP32 microcontroller. It measures:

- particulate matter: PM1, PM2.5, PM4 and PM10 (µg/m³);
- temperature (°C), relative humidity (%) and pressure (hPa);
- VOC and NOx indices, when a SEN55 is fitted.

It publishes to an MQTT broker and, when enabled, directly to
[Sensor.Community](https://sensor.community). The devices are mounted on houses and cannot be
reached physically, so MQTT and OTA updates are the only remote channel. Stability and safe
updates are therefore the main requirements. Stable operation takes priority, even if an
occasional message is lost.

## 2. System overview

```
  sensors (I2C / UART)
  SPS30 · SEN55 · BME280 · SDS011
            │
            ▼
  ┌──────────────────────┐  MQTT, TLS, 8883   ┌──────────────┐      ┌───────────────────┐
  │ Pengy device         │ ─────────────────▶ │ HiveMQ Cloud │ ───▶ │ ESP32-C3 "server" │ ──▶ database
  │ ESP32-S3 N16R8 or    │ ◀── commands cmd/# │ (broker)     │      │ stores messages   │
  │ ESP32 devkit         │                    └──────────────┘      └───────────────────┘
  └──────────────────────┘
       │            │
       │            │ HTTPS GET manifest + .bin (only on an OTA command)
       │            ▼
       │      public HTTPS host (e.g. GitHub raw)
       │
       │ HTTPS POST, 145 s average
       ▼
  Sensor.Community API
```

| Component | Role |
| --- | --- |
| Pengy device | Measures, computes per-minute averages and 10-minute aggregates, publishes them to MQTT and SC, and accepts commands and OTA updates. |
| HiveMQ Cloud | Primary MQTT broker (TLS). This is the only remote channel to a device. |
| ESP32-C3 "server" | A separate device that subscribes on the broker and writes messages to a database. It is not part of this firmware. |
| Sensor.Community | Public sensor network. Each device posts directly with its own ID. |
| HTTPS host | Serves the OTA manifest and the `.bin` image. It must be reachable over HTTPS with a valid certificate. |

## 3. Repository

```
pengy/                    Git root
  c3_mini/                MicroPython firmware currently running in the field
    AGENTS.md, docs/      documentation maintained by the Codex agent
    docs/CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md   analysis and findings that preceded the C++ port
  pengy_c/                C++ / ESP-IDF firmware (the main subject of this document)
    README.md             short guide and verification log
    docs/                 this documentation and the report
```

Other folders at the repository root are not covered here.

## 4. MicroPython firmware (c3_mini) in brief

This is the firmware currently running on the field devices (e.g. Rico and Kowalski, both
S3 + SPS30 + BME280). Its full technical documentation is in
[`../../c3_mini/docs/TECHNICAL_DOCUMENTATION.md`](../../c3_mini/docs/TECHNICAL_DOCUMENTATION.md).
The device history and status are kept by the Codex documents in `c3_mini`
(`AGENTS.md`, `docs/PENGY_CONTEXT.md`, `docs/HISTORY_AND_DECISIONS.md`,
`docs/ISSUES_AND_NEXT_STEPS.md`).

Key characteristics:

- **A single blocking loop in `main.py`** (1454 lines, version `2026-11-13_01`). The
  per-minute measurement holds the loop for about 41 s of every 60 s. Networking uses
  `umqtt.simple` and HTTP, with only partial timeouts.
- Two brokers: HiveMQ with TLS and test.mosquitto.org. There is a file and RAM buffer for
  messages that could not be sent.
- OTA replaces `.py` files. It uses a transaction journal, a trial boot and an
  `ota_recovery.py` step that runs at boot.
- SPS30 diagnostics over MQTT (`sps30_diag`: observe, restart, reset, clean, cancel) and
  raw-frame capture.
- 109 host tests (`python -B -m unittest discover -s tests -v`).

The analysis findings (N1–N16) are described in
`c3_mini/docs/CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md` (in Serbian). Examples include loop
blocking, the busy loop after an NTP jump, an HTTP server that leaks credentials, and a
buffer that produces duplicates. [Section 18](#18-differences-from-the-micropython-firmware)
summarises how the C++ firmware differs.

## 5. C++ firmware: architecture

Platform: **ESP-IDF 5.5.6**, C++, FreeRTOS. The targets are `esp32s3` and `esp32`. A board
profile exists for the ESP32-C3, but the C3 is not a target.

### 5.1 Principles

1. **Measurement never waits for the network.** Sensors are read in their own task.
   Networking runs in its own tasks (esp-mqtt, SC, OTA).
2. **Every network call has a deadline.** The tasks that could stall are supervised by the
   task watchdog.
3. **One broker, TLS with certificate verification** (the built-in ESP-IDF CA bundle).
4. **No persistent buffer.** If there is no MQTT connection when a message is published,
   the message is dropped and counted in `mqtt_dropped`. This is a deliberate trade-off:
   simplicity and stability matter more than an occasional lost message.
5. **A few clear recovery rules** instead of many protective layers: the task watchdog, a
   reboot when the broker has acknowledged nothing for a long time, and OTA rollback in the
   bootloader.
6. **Pure logic is separated from ESP-IDF** (`main/logic/`): the PM rule, averaging,
   versions and AQI. This lets it be tested without a board.

### 5.2 Tasks

| Task | File | Stack | Priority | Task WDT | Role |
| --- | --- | --- | --- | --- | --- |
| `main` | `main.cpp` | 8192 | 1 | yes | Main loop: publishes minutes, aggregates and diagnostics; SC schedule; commands; health; LED. Each iteration takes at most about 200 ms. |
| `sampler` | `sampler.cpp` | 6144 (up to `2026-12-14_01`: 4096) | 5 | yes | Reads all sensors every `sample_interval_s` (3 s). Emits a `Record` at each minute boundary. Also runs the SPS30 diagnostics (`sps30_diag`) and builds their report (cJSON), hence the larger stack. |
| `sc` | `sensor_community.cpp` | 8192 | 3 | no | HTTPS POST to Sensor.Community. It blocks on its queue, and HTTP has a timeout. |
| `ota` | `ota_update.cpp` | 8192 | 4 | no | Exists only during an update. The main loop limits it to 15 min. |
| ESP-IDF | — | — | — | no | esp-mqtt (connection, keepalive, reconnect), Wi-Fi, lwIP, SNTP, esp_timer. |

Queues (FreeRTOS):

| Queue | Element | Length | Producer → consumer |
| --- | --- | --- | --- |
| `minutes` | `Record` | 4 | `sampler` → `main` |
| `commands` | `CommandMsg` (512 B JSON) | 4 | esp-mqtt event → `main` |
| SC queue | `Record` | 1 (overwritten) | `main` → `sc` |
| SPS30 requests | `sps30_diag` action or report delivery result | 4 | `main` → `sampler` |
| SPS30 reports | `char*` (JSON) | 1 | `sampler` → `main` |

### 5.3 Data flow

```
sampler (every 3 s)
  └─ Sample ──▶ MinuteWindow ── minute boundary ──▶ Record ──▶ "minutes" queue
                                                               │
main loop ◀────────────────────────────────────────────────────┘
  ├─ MQTT  <base>/<uid>/minute
  ├─ AverageWindow (10 min, clock-aligned) ──▶ MQTT <base>/<uid>/agg
  └─ AverageWindow (since last SC post) ── every 145 s ──▶ SC queue ──▶ sc task ──▶ HTTPS POST

esp-mqtt ── <base>/<uid>/cmd/# ──▶ "commands" queue ──▶ main ──▶ ping / reboot / OTA task / sps30_diag → sampler
```

### 5.4 Startup

1. **Bootloader.** If a new version installed by OTA did not confirm itself before the
   previous reset, the bootloader starts the previous version
   ([10.5](#105-trial-boot-and-rollback)).
2. **`app_main`**:
   1. registers the `main` task with the task watchdog;
   2. initialises NVS (erasing it if its format changed);
   3. `diag_init`: reads the reset reason and checks for a core dump;
   4. `ota_init`: checks whether this is a trial boot;
   5. `config_load`: mounts the SPIFFS partition `storage` at `/cfg` and reads
      `/cfg/config.json` (at most 16 KB). On failure the device enters **configuration-error
      mode** ([11](#11-reliability-and-recovery));
   6. resolves the board profile and starts the LED;
   7. starts netif, the event loop, Wi-Fi (STA) and SNTP;
   8. creates the queues, starts `sampler` and, if SC is enabled, the `sc` task;
   9. enters the main loop.
3. **MQTT** is started from the main loop only once `power.boot_quiet_s` (20 s) has passed
   **and** Wi-Fi is connected. This avoids the current surge of Wi-Fi plus TLS right at
   power-up.

### 5.5 Main loop

```cpp
for (;;) {
    esp_task_wdt_reset();
    const uint32_t now = uptime_s();
    start_mqtt_when_ready(now);          // once: after boot_quiet_s and Wi-Fi up
    Record minute;
    if (xQueueReceive(minutes_, &minute, pdMS_TO_TICKS(200)) == pdTRUE) on_minute(minute);
    send_sc_if_due(now);                 // every sc_interval_s (uptime-based)
    send_boot_diag(now);                 // until the broker acknowledges it
    send_periodic_diag(now);             // every periodic_diag_s
    handle_commands(now);                // ping / reboot / ota / sps30_diag
    send_sps30_report(now);              // SPS30 report from the sampler, up to 3 attempts
    ota_trial_tick(boot_delivered_, now);
    check_wifi(now);                     // Wi-Fi watchdog: kick / interface off-on / restart// confirm or roll back a new version
    check_health(now);                   // OTA too long / no MQTT ack -> reboot
    update_led();
}
```

All schedules run on **uptime** (`esp_timer`), not on the wall clock. A clock jump after NTP
sync therefore does not shift any schedule. The wall clock (UTC) is used only for message
`ts`, for minute and aggregate boundaries, and for LED night dimming.

## 6. Measurement and data processing

### 6.1 Sampling

- `sampler` wakes via `vTaskDelayUntil` every `sampling.sample_interval_s` (3 s), which gives
  about 20 samples per minute.
- On each pass it reads one sample from every sensor and merges them into one `Sample`. When
  two sensors provide the same field, the sensor listed first in `device.sensors` wins.
- A sensor whose `begin()` failed is retried every 30 s.
- After **10 consecutive read errors**, `begin()` is called again and the `restarts` counter
  is incremented.
- A read returns `Ok`, `NoData` (the sensor has no new measurement yet; this is not an error)
  or `Error`. Each sensor keeps `ok`, `no_data`, `errors` and `restarts` counters
  ([12](#12-diagnostics)).

### 6.2 Minute window (`logic/minute_window.*`)

- A minute is defined by the wall clock: `minute = epoch / 60`. The message `ts` is the
  **start of the minute** (e.g. 12:34:00).
- The window closes on the first sample after the minute boundary, i.e. up to 3 s after the
  full minute.
- A minute is published only if:
  - the clock is set (epoch > 1 700 000 000);
  - it is not the **first, partial minute** after the clock was set;
  - it has at least `sampling.min_samples_per_minute` (3) samples;
  - it has at least one field.
- While the clock is not set, no minutes are published, and the window is cleared when it
  reaches 60 samples.
- The **trimmed mean** is computed per field: if `sampling.trim` is on and there are more
  than 2 values, the smallest and the largest are dropped and the rest averaged. Example:
  nine values of 5 and one of 100 give 5 with trimming, or 14.5 without.
- At most 64 values are kept per field. Any excess is ignored without failing.
- A non-finite meteo value (NaN, ∞) is skipped on its own.

### 6.3 PM rule

The rule applies to MQTT, the aggregate and Sensor.Community, exactly as in the MicroPython
firmware:

> If **any** PM value (pm1, pm2_5, pm4, pm10) in a minute is outside **0..1000 µg/m³** or is
> not a finite number, **the whole PM group of that minute is omitted**. The value is never
> clamped to 1000 and never replaced with zero. 0 and 1000 are valid values. Meteo fields of
> the same minute are still published.

Since `2026-12-14_01`: if in any sample **PM1, PM2.5 and PM10 are all present and all strictly
below 1 µg/m³**, the PM group of that minute is omitted the same way. Exactly 1 is valid. A
sensor without one of these three channels (e.g. SDS011 without PM1) is not affected; PM1 is
never invented. Check location: `MinuteWindow::add()` in `main/logic/minute_window.cpp`.

The aggregate and the SC average are computed from published minutes, so a rejected PM value
never reaches them. `Record.pm_rejected` records that PM was rejected and is printed in the
serial log.

### 6.4 Aggregate (`agg`)

- The window is `sampling.agg_window` minutes long (10) and **aligned to the clock** (:00,
  :10, :20… of UTC epoch).
- The aggregate is published when the last minute of the window arrives
  (`(ts + 60) % window == 0`). If that minute is missing, it is published when the first
  minute of the next window arrives.
- Each field is a plain mean (no trimming) over the minutes that have that field.
- The aggregate `ts` is the **end of the window**, and `count` is the number of minutes in
  the window.

### 6.5 Sensor.Community average

- Every `interval_seconds` (145 s, uptime-based) the main loop takes the average of the
  minutes collected since the previous post and hands it to the `sc` task. If there were no
  minutes, nothing is sent.
- Missed intervals are not "caught up".

## 7. Sensors

The common interface is `Sensor` (`sensors/sensor.h`) with `name()`, `begin()` and
`read(Sample&)`.

| Sensor | Interface | Address / port | Fields |
| --- | --- | --- | --- |
| SPS30 | I2C | 0x69 | pm1, pm2_5, pm4, pm10 |
| SEN55 | I2C | 0x69 | pm1, pm2_5, pm4, pm10, temperature, humidity, voc_index, nox_index |
| BME280 / BMP280 | I2C | 0x76 (or 0x77) | temperature, pressure, humidity (BME280 only) |
| SDS011 | UART 9600 8N1 | S3: UART1 TX17/RX18; ESP32: UART2 TX17/RX16 | pm2_5, pm10 |

The SPS30 and SEN55 share an I2C address, so they cannot be on the same bus.

**I2C** (`sensors/i2c_bus.*`) uses the new ESP-IDF master driver: 100 kHz, 100 ms timeout per
transaction, glitch filter 7 and internal pull-ups enabled.

### 7.1 SPS30 (`sensors/sps30.cpp`)

- `begin()` sends *Start Measurement* (0x0010, float format 0x03 0x00) **without a RESET**.
  Success means the sensor answers *Data-Ready* (0x0202) with a valid CRC. This also covers
  the case where the ESP32 restarted while the sensor stayed powered and is already
  measuring, so it may reject the repeated Start.
- `read()`:
  1. Reads *Data-Ready*. If no measurement is ready, returns `NoData`.
  2. Reads *Measured Values* (0x0300): 60 bytes, i.e. 10 floats. Each float is
     2 × (2 bytes + CRC).
  3. Checks the CRC of every word. On a CRC error, returns `Error`.
  4. The first four values are the mass concentrations PM1, PM2.5, PM4 and PM10.
- Measurement runs continuously. Automatic fan cleaning is performed by the sensor itself,
  on its configured interval.
- Since `2026-12-14_02` the driver also has the diagnostic commands (`Sps30Port`): version
  (0xD100), product (0xD002), serial number (0xD033), auto-cleaning interval (0x8004, read
  only), status register (0xD206, read only), stop (0x0104), reset (0xD304), start (0x0010)
  and manual fan cleaning (0x5607). Only `sps30_probe` in the `sampler` task calls them, on
  the `sps30_diag` command ([9.1](#91-sps30_diag-sps30-diagnostics-and-cleaning)). There is
  still no RESET at startup, and the auto-cleaning interval is never changed.
- **Not ported from the MicroPython firmware**: automatic raw-frame capture (`/sps30_raw`)
  and SPS30 counters in the periodic `diag`.

### 7.2 SEN55 (`sensors/sen55.cpp`)

- `begin()`: Start (0x0021) enables PM, RH/T, VOC and NOx. Success is checked via
  *Data-Ready*, as with the SPS30.
- `read()`:
  1. *Data-Ready* (0x0202), then a 20 ms wait.
  2. *Read Measured Values* (0x03C4), then a 20 ms wait: 24 bytes, 8 words with CRC.
  3. PM is `uint16/10`, where 0xFFFF means "unknown".
  4. RH is `int16/100`, T is `int16/200`, and VOC and NOx are `int16/10`. 0x7FFF means
     "unknown".
- Measurement is continuous, with no Stop/Start every minute. An old measurement is never
  returned as a new one.

### 7.3 BME280 / BMP280 (`sensors/bme280.cpp`)

- The chip ID is 0x60 for the BME280 and 0x58 for the BMP280. This is followed by a soft
  reset (0xB6) and reading the calibration data.
- Settings:
  - `ctrl_hum` = 0x01 (humidity ×1, BME280 only);
  - `config` = 0xA0 (1000 ms standby, filter off);
  - `ctrl_meas` = 0x27 (T ×1, P ×1, normal mode).
- Compensation uses Bosch's integer formulas (32/64-bit). Pressure is returned in **hPa**.
- A raw temperature of 0x80000 (no measurement yet) gives `NoData`. A temperature outside
  −40..85 °C gives `Error`.
- The address is set with `device.bme280_address` (JSON number 118 or 119, i.e. 0x76 or
  0x77).

### 7.4 SDS011 (`sensors/sds011.cpp`)

- The sensor sends an `AA C0 … AB` frame (10 bytes, with checksum) every second.
- With `device.sds011_duty` = true (the default) the cycle is 60 s:
  - 30 s running, with samples accepted only after a 15 s warm-up;
  - the rest of the cycle the sensor sleeps (`AA B4 06 01 …` command). This extends the life
    of the laser and fan.
- With `sds011_duty` = false the sensor runs continuously, and samples are accepted 15 s
  after start.
- No frame for more than 10 s while running gives `Error`. The same frame is never used
  twice.

## 8. Networking: Wi-Fi, time, MQTT, Sensor.Community

### 8.1 Wi-Fi (`wifi_link.*`)

- STA mode with an all-channel scan. When several access points share the SSID, the
  strongest is chosen.
- Power saving is off (`WIFI_PS_NONE`), as in the MicroPython firmware.
- After a disconnect it reconnects via an `esp_timer`, with back-off 1, 2, 4… up to 60 s. The
  back-off resets to 1 s once the device gets an IP address. If the driver refuses an attempt
  (`esp_wifi_connect` returns an error, so no `STA_DISCONNECTED` follows), the next attempt is
  scheduled anyway (since `2026-12-15_08`).
- **Wi-Fi watchdog** (`logic/wifi_watchdog.*`, called from the main loop, skipped while OTA
  runs; since `2026-12-15_08`). Added after Kowalski on 2026-12-15 stayed without Wi-Fi for
  26 min with no restart, until it was power-cycled by hand:
  1. no attempt and no disconnect event for 90 s (a lost retry) → a new attempt at once;
  2. 5 failed attempts in a row → Wi-Fi interface off and on (`esp_wifi_stop` +
     `esp_wifi_start`), as `sta.active(False/True)` in MicroPython after
     `wifi_fail_count >= 5`. The back-off is kept, so a dead access point does not cause
     an off/on every minute;
  3. 10 min without Wi-Fi → restart (`restart_by: wifi_watchdog` in the boot diag).
- The hostname is derived from `device.uid`: lower case, `[a-z0-9-]`, at most 31 characters.

### 8.2 Time (`clock.*`)

- SNTP uses `pool.ntp.org`, `time.google.com` and `time.cloudflare.com`. Synchronisation
  repeats **every hour**.
- The clock counts as set once epoch exceeds 1 700 000 000 (November 2023). Before that, no
  minutes are published, and the boot diag waits for the clock for at most 90 s.
- All clock handling is in UTC.

### 8.3 MQTT (`mqtt_link.*`)

This uses the ESP-IDF esp-mqtt library. It runs in its own task and handles keepalive and
reconnection itself.

| Setting | Value |
| --- | --- |
| URI | `mqtts://host:port` (or `mqtt://` if `tls: false`) |
| Certificate verification | ESP-IDF CA bundle (`esp_crt_bundle_attach`) |
| Client ID | `pengy_` + MAC address (12 hex digits), same as MicroPython |
| Keepalive | `mqtt_primary.keepalive_s` (60 s) |
| LWT | `<base>/<uid>/status` = `offline`, QoS 1, retained |
| On connect | `status` = `online` (retained), subscribe to `<base>/<uid>/cmd/#` (QoS 1) |
| Reconnect | 15 s |
| Network timeout | 10 s |
| Outbox | at most 16 KB of messages awaiting acknowledgement |
| Publishing | QoS 1, `esp_mqtt_client_enqueue` (does not block the caller) |

**No connection, no publishing.** If there is no connection when a message is published, it
is dropped (`mqtt_publish` returns −1 and `mqtt_dropped` increases). Messages already in the
outbox are handled by esp-mqtt according to its own rules: they are retransmitted until the
broker acknowledges them, but a message not acknowledged within 30 s is deleted
(`OUTBOX_EXPIRED_TIMEOUT_MS`, the ESP-IDF default). Such a message is **not** counted in
`mqtt_dropped` but in `mqtt_expired` (since `2026-12-17_09`:
`CONFIG_MQTT_REPORT_DELETED_MESSAGES=y` in `sdkconfig.defaults`, event `MQTT_EVENT_DELETED`).
A network stall longer than 30 s without a disconnect therefore loses minutes. The limit can be
raised in `sdkconfig` (`CONFIG_MQTT_USE_CUSTOM_CONFIG`, `CONFIG_MQTT_OUTBOX_EXPIRED_TIMEOUT_MS`);
not changed so far ([LISTA_ZADATAKA.md](LISTA_ZADATAKA.md), B8).

**Where a message got lost.** The since-boot counters in the periodic `diag` satisfy
`mqtt_enqueued = mqtt_acked + mqtt_expired + (messages still waiting in the outbox)`. If a
message is missing in the database while `mqtt_expired` did not grow and `mqtt_acked` grows
normally, the broker received it and it was lost between the broker and the server. If
`mqtt_expired` grew, it was lost on the device. The counters cover all messages (`minute`,
`agg`, `diag`, `status`, ...), not only minutes.

Broker acknowledgements (PUBACK) are recorded: the last 16 `msg_id` values and the time of
the last acknowledgement. Boot-diag confirmation and the "no acknowledgement for N minutes →
reboot" rule are both based on these.

**Topics** (`<base>` = `mqtt_primary.base_topic`, `<uid>` = `device.uid`):

| Topic | Direction | Retain | Content |
| --- | --- | --- | --- |
| `<base>/<uid>/minute` | out | `mqtt_primary.retain` | per-minute average |
| `<base>/<uid>/agg` | out | `mqtt_primary.retain` | 10-minute aggregate |
| `<base>/<uid>/diag` | out | no | `kind`: `boot`, `periodic`, `ping`, `sps30_diag` |
| `<base>/<uid>/ota_status` | out | no | OTA progress |
| `<base>/<uid>/status` | out | yes | `online` / `offline` (plain text) |
| `<base>/<uid>/cmd/...` | in | **must not** | commands ([9](#9-commands)) |

### 8.4 Message formats

Values are rounded to 2 decimals. A field without a value is omitted. A message with no
fields at all is not sent.

`minute` (`ts` = start of minute, UTC epoch seconds):

```json
{"device":"pengy-wifi-primer-0000","ts":1794004620,
 "data":{"pm1":3.1,"pm2_5":4.68,"pm4":5.2,"pm10":5.6,"temperature":21.3,"humidity":45.2,"pressure":1013.26}}
```

`agg` (`ts` = end of window, `minutes` = window length, `count` = minutes with data):

```json
{"device":"pengy-wifi-primer-0000","ts":1794005200,"minutes":10,"count":10,
 "data":{"pm1":3.0,"pm2_5":4.5,"pm4":5.1,"pm10":5.4,"temperature":21.1,"humidity":45.8,"pressure":1013.2}}
```

Field names are the same for every sensor: `pm1`, `pm2_5`, `pm4`, `pm10`, `temperature`,
`humidity`, `pressure`, `voc_index`, `nox_index`.

`ota_status`:

```json
{"status":"downloading","request_id":"ota-2026-11-27-01","detail":"2026-11-27_01",
 "fw":"2026-11-26_01","chip":"esp32s3","ts":1794004620}
```

The `diag` fields are described in [section 12](#12-diagnostics).

### 8.5 Sensor.Community (`sensor_community.*`)

- A dedicated `sc` task receives the average ([6.5](#65-sensorcommunity-average)) through a
  queue of length 1. A new average overwrites an unsent one.
- Two HTTP POSTs go to `base_url`:

  | X-Pin | Content | `value_type` |
  | --- | --- | --- |
  | `1` | PM (if the minute has PM) | `P0` = pm1, `P2` = pm2.5, `P1` = pm10, `P4` = pm4 |
  | `11` | meteo (if present) | `temperature`, `humidity`, `pressure` |

- Headers are `Content-Type: application/json`, `X-Pin` and `X-Sensor` = `sensor_id`. The
  body looks like this:
  `{"software_version":"…","sensordatavalues":[{"value_type":"P2","value":"4.68"}, …]}`.
- Pressure is sent in hPa. With `pressure_unit` = `"Pa"` it is sent ×100.
- Each POST is attempted once, with a timeout of `sc_socket_timeout_s` (5 s). HTTP 200 or 201
  counts as success. The result feeds the `sc_ok` and `sc_fail` counters.
- With no Wi-Fi, or while OTA is running, the post is skipped and counted as a failure.
- A value of 0 is sent normally (the MicroPython `or` bug is gone).

## 9. Commands

A command is a JSON object published **without retain** to `<base>/<uid>/cmd/<anything>`,
e.g. `…/cmd/ota`. The device ignores:

- retained messages, so that an old command is not executed on every reconnect;
- fragmented messages;
- messages of 512 bytes or more.

| `op` | Token | Action |
| --- | --- | --- |
| `ping` | no | Immediately publishes a `diag` with `kind: "ping"`. |
| `reboot` | yes | Restarts the device after 2 s. |
| `ota` | yes, and `security.ota_enabled` | Starts OTA ([10](#10-ota-update)). |
| `sps30_diag` | yes, and `security.ota_enabled` | SPS30 diagnostics and service actions, including remote cleaning ([9.1](#91-sps30_diag-sps30-diagnostics-and-cleaning)). Since `2026-12-14_02`. |

```json
{"op":"ota","token":"<security.ota_token>","request_id":"ota-2026-11-27-01"}
```

- The token is compared with `security.ota_token`. If no token is **configured** (empty),
  `reboot` and `ota` are always rejected.
- `request_id` is reduced to `[A-Za-z0-9._:-]`, at most 40 characters. It is echoed in the
  `ota_status` messages.
- A rejected command (wrong token, unknown `op`, invalid JSON) is only reported in the serial
  log. Only a rejected OTA (`ota_status: rejected`) and an `sps30_diag` action that is not
  allowed at that moment (`outcome: "refused"`) get an MQTT reply.

### 9.1 `sps30_diag`: SPS30 diagnostics and cleaning

Same message, same rules and same report as the MicroPython firmware, so the
`c3_mini/tools/rico_mqtt.py` tool works too. Full description of the fields and the report:
[OTA_KOMANDE.md, section 6](OTA_KOMANDE.md#6-komanda-sps30_diag) (in Serbian).

```json
{"op":"sps30_diag","token":"<security.ota_token>","action":"observe","test_id":"kow-20261214","seq":1765700000}
```

| Action | What it does | When it is allowed |
| --- | --- | --- |
| `observe` | Reads version, product, serial, auto-cleaning interval and status register, then up to 10 frames. Does not change the sensor state. | no phase running, no cleaning in progress, no unsent report; starts a new session (`test_id`) |
| `restart` | Stop → Start (30 s settling) → frames | same session, `observe` report delivered, once per session |
| `reset` | Sensor reset → Start (30 s) → frames | as `restart`, plus a delivered `restart` report |
| `clean` | Manual fan cleaning (0x5607, once, no retry) → 40 s cleaning and settling → frames | as `restart`; the sensor must be measuring, otherwise `command_failed` |
| `cancel` | Ends the running phase (`outcome: "cancelled"`) | same session and a phase is running |

Flow in the code:

1. `commands.cpp` checks token, `ota_enabled`, action, `test_id` (1–40) and `seq`
   (0 < seq < 2147483647).
2. `main.cpp` checks that SPS30 is in `device.sensors` and the queue has room; `seq` must be
   **strictly greater** than the last one in NVS (`pengy_sps30`/`seq`). The new `seq` is
   written **before** the action is forwarded, so a command is never repeated after a
   restart. If NVS is unavailable, the command is refused.
3. `sampler` receives the request through a queue and runs `Sps30Probe` (`sps30_probe.cpp`).
   The probe advances one step per sampler cycle (3 s), with a limit of 120 s (`clean`: 180 s).
4. While a phase runs, and for 40 s after the cleaning command, the sampler does not read the
   SPS30 for the minute. PM of that minute is missing; meteo is sent normally. Zero or an old
   value is never written.
5. The report (`{"device","ts","fw","kind":"sps30_diag","sensor_diagnostics":{"Sps30Sensor":{…}}}`)
   is published on `diag` by the main loop. It counts as delivered only when the broker
   acknowledges it (PUBACK); otherwise it is retried every 30 s, at most 3 times.
6. Frames rejected by the PM rule (outside 0..1000, NaN, PM1/PM2.5/PM10 all < 1) stay in
   `raw_pm` and `raw_all` with `accepted: false`. `result` exists only if no frame of the
   phase was rejected.
7. After `restart`/`reset` the probe starts the measurement itself. If that fails, the
   sampler retries after at most 30 s.

## 10. OTA update

### 10.1 Principle

OTA replaces the **whole firmware image**. Two slots are used (A/B, `ota_0` / `ota_1`):
- the new image is written to the slot that is not running;
- only after all checks pass is that slot set for the next boot;
- after the restart, the new version runs "on trial";
- the bootloader goes back to the old version if the new one does not confirm that it works.

### 10.2 Manifest

The device reads the manifest from `ota.manifest_url`. The `{chip}` placeholder in the URL is
replaced with `esp32s3` or `esp32`, so the same config works for both board types.

```json
{"device_type":"pengy-c","chip":"esp32s3","version":"2026-11-27_01",
 "url":"https://…/esp32s3/pengy_c-esp32s3-2026-11-27_01.bin",
 "size":1075024,"sha256":"<64 lower-case hex digits>"}
```

### 10.3 Flow

1. An `ota` command arrives with a valid token.
2. It is rejected immediately (`rejected`) if:
   - there is no `manifest_url` (`no_manifest_url`);
   - a trial boot is in progress (`trial_pending`);
   - OTA is already running (`busy`);
   - the task cannot be created (`no_memory`).
3. The `ota` task reports `accepted`.
4. It downloads the manifest over HTTPS: certificate checked, 15 s timeout, at most 4 KB.
5. It validates the manifest:
   - `device_type` = `pengy-c`;
   - `chip` = the device's chip;
   - `version` has the form `YYYY-MM-DD_NN`;
   - `url` starts with `https://`;
   - `size` > 0;
   - `sha256` is 64 hex digits.
6. If the version is **not newer** than the running one, it reports `up_to_date` and stops.
   Newer means greater by lexicographic comparison. An invalid current version counts as
   older.
7. It reports `downloading`. Only once the image is downloaded and verified (right before step 10) are
   `request_id` and the new version stored in NVS, so they can be reported after the
   restart (`confirmed` or `rolled_back`).
8. `esp_https_ota` downloads the image into the other slot. Before the download, it checks:
   - the **version embedded in the image** (`esp_app_desc`) must equal the manifest version;
   - the size must fit in the slot.
9. After the download, it checks:
   - that all data was received;
   - the **exact size**;
   - the **SHA-256** of the bytes written to the partition;
   - image validity (`esp_https_ota_finish`).
10. It reports `rebooting`, waits 3 s so the message reaches the broker, and restarts.
11. The trial boot follows ([10.5](#105-trial-boot-and-rollback)), then `confirmed` with the
    same `request_id`.

### 10.4 Statuses and failure reasons

| `status` | Meaning |
| --- | --- |
| `accepted` | The OTA task has started. |
| `up_to_date` | The manifest version is not newer (`detail` = manifest version). |
| `downloading` | Download started (`detail` = new version). |
| `rebooting` | The image is verified and set for boot. |
| `confirmed` | After the restart, the new version confirmed that it works. |
| `rolled_back` | After the restart the previous version runs because the new one never confirmed itself (`detail` = rejected version, `fw` = old). Since `2026-12-14_05`. |
| `rejected` | `detail`: `no_manifest_url`, `trial_pending`, `busy`, `no_memory`. |
| `failed` | `detail` is one of the reasons below. |

Reasons for `failed`:

- `http_init`, `manifest_connect`, `manifest_http_<code>`, `manifest_too_large`,
  `manifest_read`, `manifest_json`;
- `manifest_device_type`, `manifest_chip`, `manifest_version`, `manifest_url`,
  `manifest_size`, `manifest_sha256`;
- `no_ota_partition`, `image_too_large`, `download_begin`, `image_version_mismatch`,
  `download_incomplete`, `size_mismatch`, `sha256_mismatch`, `image_invalid`.

After a failure the device keeps running the current version, without a restart.

### 10.5 Trial boot and rollback

`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE` is on. A new version starts in the `pending_verify`
state.

- **Confirmation.** The new version is confirmed (`esp_ota_mark_app_valid_cancel_rollback`)
  when:
  - the broker acknowledges (PUBACK) its **boot diag** message;
  - and at least **30 s** of uptime have passed.

  It then publishes `ota_status: confirmed`. An acknowledged boot diag proves that Wi-Fi,
  TLS, MQTT and the main loop all work.
- **Automatic rollback** to the previous version happens:
  - if the new version crashes, hangs (task WDT) or restarts **before confirmation**: the
    bootloader then starts the old version on the next boot;
  - if confirmation does not arrive within **600 s**: the firmware then calls
    `esp_ota_mark_app_invalid_rollback_and_reboot` itself;
  - if the new version has no valid config: configuration-error mode never confirms.
- During a trial boot, a new OTA command is rejected (`trial_pending`).
- **Rollback report** (since `2026-12-14_05`): an NVS record (`ota_req` = `request_id`,
  `ota_ver` = new version) is written right before the restart into the new image and
  erased when it confirms itself. A boot that is not a trial but still finds the record
  means the new image never confirmed. Once the broker acknowledges the boot diag,
  `ota_status: rolled_back` is sent (`detail` = rejected version), repeated every 30 s
  until PUBACK, and only then is the record erased. The report comes from the version the
  device went back to, so there is none if that version is older than `_05`.
- The state is visible in the boot diag (`ota_state`, `partition`, `ota_last_invalid`).

### 10.6 Releasing a new version

1. Increase `PROJECT_VER` in `CMakeLists.txt` (format `YYYY-MM-DD_NN`).
2. `.\tools\build.ps1 -Target esp32s3` (and/or `esp32`).
3. `python tools\make_release.py build-esp32s3 --base-url https://…/pengy_c/releases`.
   The script reads the chip and version **from the image itself** and writes
   `releases/<chip>/pengy_c-<chip>-<version>.bin` and `releases/<chip>/manifest.json`
   (with size and SHA-256).
4. Keep `build-<target>/pengy_c.elf` outside Git: a boot diag backtrace can only be decoded
   with the `.elf` of the same version.
5. Commit the manifest and the `.bin` (the root `.gitignore` ignores `*.bin`, so
   `git add -f`) and push to `develop`. Releases are read from
   `https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/develop/pengy_c/releases`;
   the repository must be public, and GitHub caches files for up to 5 min.
6. `python tools\ota_send.py` (no sending) checks that the public manifest and `.bin` match
   the local ones; `python tools\ota_send.py --send` sends the OTA command without retain and
   follows `ota_status` to the final answer.

Full step-by-step procedure (Serbian), with errors and the rollback test:
[UPUTSTVO_OTA.md](UPUTSTVO_OTA.md).

## 11. Reliability and recovery

| Mechanism | Trigger | Action |
| --- | --- | --- |
| Task watchdog | `main` or `sampler` silent for 60 s | panic → core dump to flash → reboot |
| No MQTT acknowledgement | No PUBACK for `recovery.no_publish_reboot_min` minutes (30), counted from boot if none yet | `esp_restart()` |
| OTA too long | `ota` task running longer than 15 min | `esp_restart()`. The old version stays, because the new one was not set for boot. |
| OTA trial boot | Crash, hang or no confirmation within 600 s | rollback to the previous version |
| Sensor not responding | 10 consecutive errors | `begin()` again (no SPS30 RESET) |
| Sensor not started | `begin()` failed | retry every 30 s |
| Wi-Fi loss | `STA_DISCONNECTED` | reconnect, back-off 1→60 s |
| Wi-Fi not coming back | 90 s with no attempt / 5 failed attempts / 10 min without Wi-Fi | new attempt / interface off-on / restart (`wifi_watchdog`), see [8.1](#81-wi-fi-wifi_link) |
| MQTT loss | esp-mqtt | reconnect every 15 s |
| Invalid config | missing file, invalid JSON, missing required field | **configuration-error mode**: LED blinks red quickly, nothing is sent, WDT is fed, and on a trial boot rollback follows after 600 s |

The "no MQTT acknowledgement" rule covers both a long Wi-Fi outage and a stuck MQTT session.
A healthy device receives an acknowledgement at least once a minute (the `minute` message),
and without sensors at least every `periodic_diag_s` (10 min).

The **reset reason** (`esp_reset_reason`) is reported precisely (`reset_reason`). A
MicroPython-compatible number (`reset_cause`) is sent with it, so existing database queries
keep working:

| `reset_reason` | `reset_cause` |
| --- | --- |
| `power_on`, `brownout` | 1 |
| `external` | 2 |
| `interrupt_wdt`, `task_wdt`, `other_wdt` | 3 |
| `deep_sleep` | 4 |
| `software`, `panic` | 5 |
| other | 0 |

In MicroPython, code 1 cannot tell power-on from brownout. Here `reset_reason` does.

## 12. Diagnostics

All `diag` messages go to `<base>/<uid>/diag` without retain.

**Common fields:**

| Field | Description |
| --- | --- |
| `device` | device uid |
| `ts` | epoch seconds, only if the clock is set |
| `fw` | firmware version |
| `kind` | `boot`, `periodic`, `ping` or `sps30_diag` (SPS30 diagnostic report, [9.1](#91-sps30_diag-sps30-diagnostics-and-cleaning)) |
| `uptime_ms` | uptime in ms |
| `heap_free`, `heap_min_free` | free heap now and the minimum since boot |
| `heap_internal_free`, `heap_internal_largest` | free internal RAM and the largest free block |
| `rssi` | Wi-Fi signal strength (0 if not connected) |

**`boot`** is sent once after every boot. It is re-sent every 30 s until the broker
acknowledges it, and if the clock is not set, it waits for it for at most 90 s of uptime.

| Field | Description |
| --- | --- |
| `reset_cause`, `reset_reason` | see [11](#11-reliability-and-recovery) |
| `restart_by` | only after a deliberate restart by the firmware itself (`reset_reason: software`): `wifi_watchdog`, `no_mqtt_ack`, `ota_hang` or `command`. Kept in RTC memory, so it is lost on power loss. Not sent after the restart that follows a successful OTA. Since `2026-12-15_08` |
| `chip`, `board`, `idf` | chip, board profile from config, ESP-IDF version |
| `partition`, `ota_state` | running slot (`ota_0`/`ota_1`) and its state (`valid`, `pending_verify`, …) |
| `ota_last_invalid` | only if present: version of the image the bootloader last rejected (`esp_ota_get_last_invalid_partition`); stays until the next OTA overwrites that partition. Since `2026-12-14_05` |
| `crash` | only if a core dump exists: `task`, `pc`, `cause`, `backtrace` (up to 16 addresses) |

Once the broker acknowledges the boot diag, the core dump is erased from flash, so the same
crash is not reported again.

**`periodic`** is sent every `recovery.periodic_diag_s` (600 s), and **`ping`** on command:

| Field | Description |
| --- | --- |
| `reset_cause_last`, `reset_reason_last` | reason for the last reset |
| `wifi_disconnects`, `mqtt_disconnects` | disconnects since boot |
| `wifi_failed` | failed Wi-Fi attempts plus drops since boot (since `2026-12-15_08`) |
| `wifi_iface_restarts` | how many times the Wi-Fi watchdog switched the interface off and on (since `2026-12-15_08`) |
| `wifi_last_reason` | reason code of the last Wi-Fi disconnect (`wifi_err_reason_t`, e.g. 201 = AP not found, 15 = wrong password; 0 = none yet; since `2026-12-15_08`) |
| `mqtt_dropped` | messages dropped because there was no connection |
| `mqtt_enqueued` | messages accepted into the MQTT outbox since boot (since `2026-12-17_09`) |
| `mqtt_acked` | messages acknowledged by the broker (PUBACK) since boot (since `2026-12-17_09`) |
| `mqtt_expired` | messages esp-mqtt deleted because the broker did not acknowledge them within 30 s (since `2026-12-17_09`) |
| `sc_ok`, `sc_fail` | successful and failed SC posts |
| `sensors.<name>` | `started`, `ok`, `no_data`, `errors`, `restarts` |

Addresses in `crash.backtrace` are resolved to functions and lines with
`xtensa-esp32s3-elf-addr2line -e build-esp32s3/pengy_c.elf <addresses>`. For the ESP32, use
`xtensa-esp32-elf-addr2line`. The `.elf` must be from the **same** version, namely the one
that crashed. After a rollback (`ota_status: rolled_back`, `ota_last_invalid` in the boot
diag) the core dump comes from the **rejected** version (`ota_last_invalid` / `detail`), not
from the `fw` that reports it. With the wrong `.elf` the addresses point to nonsense
(checked 2026-12-14: the `_07` crash in `app_main` looked like `uart_module_disable` with
the `_05` `.elf`). Keep the `.elf` of every release.

## 13. LED

The WS2812 (NeoPixel) LED is driven through RMT (10 MHz, bytes encoder). On the S3 it is on
GPIO 48. The classic devkit has no RGB LED (pin −1), so the LED is disabled there. The pin is
changed with `device.led_pin`.

| Mode | Display | Priority |
| --- | --- | --- |
| OTA | red/blue, alternating every 200 ms | 1 |
| No Wi-Fi | red blinking, 1 s | 2 |
| AQI | colour by the last minute's air quality | 3 |
| Startup | blue, until the first minute with PM | 4 |
| Configuration error | red blinking every 200 ms | separate mode |

**AQI levels** apply to the last minute. They are computed separately for PM2.5 and PM10,
and the worse of the two is used:

| Level | PM2.5 up to | PM10 up to | Colour |
| --- | --- | --- | --- |
| 0 good | 10 | 20 | teal green |
| 1 fair | 20 | 35 | green |
| 2 moderate | 25 | 50 | yellow |
| 3 poor | 50 | 100 | red-orange |
| 4 very poor | 75 | 150 | red |
| 5 extremely poor | above | above | purple |

**Night dimming:** from `night_start_hour_utc` (17) to `night_end_hour_utc` (6) **UTC**, the
brightness is `night_brightness_percent` (10 %). There is no automatic daylight-saving
adjustment. While the clock is not set, the LED stays dimmed. The check runs every 30 s in
the existing loop, with no extra timers.

## 14. Configuration

The config is `config.json` on the SPIFFS partition `storage`. The format is **the same as
the MicroPython firmware's**, so an existing config can be copied from a device and used
directly. Keys the C++ firmware does not know are ignored. A value outside its allowed range
is **ignored**, and the default is kept. Example:
[`config/config.example.json`](../config/config.example.json).

The required fields are `wifi.ssid`, `device.uid`, `mqtt_primary.host` and
`mqtt_primary.base_topic`. If SC is enabled, `sensor_id` is required too.

| Key | Default | Range / note |
| --- | --- | --- |
| `wifi.ssid` | — | required |
| `wifi.password` | `""` | |
| `device.uid` | — | required; part of topics and the hostname |
| `device.board` | by chip | `esp32s3_n16r8` (`s3_n16r8`, `esp32s3`), `esp32d` (`esp32`), `c3_lolin` |
| `device.sensors` | `[]` | `sps30`, `sen55`, `bme280`, `sds011`; order sets priority for shared fields |
| `device.bme280_address` | 118 (0x76) | 118–119 |
| `device.i2c_sda`, `device.i2c_scl` | from profile | 0–48 |
| `device.led_pin` | from profile | −1 (no LED) to 48 |
| `device.sds011_duty` | `true` | run 30 s in every minute |
| `mqtt_primary.host` | — | required |
| `mqtt_primary.port` | 8883 | 1–65535 |
| `mqtt_primary.tls` | `true` | |
| `mqtt_primary.username`, `password` | `""` | |
| `mqtt_primary.base_topic` | — | required |
| `mqtt_primary.retain` | `false` | for `minute` and `agg` |
| `mqtt_primary.keepalive_s` | 60 | 10–1200 |
| `sampling.sample_interval_s` | 3 | 1–30 |
| `sampling.trim` | `true` | drop min/max within a minute |
| `sampling.agg_window` | 10 | 1–60 minutes |
| `sampling.min_samples_per_minute` | 3 | 1–60 |
| `external.sensor_community.enabled` | `false` | |
| `….base_url` | `https://api.sensor.community/v1/push-sensor-data/` | |
| `….sensor_id` | — | required if SC is enabled (`X-Sensor`) |
| `….software_version` | `pengy-wifi-1.0` | |
| `….interval_seconds` | 145 | 145–3600 |
| `….sc_socket_timeout_s` | 5 | 1–30 |
| `….pressure_unit` | `"hPa"` | `"Pa"` sends ×100 |
| `security.ota_enabled` | `true` | |
| `security.ota_token` | `""` | empty = `reboot` and `ota` always rejected |
| `ota.manifest_url` | `""` | empty = OTA rejected; `{chip}` → `esp32s3`/`esp32` |
| `recovery.periodic_diag_s` | 600 | 60–86400 |
| `recovery.no_publish_reboot_min` | 30 | 5–1440 |
| `power.boot_quiet_s` | 20 | 0–300 |
| `led.night_dim_enabled` | `true` | |
| `led.night_start_hour_utc` | 17 | 0–23 |
| `led.night_end_hour_utc` | 6 | 0–23 |
| `led.night_brightness_percent` | 10 | 0–100 |

**Ignored:**
- `mqtt_secondary`, `mqtt_primary.enabled`;
- `ota.channel`, `ota.latest_manifest_url`, `ota.beta_manifest_url`;
- `watchdog`, `security.admin_pin`, `security.require_secure_ota`;
- `sampling.samples_per_min`;
- `recovery.safe_mode_after_wdt_s`, `recovery.flush_*`;
- `external.pengy_api`;
- `device.name`, `lat`, `lon`, `altitude`.

The config can be changed only over USB ([16.2](#162-first-flash-of-a-board)). There is no
remote change, no local HTTP server and no setup access point. Passwords and tokens are never
written to the log or to MQTT messages.

## 15. Boards and partitions

### 15.1 Board profiles (`board.cpp`)

| Profile | Chip | I2C SDA/SCL | LED | SDS011 UART (TX/RX) | Note |
| --- | --- | --- | --- | --- | --- |
| `esp32s3_n16r8` | ESP32-S3 | 4 / 5 | 48 | UART1 (17 / 18) | 16 MB flash, 8 MB octal PSRAM; GPIO 35–37 used by PSRAM, 19/20 by USB |
| `esp32d` | ESP32 | 4 / 5 | — | UART2 (17 / 16) | 4 MB flash, no PSRAM; GPIO 6–11 are flash |
| `c3_lolin` | ESP32-C3 | 4 / 5 | 7 | UART1 (21 / 20) | not a target; no build settings |

If `device.board` is not recognised, the profile for the chip the firmware was built for is
used. `device.board` should match the chip.

### 15.2 Partitions

ESP32-S3 N16R8 (`partitions_16mb.csv`):

| Name | Type | Offset | Size |
| --- | --- | --- | --- |
| nvs | data/nvs | 0x9000 | 24 KB |
| otadata | data/ota | 0xF000 | 8 KB |
| phy_init | data/phy | 0x11000 | 4 KB |
| ota_0 | app | 0x20000 | 4 MB |
| ota_1 | app | 0x420000 | 4 MB |
| coredump | data/coredump | 0x820000 | 64 KB |
| storage | data/spiffs | 0x830000 | 1 MB |

ESP32 devkit (`partitions_4mb.csv`):

| Name | Type | Offset | Size |
| --- | --- | --- | --- |
| nvs | data/nvs | 0x9000 | 24 KB |
| otadata | data/ota | 0xF000 | 8 KB |
| phy_init | data/phy | 0x11000 | 4 KB |
| ota_0 | app | 0x20000 | 1856 KB |
| ota_1 | app | 0x1F0000 | 1856 KB |
| coredump | data/coredump | 0x3C0000 | 64 KB |
| storage | data/spiffs | 0x3D0000 | 192 KB |

The partition table can only be changed by flashing over USB, not by OTA.

### 15.3 Key `sdkconfig` settings

Settings live in `sdkconfig.defaults`, with board-specific ones in
`sdkconfig.defaults.esp32s3` and `sdkconfig.defaults.esp32`.

- custom partition table; bootloader rollback;
- task WDT 60 s with panic; core dump to flash in ELF format;
- full CA certificate bundle;
- SNTP: 3 servers, re-sync every hour;
- `main` task stack 8192; size optimisation; log level INFO;
- S3: 16 MB flash, octal PSRAM at 80 MHz, `malloc` may use PSRAM;
- ESP32: 4 MB flash.

### 15.4 Firmware size (build of 2026-11-26)

| Board | `pengy_c.bin` | Slot | Free |
| --- | --- | --- | --- |
| ESP32-S3 | 1,075,024 B (0x106750) | 4 MB | 74 % |
| ESP32 | 1,055,792 B (0x101C30) | 1856 KB | 44 % |

## 16. Build, flashing and tools

### 16.1 Environment

ESP-IDF 5.5.6 is installed in `C:\esp\v5.5.6` and activated with
`C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1`. The scripts activate it
themselves. A beginner's step-by-step guide (in Serbian: terms, every step, errors):
[UPUTSTVO_BUILD_I_UPIS.md](UPUTSTVO_BUILD_I_UPIS.md).

```powershell
cd C:\Daniel\Projects\pengy\pengy_c
.\tools\build.ps1 -Target esp32s3                             # build only
.\tools\build.ps1 -Target esp32s3 -Port COMx -Erase -Flash    # first flash: erase the whole chip (asks for YES), then everything
.\tools\build.ps1 -Target esp32s3 -Port COMx -Flash           # bootloader, partitions, otadata, app and config
.\tools\build.ps1 -Target esp32s3 -Port COMx -AppOnly         # erase-otadata + application only; config is kept
.\tools\build.ps1 -Target esp32s3 -Port COMx -Monitor         # serial log
```

`-AppOnly` erases `otadata` first: `app-flash` always writes `ota_0`, and after an OTA update the
board may be running from `ota_1`, so it would otherwise keep starting the old version.

Each board has its own build folder (`build-esp32s3`, `build-esp32`) with its own `sdkconfig`
inside.

### 16.2 First flash of a board

The first flash **erases MicroPython and all files** on the board. Always do it first on a
board at hand (the first one was Rico, 2026-12-14), and only then on field devices.

1. Back up the whole board: `..\c3_mini\tools\mp_backup.ps1 -Port COMx` (goes to
   `c3_mini\deploy\backup_<port>_<date>_<time>\`), then copy its `config.json` to
   `config\device\config.json`. `config/device/` is in `.gitignore`.
2. Add `ota.manifest_url` to the config, then check `device.board` and `device.sensors`.
3. `.\tools\build.ps1 -Target esp32s3 -Port COMx -Erase -Flash -Monitor`
   (same as `idf.py -B build-esp32s3 -p COMx erase-flash`, then `-Flash -Monitor`).
4. In the log, check `reset reason`, `uid=…`, `wifi: connected` and `mqtt: connected`. On the
   broker, check `status=online`, the boot `diag` and, after about 2 min, the first `minute`.

When `config/device/config.json` exists, the build produces `storage.bin` (SPIFFS) and
`-Flash` writes it. When the file is added or removed, `build.ps1` reconfigures the project by
itself (CMake decides whether `storage.bin` exists).

### 16.3 Tools (`tools/`)

| Tool | Purpose |
| --- | --- |
| `build.ps1` | build, flash (`-Erase` wipes the whole chip first), app-flash (with `erase-otadata`) and monitor for `esp32s3` or `esp32`; `-Baud` for slower flashing; automatic reconfigure when the config file appears or disappears |
| `ports.ps1` | lists COM ports and marks USB chips used on ESP32 boards (Espressif, CP210x, CH34x, FTDI) |
| `*.cmd` | wrappers for `build`, `ports` and `run_tests_qemu`: run the `.ps1` from `cmd` or when PowerShell blocks scripts |
| `make_release.py` | OTA release: reads the chip (offset 12) and version (app descriptor) from `build-<target>/pengy_c.bin`, copies the `.bin` and writes `manifest.json` with size and SHA-256; requires `--base-url https://…` |
| `run_tests_qemu.ps1` | builds `test/` for the ESP32, runs it in QEMU and waits for `PENGY_TESTS_DONE failures=0` |
| `ota_send.py` | OTA in the field: without `--send` it checks that the public manifest and `.bin` match the local ones; with `--send` it sends the command (QoS 1, no retain) and follows `ota_status`/boot `diag`/`status` until `confirmed`/`up_to_date` (exit 0) or `failed`/`rejected`/`rolled_back`/timeout (exit 1); `--watch` only listens; reads the token from the config and never prints it ([UPUTSTVO_OTA.md](UPUTSTVO_OTA.md)) |

## 17. Tests

The tests are Unity tests in a separate ESP-IDF project, `test/`. They run in the **QEMU
ESP32 emulator**, with no board:

```powershell
.\tools\run_tests_qemu.ps1
```

QEMU is installed once: `python $env:IDF_PATH\tools\idf_tools.py install qemu-xtensa`. The
same test app can also run on a board: `cd test; idf.py -p COMx flash monitor`.

There are 37 tests (2026-11-26: 27/27 passed; 2026-12-14 after the PM < 1 rule 31/31, and
after `sps30_diag` 37/37).

`test_logic.cpp`, 19 tests:
- trimmed mean: constant input, one outlier, two values not trimmed;
- PM bounds;
- a normal minute;
- one bad PM value drops the whole PM group but keeps meteo;
- NaN;
- 0 and 1000 are valid;
- PM < 1 (since `2026-12-14_01`): all three below 1 drop the PM group but keep meteo; all three
  zero; one channel exactly 1 or above 1 keeps PM; a missing channel (no PM1) never triggers the rule;
- `reset` clears the rejection;
- window overflow;
- an empty sample;
- per-field averaging;
- version format and comparison (including `test-ota-1`);
- AQI levels.

`test_app.cpp`, 12 tests:
- config in the old MicroPython format, missing uid, invalid JSON, out-of-range values;
- commands: ping without a token, reboot needs a token, ota with token and `request_id`
  cleaning, OTA disabled or empty token, invalid JSON;
- exact JSON of `minute` and `agg` messages; a minute without data is not sent.

`test_sps30.cpp`, 6 tests (fake SPS30, no I2C):
- `sps30_diag` parsing: token, `ota_enabled`, action, `test_id`, `seq` limits;
- the `observe` report (version, serial, interval, status, 10 frames, result) without any
  command that changes the sensor;
- `clean` only after a delivered `observe` report, once per session, 40 s PM pause;
- `reset` only after a delivered `restart` report; stop/reset/start are really sent;
- rejected frames (all three < 1, > 1000, NaN, bad CRC) stay in the raw trace, no average;
- `cancel`, `timeout`, a sensor that is never ready, `clean` while the sensor is not measuring.

**The tests do not cover:**
- sensor drivers (frame decoding on real bytes and I2C commands on a real SPS30);
- the Wi-Fi, MQTT, SC and OTA flows;
- timing on a real board.

These can only be checked on hardware.

## 18. Differences from the MicroPython firmware

| Topic | MicroPython (`c3_mini`) | C++ (`pengy_c`) |
| --- | --- | --- |
| Execution | one blocking loop; measurement takes about 41 s/min | tasks; measurement never waits for the network |
| Brokers | HiveMQ (TLS) + test.mosquitto.org | `mqtt_primary` only (TLS with certificate check) |
| Buffer | file/RAM buffer shared by both brokers | none; without a connection the message is dropped |
| Keepalive, LWT | keepalive 0, no LWT | keepalive 60 s, LWT `status=offline` |
| `minute.ts` | time measurement started, not aligned; after power-on the first `ts` can be from 2000 | start of minute (aligned); no minutes without a set clock |
| `agg` | counts measurements | clock-aligned window; `ts` = end of window; new `count` field |
| Field names | depend on the sensor (SEN55 `pm1_0`, SDS011 `pm25`) | the same for every sensor |
| Decimals (MQTT) | not rounded | 2 decimals |
| SC schedule | wall clock; "catch-up" after an NTP jump | uptime, no catch-up |
| NTP | on the first measurement; in practice never repeated | every hour, three servers |
| OTA | replaces `.py` files, transaction and trial | whole image, A/B, bootloader rollback |
| `reboot` | no token | token required |
| `ping` | log line on the device only | replies with a `diag` message, `kind: ping` |
| Local HTTP (8080), setup AP | present | absent; config over USB |
| SEN55 | Stop/Start every minute | continuous measurement |
| SDS011 | woken for the per-minute measurement (3 s warm-up), otherwise asleep | 30 s running in every minute, samples after 15 s warm-up |
| SPS30 diagnostics | `sps30_diag`, raw frames (`/sps30_raw`) | `sps30_diag` since `2026-12-14_02`, same protocol (differences: [OTA_KOMANDE.md 6.8](OTA_KOMANDE.md#68-razlike-c-i-micropython)); no `/sps30_raw` |
| Reset reason | `reset_cause` (1 = power-on or brownout) | precise `reset_reason` + `reset_cause` for compatibility |
| Where it hung or crashed | RTC stage marker (`last_stage`) | core dump, summary in boot diag (task, PC, backtrace) |

For SPS30 + BME280 (Rico, Kowalski), `minute` keeps the same field names, so database
queries do not need to change. What changes is the meaning of `ts` and the new `count` field
in `agg`.

## 19. Limitations and open questions

- Verified on one board only (Rico, S3), on a desk, on USB power and for less than 2 h
  without a break. Not verified: the ESP32 devkit, the BME280 (faulty on Rico), field power,
  24–48 h runs and behaviour during Wi-Fi and broker outages.
- The SC pressure unit (hPa as now, or Pa) is not confirmed.
- Meteo data is always posted as X-Pin 11 (BME280), whatever its source (e.g. SEN55 or
  BMP280).
- There is no persistent buffer, so messages produced during an outage are lost (a
  deliberate choice).
- The config cannot be changed remotely.
- Rejected commands (other than OTA) get no MQTT reply, only a serial log line.
- SPS30 diagnostics and the one-off cleaning (`sps30_diag`) exist since `2026-12-14_02`; every
  action has been tried on a real SPS30 (Rico, 2026-12-14). Automatic raw-frame capture
  (`/sps30_raw`) is not ported.
- Old configs with `retain: true` still apply to `minute` and `agg` until changed.
- The deliberate rollback test was done on Rico on 2026-12-14 in both scenarios (no
  confirmation, crash at start). Repeat it before important changes (ESP-IDF, partitions,
  MQTT); the procedure is in [UPUTSTVO_OTA.md, section 8](UPUTSTVO_OTA.md#8-test-povratka-rollback).
- The first move from MicroPython needs **one USB flash per device** (new partition table).
  OTA cannot switch a device from MicroPython to C++.

## 20. Source map

| File | Responsibility |
| --- | --- |
| `CMakeLists.txt` | `PROJECT_VER` (firmware version) |
| `main/main.cpp` | `app_main`, the main loop (`App`), configuration-error mode |
| `main/app_config.*` | loading and validating `config.json` |
| `main/board.*` | board profiles and pins |
| `main/clock.*` | SNTP, UTC clock, uptime |
| `main/wifi_link.*` | Wi-Fi STA and reconnection |
| `main/logic/wifi_watchdog.*` | escalation when Wi-Fi does not come back (no ESP-IDF dependency, tested in QEMU) |
| `main/mqtt_link.*` | MQTT connection, publishing, acknowledgements, command reception |
| `main/commands.*` | command parsing and token check |
| `main/sps30_probe.*` | `sps30_diag`: session, phases, rules, JSON report (no ESP-IDF dependency, tested in QEMU) |
| `main/payloads.*` | JSON for `minute` and `agg` |
| `main/sampler.*` | measurement task, minute window, sensor status, queues and execution of `sps30_diag` |
| `main/sensor_community.*` | SC task and HTTP POST |
| `main/ota_update.*` | OTA flow, manifest, trial boot, rollback |
| `main/diag.*` | boot, periodic and ping diagnostics, reset reason, core dump |
| `main/led.*` | WS2812 over RMT, modes, AQI colours, night dimming |
| `main/logic/measurement.h` | fields, `Sample`, `Record` |
| `main/logic/minute_window.*` | PM rule, trimmed mean, minute window |
| `main/logic/average_window.*` | average of minutes (aggregate, SC) |
| `main/logic/version.*` | version format and comparison |
| `main/logic/aqi.*` | AQI level for the LED |
| `main/sensors/*` | I2C bus, Sensirion CRC, SPS30, SEN55, BME280, SDS011 |
| `test/main/*` | Unity tests |
| `tools/*` | build, release, tests |
| `config/config.example.json` | example config |
| `partitions_*.csv`, `sdkconfig.defaults*` | partitions and ESP-IDF settings |
