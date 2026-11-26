# Pengy MicroPython Firmware: Technical Documentation

Status as of 2026-11-26. This describes the **`develop` checkout**, `FIRMWARE_VERSION =
"2026-11-13_01"` (`main.py:35`). Srpska verzija: [TEHNICKA_DOKUMENTACIJA.md](TEHNICKA_DOKUMENTACIJA.md).
The C++ port has its own documentation:
[`../../pengy_c/docs/TECHNICAL_DOCUMENTATION.md`](../../pengy_c/docs/TECHNICAL_DOCUMENTATION.md).
Diagrams (Mermaid, labels in Serbian): [DIJAGRAMI.md](DIJAGRAMI.md).

> **How to read this document**
> - Facts come from reading the code (with `file:line` references) and from the 109 host
>   tests, which pass.
> - On-device behaviour is confirmed only by the Codex documents. Where this document relies
>   on them, it says so.
> - Not every field device runs the `develop` version ([3](#3-versions-and-where-they-run)).
> - The issues in [section 21](#21-known-issues-and-risks) were found by reading the code. They
>   have not been confirmed on a device unless stated otherwise.
> - This document does not change or replace the Codex documents. They are listed in
>   [section 23](#23-related-documents).

## Contents

1. [Purpose](#1-purpose)
2. [System overview](#2-system-overview)
3. [Versions and where they run](#3-versions-and-where-they-run)
4. [Project structure](#4-project-structure)
5. [Startup](#5-startup)
6. [Main loop](#6-main-loop)
7. [Measurement](#7-measurement)
8. [MQTT](#8-mqtt)
9. [Sensor.Community and other uploaders](#9-sensorcommunity-and-other-uploaders)
10. [Commands](#10-commands)
11. [OTA update](#11-ota-update)
12. [SPS30 diagnostics and raw capture](#12-sps30-diagnostics-and-raw-capture)
13. [Reliability and recovery](#13-reliability-and-recovery)
14. [Diagnostics](#14-diagnostics)
15. [Local HTTP server and setup AP](#15-local-http-server-and-setup-ap)
16. [LED](#16-led)
17. [Boards](#17-boards)
18. [Configuration](#18-configuration)
19. [Tools and deployment](#19-tools-and-deployment)
20. [Tests](#20-tests)
21. [Known issues and risks](#21-known-issues-and-risks)
22. [Source map](#22-source-map)
23. [Related documents](#23-related-documents)

---

## 1. Purpose

Pengy measures air quality on an ESP32 microcontroller: PM1, PM2.5, PM4, PM10, temperature,
humidity and pressure. With a SEN55 it also measures VOC and NOx indices.

It sends its results:
- to MQTT brokers: per-minute data, an aggregate and diagnostics;
- directly to Sensor.Community.

Commands and OTA updates arrive over MQTT. That is the only remote channel, because the
devices are mounted on houses and cannot be reached physically.

This is the MicroPython firmware. A C++ port exists in parallel (`../pengy_c`) and has not
yet run on hardware.

## 2. System overview

```
  sensors (I2C / UART): SPS30 · SEN55 · BME280 · SDS011
            │
            ▼
  ┌──────────────────────┐  MQTT, TLS without certificate check  ┌──────────────┐    ┌───────────────────┐
  │ Pengy device         │ ────────────────────────────────────▶ │ HiveMQ Cloud │ ─▶ │ ESP32-C3 "server" │ ─▶ database
  │ MicroPython, ESP32   │ ◀──────────── commands cmd/# ──────── │ (primary)    │    └───────────────────┘
  │                      │ ── MQTT without TLS (optional) ─────▶ test.mosquitto.org (secondary)
  └──────────────────────┘
     │        │        └── HTTP :8080 on the LAN (/status, /info, /config)
     │        └── HTTP(S) GET: manifest + .py files (OTA)
     └── HTTPS POST, 145 s average ──▶ Sensor.Community
```

## 3. Versions and where they run

According to the Codex documents (`AGENTS.md`), as of 2026-11-26:

| Device | Version | Note |
| --- | --- | --- |
| `develop` checkout | `2026-11-13_01` | the version described here |
| Kowalski (S3 + SPS30 + BME280) | `.04` "combined" | installed over USB on 2026-11-13 |
| Lab S3 (COM12) | `.04` | spare board, no SPS30 attached |
| Rico (S3 + SPS30 + BME280) | `2026-11-12_07` | |
| Skipper (C3 + SEN55) | experimental `.05`–`.08` (`.mpy`) | none confirmed in operation |

Version `.04` ("OTA stability") is the source in `deploy/ota-stability-2026-11-13/source/`,
i.e. branch `codex/ota-stability`. It differs from `develop` mainly in OTA and command
handling ([11.7](#117-differences-in-version-04)).

## 4. Project structure

```
c3_mini/
  boot.py                 OTA recovery, then the legacy UPDATE_MAP mechanism
  main.py                 everything else: startup, main loop, publishing, HTTP server (1454 lines)
  ota_recovery.py         OTA activation transaction, trial boot, rollback
  ota/                    ota_manager.py (download, checks), ota_state.py
  maintenance_handler.py  MQTT commands (ota, reboot, ping, sps30_diag)
  net/mqtt_client.py      connection, TLS, publish, TCP probe
  umqtt/simple.py         MQTT client (umqtt.simple with local changes)
  offline_buffer.py       file buffer for unsent messages
  uploader/               sensor_community.py, pengy_api.py (stub), external_manager.py
  sensors/                drivers, factory, manager, PM rule, SPS30 diagnostics and capture
  boards/                 board profiles (pins)
  pengy_diag.py           RTC record of stage, crash and network error
  led_status.py, aqi_utils.py   LED and AQI
  setup.py, admin_setup.html    setup access point (AP) when there is no config
  config.json             device config (contains secrets; tracked in Git)
  tests/                  host tests (unittest)
  tools/                  deployment, OTA and diagnostics tools
  deploy/                 packages and backups (mostly in .gitignore)
  docs/                   documentation
```

## 5. Startup

### 5.1 `boot.py`

1. `ota_recovery.boot_check()` (`boot.py:6`) runs before any other import
   ([11.5](#115-ota_recoveryboot_check-at-boot)).
2. `apply_updates()` (`boot.py:40-47`) is the legacy **UPDATE_MAP** mechanism:
   - if `update_sensor_community.py`, `update_pengy_api.py` or `update_setup.py` exists, it is
     copied over the matching module and the source is deleted;
   - there is no hash check, no transaction and no rollback;
   - it is still active on `develop`.

### 5.2 `main()` up to the main loop

| # | Step | Where |
| --- | --- | --- |
| 1 | importing `led_status` creates the NeoPixel on GPIO 48 (hard-coded) | `led_status.py:11` |
| 2 | "startup" LED (blue) | `main.py:862` |
| 3 | `machine.reset_cause()`, previous RTC stage, `last_stage_ms` | `main.py:864-879` |
| 4 | `load_config()`; a missing or invalid config → **setup AP** ([15.2](#152-setup-ap)) and `return` | `main.py:111-116, 886-891` |
| 5 | LED settings, diagnostic and safe-mode values; `reset_cause == 3` (WDT) enables safe mode | `main.py:893-908` |
| 6 | **watchdog enabled**: only after the config is read, before Wi-Fi | `main.py:914` |
| 7 | Wi-Fi: power saving off, waits up to 20 s, then `wait_for_network_ready(15)` | `main.py:217-241, 922-928` |
| 8 | sensors (`create_sensors`, `SensorManager`) | `main.py:936-937` |
| 9 | MQTT "slots" for `mqtt_primary` and `mqtt_secondary` (**no connection at startup**); the OTA slot is the first broker with `allow_ota_commands` | `main.py:410-463, 941` |
| 10 | SC uploader (if enabled) and `ExternalManager` (without SC) | `main.py:945-974` |
| 11 | HTTP server on port 8080 | `main.py:977` |
| 12 | if there is no OTA trial: `ota_state.mark_successful(FIRMWARE_VERSION)`; then `Sps30Service` is created | `main.py:990-993` |

- There is no NTP at startup. The clock is first set during the first minute measurement
  (`main.py:624`).
- Config validation only checks for "empty or invalid". A wrong value type or a missing key
  raises an exception; the outer handler records it as a crash and calls `machine.reset()`
  (`main.py:1445-1454`).

## 6. Main loop

The loop is in `main.py:1010-1436`. One iteration takes about 300 ms (sleep) plus up to
100 ms in the HTTP `accept`. At the start of each iteration it takes
`now = time.time() + 946684800`, which is Unix epoch (MicroPython counts from 2000). That
same `now` is the `ts` of every message sent in that iteration.

| # | Job | Trigger | What it does | Blocking |
| --- | --- | --- | --- | --- |
| 1 | Feed WDT, stage `MAIN_LOOP_TICK` | every iteration | | — |
| 2 | Wi-Fi reconnect | not connected, every 15 s (`WIFI_COOLDOWN_S`) | `ensure_wifi_connected` | up to 8 s + `wait_for_network_ready(10)` (DNS with no deadline) |
| 3 | Wi-Fi "hard" reset | 5 consecutive failures | STA off for 500 ms, then on; **no device restart** | 0.5 s |
| 4 | LED | every iteration | Wi-Fi error, `tick()` | — |
| 5 | HTTP status | every iteration | `handle_status_request` | `accept` up to 0.1 s; client socket **without timeout** |
| 6 | Boot diag | once, after `boot_quiet_s`, retried every 10 s until it succeeds | `publish_to_all(..., "diag")` | MQTT; **not gated by safe mode** |
| 7 | Periodic diag | every `periodic_diag_s` (600 s), or every 30 s while a network-error record exists | | MQTT; skipped in safe mode |
| 8 | OTA slot connect | OTA slot has no client, every 30 s | `connect_mqtt` + subscribe | connect |
| 9 | Command reception | OTA slot has a client | `check_msg()` (one packet per iteration) | — |
| 10 | OTA | once a command was received | `ota_manager.start_update` | **the whole download runs inside the loop**, restart at the end |
| 11 | Trial-boot confirmation | an OTA journal exists | confirm after 30 s; `machine.reset()` after 180 s | — |
| 12 | SPS30 service | every iteration | `sps30_service.tick`, raw-frame and report publishing | MQTT |
| 13 | Sensor.Community | 145 s interval, not in safe mode, after boot quiet | average → POST, retry every 20 s at most twice | 0.5 s + up to 2 s + HTTP |
| 14 | **Minute measurement** | `now - last_minute_ts >= 60` | `perform_minute_sampling`, then publish `minute` | **about 40 s** for SPS30 + BME280, without feeding the WDT |
| 15 | Rebuild sensors | `sensor_fail_threshold` (3) consecutive minutes without pm2.5 and pm10 | `create_sensors` | — |
| 16 | Aggregate | `agg_window` (10) minutes collected | `calculate_aggregated`, publish `agg` | MQTT |
| 17 | Buffer flush | every 30 s, not in safe mode | `flush_all_buffers` | MQTT |
| 18 | LED restore | LED off | `restore()` | — |
| 19 | Exception in an iteration | any | record the crash; **`machine.reset()` if the same crash repeats 3 times** | — |

- There is no MQTT keepalive or ping. Connections are opened on demand, inside publishing
  ([8.1](#81-client)).
- NTP is called only from the minute measurement (`ensure_time_synced(3600)`). Once the clock
  has been set, in practice it is never repeated ([21](#21-known-issues-and-risks)).

## 7. Measurement

### 7.1 Sensor framework

- **Base class** (`sensors/base.py`) has `get_supported_fields()` and
  `measure_one_minute(samples_count, interval_seconds, trim_extremes)`.
- **Factory** (`sensors/factory.py:27-117`):
  - always creates the I2C bus (I2C0, SDA 4, SCL 5, 100 kHz) and runs `scan()`;
  - if `device.sensors` is set, it creates the sensors in that order (`sps30`, `sen55`,
    `bme280`, `sds011`);
  - an unknown name or a creation error is skipped.
- **Autodetect** runs when the sensor list is missing or empty:
  - address 0x69 adds **both** SEN55 **and** SPS30;
  - address 0x76 or 0x77 adds a BME280 at 0x76;
  - the SDS011 is never autodetected.
- **Manager** (`sensors/manager.py`) calls the sensors one after another and merges the
  results with `dict.update`. If two sensors return the same key, **the later one silently
  overwrites the earlier one**.

| Sensor | Fields |
| --- | --- |
| SPS30 | `pm1, pm2_5, pm4, pm10` |
| SEN55 | `pm1_0, pm2_5, pm4_0, pm10, temperature, humidity, voc_index, nox_index` |
| SDS011 | `pm25, pm10` |
| BME280 | `temperature, humidity, pressure` (BMP280: humidity is `None`) |

### 7.2 Minute measurement

- The number of samples is `sampling.samples_per_min`: 5 in code, 10 in the local config.
- The interval between samples is a **fixed 2 s** (`main.py:605`).
- Sensors are measured **one after another**, each running its full cycle. Approximate
  durations for 10 samples:

  | Sensor | Duration |
  | --- | --- |
  | SPS30 | about 20 s (+1 s after the first START) |
  | BME280 | about 20 s |
  | SEN55 | 25–34 s (5 s warm-up) |
  | SDS011 | 23–35 s (3 s warm-up) |

- With SPS30 + BME280 the loop is blocked for **about 40 s of every 60 s**. The WDT is fed
  only before the measurement, and its timeout is 120 s.
- **Trim:** per field, if there are more than 2 values, the smallest and the largest are
  dropped and the rest are averaged.
- After the measurement (`main.py:596-638`):
  1. `sanitize_pm` ([7.3](#73-pm-rule));
  2. AQI for the LED;
  3. only supported fields whose value is not `None` are kept;
  4. `ExternalManager.send_all`;
  5. it returns `{device, ts, data}`.
- `ts` is the time **before** the measurement, taken at the start of the iteration. It is
  not aligned to the minute.

### 7.3 PM rule

`sensors/pm_validation.py` applies to MQTT, the aggregate, SC and buffer replay:

> If any present PM field is outside **0..1000 µg/m³**, is not a number, or is NaN or ±∞,
> **all PM fields are removed** from that measurement. Meteo fields are kept. 0 and 1000 are
> valid values. The value is never clamped to 1000 and never replaced with zero.

The rule is applied in several places:
- **SPS30 driver**: one invalid sample rejects PM for the **whole minute**, before trimming.
- **Minute** (`main.py:609`), **aggregate** (`:683`) and **SC accumulation** (`:801`).
- **SC POST**: PM is skipped, meteo is still sent.
- **MQTT boundary** (`net/mqtt_client.py:211-214`).
- **File-buffer replay** (`offline_buffer.py:124-129`).

Known PM keys (aliases): `pm1/pm1_0/pm01`, `pm25/pm2_5/pm_2_5`, `pm4/pm4_0/…`,
`pm10/pm10_0/pm_10`. Because the rule is applied to the **merged** data, one bad PM value
from any sensor removes PM from every sensor for that minute.

### 7.4 Aggregate

- The aggregate is **count-based**, not time-based. Every minute goes into the list,
  including empty minutes and minutes from safe mode or boot quiet.
- When the list reaches `agg_window` (10), each field gets a plain mean over the minutes that
  have it, and the list is cleared.
- `ts` is the computation time, i.e. the end of the window. `minutes` is always
  `agg_window`, regardless of how many minutes were actually valid.

### 7.5 Drivers

**SPS30** (I2C 0x69, `sensors/sps30.py`)
- START (0x0010, float format) is sent only if measurement is not running, followed by
  `sleep(1)`. There is no STOP at the end of a cycle.
- Reading:
  - 0x0300 returns 60 B, i.e. 10 floats;
  - CRC-8 (polynomial 0x31, initial value 0xFF) is checked per word; a bad word gives `None`;
  - a sample is accepted only if all 4 PM values are valid.
- **Production reads do not wait for Data-Ready** (0x0202).
- Other commands are used only in diagnostics: version, product, serial number, status
  register, STOP, RESET, cleaning interval (read only), fan cleaning (0x5607).
- It returns `None` while a diagnostic probe is running and for 40 s after a cleaning.

**SEN55** (I2C 0x69, `sensors/sen55.py`)
- Cycle every minute:
  1. START (0x0021), then a 5 s wait;
  2. for each sample: Data-Ready (up to 3 tries, 300 ms apart), then 0x03C4 and 24 B;
  3. STOP in `finally`.
- Scaling: PM /10, RH /100, T /200, VOC and NOx /10. Only 0xFFFF is filtered as "unknown".
- `fallback_to_last=True`: if a cycle fails, it returns the **previous result** as a new one.

**SDS011** (UART 9600 8N1, `sensors/sds011.py`)
- The frame is `AA C0 … AB` with a checksum. The sleep/work command is `AA B4 06 01 …`.
- The sensor sleeps and wakes for each minute. Warm-up is `sds011_warmup_ms` (3000).
- It stays awake longer if PM ≥ 200 (300 s) or ≥ 800 (600 s); both thresholds are
  configurable.
- UART pins exist only in the C3 profile (UART1, TX 21, RX 20).

**BME280 / BMP280** (I2C 0x76, `sensors/bme280.py`)
- Chip ID 0x60 is a BME280; anything else is treated as a BMP280, with no rejection.
- A soft reset and calibration read follow. Settings: `ctrl_hum` 0x01, `ctrl_meas` 0x27,
  `config` 0xA0 (1000 ms standby).
- Compensation uses Bosch's integer formulas. Output is °C, %RH and **hPa**.

## 8. MQTT

### 8.1 Client

| Item | Value |
| --- | --- |
| Brokers | `mqtt_primary` and `mqtt_secondary`, each only if `enabled` |
| Default host/port | `test.mosquitto.org` / 1883. The port stays 1883 even with `tls` on, so it must be set in the config. |
| Client ID | `pengy_` + `hexlify(machine.unique_id())` (the MAC), the same on both brokers |
| TLS | `ssl=True`, `server_hostname` (SNI). **The server certificate is not verified.** |
| Keepalive / LWT / session | keepalive 0 (disabled), no LWT, `clean_session=True` |
| QoS | **0** for everything, both publish and subscribe |
| Before connecting | TCP probe (DNS + connect on a separate socket, at most 2 s). If it fails, no attempt is made. Error `-202` drops the Wi-Fi connection. |
| Attempts | `connect_retries` (2 in code, 5 locally), pause `connect_backoff_ms` (500, 400 locally) |
| Timeout | `connect(timeout=socket_timeout)` (5 s) on the raw TCP socket; set again before every publish |
| After an error | the broker enters a "cooldown": 15 s, or 30 s for the OTA slot. Publishing is skipped meanwhile. |

`umqtt/simple.py` has local changes compared with its first commit:
- it keeps the raw socket (`_sock`), because the TLS stream has no `settimeout`;
- it restores the timeout after `check_msg`;
- the callback also receives `retained` (`cb(topic, msg, retained)`).

`connect(timeout=...)` was present from the start.

### 8.2 Topics

| Topic | Retain | Brokers | Note |
| --- | --- | --- | --- |
| `{base}/{uid}/minute` | `retain` from config | all enabled | local config: primary `true` |
| `{base}/{uid}/agg` | `retain` | all | |
| `{base}/{uid}/diag` | `retain` | all | boot and periodic |
| `{base}/{uid}/diag` | false | OTA slot only | SPS30 diagnostic report |
| `{base}/{uid}/sps30_raw` | false | OTA slot only | only for two hard-coded UIDs ([12.2](#122-raw-capture-sps30_raw)) |
| `{base}/{uid}/cmd/#` | — | OTA slot | **subscription**, QoS 0 |

- `{base}` is the broker's `base_topic`. The default is `pengy/rs/nis`, but some code paths
  have no default, so the key must be present in the config.
- `{uid}` is `device.uid` (default `unknown`).
- `develop` has no `status`, LWT or `ota_status` topic. `ota_status` exists in `.04`
  ([11.7](#117-differences-in-version-04)).

### 8.3 Message formats

Values are **not rounded** on MQTT.

```json
{"device":"<uid>","ts":1794004633,"data":{"pm1":3.07,"pm2_5":4.6812,"pm4":5.2,"pm10":5.61,
 "temperature":21.34,"humidity":45.2,"pressure":1013.26}}
```

- **`minute`**: `{device, ts, data}`.
  - `ts` is the time before the measurement.
  - It is sent only if `data` is not empty, after `boot_quiet_s`, and not in safe mode.
- **`agg`**: `{device, ts, minutes, data}`.
  - `ts` is the end of the window, and `minutes` is `agg_window`.
  - A key with no numeric values becomes `null`.
- **`diag`**: fields are listed in [section 14](#14-diagnostics).
- After a cold start, the boot diag and the first minute carry a `ts` from the year 2000,
  because the clock is set only during the first measurement.

### 8.4 Publishing and buffers

- **If Wi-Fi is down or the broker is in cooldown**, no publish is attempted and **nothing
  is stored** (`main.py:526-535`).
- **If a publish was attempted and failed with a network error:**
  - `minute` goes to the **RAM buffer**: one shared list of at most 30 messages; the oldest
    is dropped and the list is lost on reset;
  - other messages (`agg`, `diag`) go to the **file buffer** `offline_buffer.jsonl` as
    `{"type","payload"}`, **with no record of the broker**. The file holds at most
    60,000 B; once that is exceeded, only the last 200 lines are kept;
  - `sps30_raw` is never stored.
- **Flushing** (every 30 s, not in safe mode):
  - the file buffer is flushed 5 messages per call, with a 2000 ms budget, for each broker
    in turn;
  - the RAM buffer is flushed only for its own broker and stops at the first network error.
- **Consequences** (from reading the code):
  - The file is shared, so the primary also receives messages that the secondary missed.
    These are **duplicates** on the primary, and the secondary never gets that message.
  - `agg` is rarely stored in practice, because a failed `minute` just before it puts the
    broker into cooldown.
  - QoS 0: "success" only means the bytes were written to the socket.

## 9. Sensor.Community and other uploaders

### 9.1 Sensor.Community (`uploader/sensor_community.py`)

- **Data:** the average of all minutes in the interval, not the last minute. Fields are pm1,
  pm2.5, pm4, pm10, temperature, humidity and pressure. Accumulation continues during boot
  quiet and safe mode.
- **Schedule** (`main.py:1240-1307`):
  - every `interval_seconds` (145) the average is frozen and sent;
  - a failure is retried every `retry_interval_seconds` (20), at most `retry_max` (2) times,
    after which the data is dropped;
  - after sending, `last_sc_ts` is advanced by the interval in a `while` loop until it
    catches up with the current time. After an NTP jump from the year 2000, that is **about
    5.9 million iterations** without feeding the WDT (estimate, not measured).
- **Request:**
  - POST to `base_url` (`https://api.sensor.community/v1/push-sensor-data/`);
  - headers: `Content-Type: application/json`, `X-Pin`, `X-Sensor` = `sensor_id`;
  - body: `{"software_version", "sensordatavalues":[{"value_type","value": str(round(v,2))}]}`.

  | X-Pin | `value_type` |
  | --- | --- |
  | `1` (PM) | `P0` = PM1, `P2` = PM2.5, `P1` = PM10, `P4` = PM4 |
  | `11` (meteo) | `temperature`, `humidity`, `pressure` |

  - Pressure is sent in **hPa**. A value above 2000 would be divided by 100.
- **Deadlines:**
  - a TCP probe of up to 2 s before each POST;
  - then `requests.post(timeout=sc_socket_timeout_s)` (5 s);
  - success is HTTP 200 or 201; after a 403 there is no inner retry.
- `send()` sends PM and meteo. If both fail, it tries once more after 250 ms. The worst case
  is 12 POSTs per interval.
- Meteo values are picked with `or`, so **0 °C or 0 % is treated as missing**.
- A failure is recorded as a network error (`sc_post:<pin>`) and speeds up the periodic diag
  to every 30 s.

### 9.2 Pengy API and ExternalManager

- `ExternalManager.send_all` is called every minute. Without SC it contains only
  `PengyApiUploader`, and only if `external.pengy_api.enabled` is set (default false).
- `PengyApiUploader` is a **stub**: it only prints "would send" and makes no HTTP request.
- `uploader/pengy_api.py.ota` is identical to `pengy_api.py`. It is a leftover from an old
  OTA test and is not used anywhere.

## 10. Commands

Commands arrive on `{base}/{uid}/cmd/#` through the OTA slot. The topic is not inspected.
The payload is a JSON object with `op`.

| `op` | Checks | Effect |
| --- | --- | --- |
| `ota` | `security.ota_enabled` (true). The token is checked **only if `ota_token` is set**: an empty token means any command is accepted. **A retained message is not rejected.** | Sets a flag; the main loop runs OTA. Any URL in the command is ignored. No MQTT reply. |
| `reboot` | **no token, no retained check** | `sleep(0.5)` and `machine.reset()` inside the callback |
| `ping` | — | log line only |
| `sps30_diag` | not retained, `ota_enabled`, correct `ota_token` (required), `test_id`, `seq` greater than the previous one | [12.1](#121-the-sps30_diag-command) |

- Invalid JSON or a rejected command is only printed to the log.
- With `clean_session` and QoS 0, a command sent while the device is offline is lost.
- A retained command is redelivered on every subscribe, so a retained `reboot` would cause a
  reboot loop.

## 11. OTA update

OTA replaces **individual `.py` files**, not the whole firmware image.

### 11.1 Manifest

The manifest address is chosen in this order (`ota/ota_manager.py:116-146`):
1. `ota.manifest_url`;
2. `ota.beta_manifest_url` (when `ota.channel` = `beta`);
3. `ota.latest_manifest_url`;
4. a built-in GitHub raw URL.

```json
{"device_type":"pengy-wifi","firmware_version":"2026-11-13_01","base_url":"https://…/",
 "total_size":123456,
 "files":[{"path":"main.py","size":61234,"sha256":"<64 hex>","url":"main.py"}, …]}
```

| Field | Rule (`ota_manager.py:24-54`) |
| --- | --- |
| `device_type` | must be `pengy-wifi` |
| `firmware_version` | `YYYY-MM-DD_NN` |
| `files[]` | 1–64 entries; `main.py` is required |
| `files[].path` | safe relative path, `.py` only, must not be a protected file, no duplicates |
| `files[].size` | 1..250,000 |
| `files[].sha256` | 64 lower-case hex digits |
| `files[].url` | absolute, or relative to `base_url`; `http(s)://` |
| `total_size` | sum of the sizes |

`ota_manifest.json` on the device is only a cache of the last downloaded manifest. The file
of the same name in the repository is a stale lab test.

### 11.2 Flow

1. The `ota` command sets a flag, and the main loop calls `handle_ota_cycle` →
   `ota_manager.start_update(config, feed=wdt)`.
2. The manifest is downloaded with `urequests.get(timeout=15)`, in 1 KB chunks, at most
   32 KB. The certificate is not verified.
3. The manifest is validated. If an OTA transaction is already in progress, the update is
   refused. That check comes **after** the manifest download.
4. **Version:** if `firmware_version <= current_version`, the update is refused. The
   comparison is **textual** and works only because of the date format. `unknown` always
   counts as older.
5. **Space:** free space must exceed 2 × `total_size`.
6. **Download:** each file goes to `<path>.ota` in 1 KB chunks, with SHA-256 computed during
   the download and the WDT fed. Exact size and hash are checked.
7. **Activation** (`ota_recovery.activate`):
   1. writes the journal `ota_transaction.json` with `phase: "activate"`;
   2. for each file: `path → path.bak` (if an original exists), then `path.ota → path`;
   3. then `phase: "trial"`;
   4. on error, it runs `rollback()`.
8. `ota_state` moves to `try_update`, then `machine.reset()`.

State JSON files are written atomically: `.tmp`, then rename, then `os.sync`.

| File | Content |
| --- | --- |
| `ota_transaction.json` | `{phase: activate\|trial\|rollback\|confirmed, version, boots, files:[{path, original}], legacy?}` |
| `ota_state.json` | `{current_version, pending_version, state: idle\|download\|activate\|try_update\|error, attempt, last_error}` |

**OTA never touches:** `boot.py`, `ota_recovery.py`, `config.json`, `ota_state.json`,
`ota_manifest.json`, `ota_transaction.json`, `sps30_command.json` and `offline_buffer.jsonl`.
Only `.py` files are allowed. Old files are never deleted.

### 11.3 Trial boot and confirmation

- **Confirmation** (`main.py:739-750`) requires all three:
  - the OTA slot is subscribed;
  - a diag was successfully published to the OTA broker;
  - at least 30 s have passed.

  It then runs `mark_successful(FIRMWARE_VERSION)` and `ota_recovery.confirm()`. PM is not a
  condition.
- **No confirmation after 180 s** triggers `machine.reset()`.
- `boot_check` allows **two trial boots**. On the third it rolls back. Crashes and WDT resets
  also count.

### 11.4 Rollback

`ota_recovery.py:53-74` does the following:
1. restores every `.bak` file;
2. deletes files that did not exist before;
3. sets `ota_state.state = error` and `last_error = rolled_back`;
4. removes the journal and resets the device.

On the next normal boot, `mark_successful` erases the rollback evidence.

### 11.5 `ota_recovery.boot_check()` at boot

| State | Action |
| --- | --- |
| no journal | try to adopt a legacy trial (`try_update` + matching manifest cache); otherwise nothing |
| `confirmed` | delete the journal |
| any other journal | start `machine.WDT(120000)`, so that an import error also leads to a reset |
| not `trial`, or `boots >= 2` | rollback + reset |
| `trial` and `boots < 2` | `boots += 1` |

### 11.6 Legacy mechanisms

- **UPDATE_MAP** in `boot.py` ([5.1](#51-bootpy)) works outside the transaction.
- **`--bootstrap`** packages (`tools/build_rico_diagnostic_release.py`) include
  `ota_recovery.py` and `boot.py`, so that the new recovery logic can be installed through
  the old `.03` updater. That first legacy activation is not protected against power loss.
- The old `.03` does not refresh `current_version`, so a manually written `test-ota-1`
  blocked every date-based version (`"2026…" <= "test-ota-1"`). Details are in the Codex
  documents.

### 11.7 Differences in version `.04`

| Topic | `develop` (`.01`) | `.04` |
| --- | --- | --- |
| Request ID | none | `request_id` (≤ 48 characters), otherwise `legacy-N` |
| Status over MQTT | none | `{base}/{uid}/ota_status`, plus an `ota` field in diag |
| Retained command | accepted | rejected (`retained_command`) |
| Busy | a new command just sets the flag again | `request_pending` |
| Trial boot in progress | checked after the manifest download | checked before the download |
| Pinned manifest | no | optional per-device `manifest_url` + `manifest_sha256` (`device == uid`) |
| `update_*.py` | not checked | OTA refused while such files exist |
| URL logging | manifest URL is printed | not printed |

Statuses on `ota_status` in `.04`:
- `accepted`, `rejected` (with a reason), `starting`, `manifest_validated`, `downloading`;
- `activating`, `rebooting`, `not_newer`, `failed` (with a reason), `confirmed`.

`reboot` and `ping` are the same as in `develop`.

## 12. SPS30 diagnostics and raw capture

### 12.1 The `sps30_diag` command

```json
{"op":"sps30_diag","action":"observe","test_id":"t1","seq":4,"token":"<ota_token>"}
```

**Acceptance** (`maintenance_handler.py:82-118`):
- the message must not be retained;
- `ota_enabled` must be on, and `ota_token` must be set and match;
- `test_id` is 1–40 characters;
- `seq` is an integer greater than the previous one. It is written atomically to
  `sps30_command.json` **before** execution, so even a refused action uses up its `seq`.

**Actions:**
- `observe`;
- `restart` (STOP + 100 ms);
- `reset` (0xD304);
- `clean` (0x5607);
- `cancel`.

**Ordering:**
- `restart`, `reset` and `clean` are allowed only after a delivered and completed `observe`
  with the same `test_id`, and each only once.
- `reset` also requires a preceding `restart`.
- `cancel` is always allowed.

**Probe** (`sensors/sps30_probe.py`) does one bus operation per loop iteration:
1. version → product → serial number → cleaning interval (read only) → status;
2. the intervention;
3. START if needed, then a 30 s wait;
4. up to 10 frames;
5. status afterwards.

The deadline is 120 s, or 180 s for `clean`. Outcomes are `complete`, `timeout`,
`cancelled` and `command_failed`.

**During the probe**, production SPS30 PM measurement is paused. After `clean`, PM is
suppressed for 40 s, even after `cancel`.

**Report** goes to `{base}/{uid}/diag`, without retain, as
`{device, ts, fw, sensor_diagnostics: {Sps30Sensor: …}}`. It is sent at most 3 times, 30 s
apart. It contains:
- `test_id`, `phase`, `outcome`;
- `info`: firmware, serial number, cleaning interval, status before and after (fan, laser),
  commands sent;
- `ready`, CRC errors;
- `samples`: `raw_pm`, `pm_min`/`pm_max` and more;
- `raw_all`.

Commands are sent with `tools/rico_mqtt.py`. Without `--send`, the tool only shows the plan.

### 12.2 Raw capture (`sps30_raw`)

- Capture is enabled only for **two UIDs hard-coded** in the source: Kowalski and the lab
  board (`sensors/sps30_capture.py:8`).
- Per cycle it records at most 16 PM rows and 3 full examples. Rejected frames and frames
  with a CRC error take priority.
- The topic is `{base}/{uid}/sps30_raw`, through the OTA slot only and without retain.
  Nothing is buffered.
- At most one attempt per 60 s. A normal cycle is sent at most once per 600 s.
- Before each read it adds a Data-Ready transaction, but only to observe it: the read still
  does not wait for it.
- PC-side decoding: `tools/decode_sps30_capture.py`.

## 13. Reliability and recovery

| Mechanism | Trigger | Action |
| --- | --- | --- |
| Watchdog | `watchdog.enabled` (true), `timeout_ms` (120,000) | reset |
| Safe mode | `reset_cause == 3` (WDT) | for `safe_mode_after_wdt_s` (600 in code, 300 locally) no minutes, agg, periodic diag, SC or flush are sent. Boot diag, OTA and the SPS30 report still run. **Data is not stored.** |
| Repeated crash | the same exception "fingerprint" ≥ 3 times (RTC) | `machine.reset()` |
| Sensors without PM | 3 minutes without pm2.5 and pm10 | rebuild the sensors |
| Wi-Fi | 5 failures | restart the STA interface, **no device restart** |
| OTA trial boot | no confirmation within 180 s, or a third boot | reset, then rollback |
| Invalid config | — | setup AP for 180 s, then `main()` returns. **The board stays at the REPL with no WDT.** |

**Where the WDT is not fed:**
- during sensor measurement (about 40 s);
- during NTP;
- in `external_mgr.send_all`;
- while an HTTP client is being handled.

`reset_cause` is sent as the number from `machine.reset_cause()`. In the standard ESP32 port,
code 1 covers both power-on and brownout, and code 3 is the watchdog.

## 14. Diagnostics

### 14.1 RTC record (`pengy_diag.py`)

The whole record is one JSON blob in `rtc.memory()`, read, modified and written back on every
call. It contains:
- `stage`: `{stage, t_ms, ts}`, the last stage. `set_stage` is called dozens of times per
  iteration.
- `crash_last`: type, message, traceback tail, stage, memory, Wi-Fi, RSSI, time.
  `crash_count` and `crash_key` are used for the "same crash 3 times" rule.
- `net_last`: `{op, errno, ts}`, the last network error (MQTT publish, SC POST, SC TCP
  probe).

`last_stage_ms` is the age of the last marker at boot, at 1 s resolution. It is **not** a
call duration and not the previous uptime.

### 14.2 Messages

**`boot`** is sent once after boot and retried every 10 s until it succeeds. Fields:
- `device`, `ts`, `fw`, `kind: "boot"`;
- `reset_cause`, `last_stage`, `last_stage_ms`;
- `mem_free`, `mem_alloc`, `uptime_ms`;
- `wifi`, `wifi_fail_count`, `rssi`;
- `net_op`, `net_errno`;
- optional `prev_crash`, `prev_crash_count` and `sensor_diagnostics`.

When the boot diag succeeds, the crash and network-error records are cleared.

**`periodic`** is sent every `periodic_diag_s` (600 s), or every 30 s while a network-error
record exists. Its fields are the same as `boot` without the crash and stage fields, plus
`kind: "periodic"` and `reset_cause_last`.

`wifi_fail_count` is always 0 in both diags. A diag is sent only while Wi-Fi is connected,
and the counter is reset when connected.

## 15. Local HTTP server and setup AP

### 15.1 HTTP server (port 8080)

`0.0.0.0:8080` handles one request per iteration with a single `recv(512)`. There is no
authentication.

| Path | Returns |
| --- | --- |
| `/status` | supported fields, the whole `config.device`, `last_sc` (always `null`) |
| `/info` | `fw`, uid, geo (lat, lon, altitude, ground_offset), `streams`, `ts` |
| `/config` | **the whole config, with every password and token** |

### 15.2 Setup AP

The setup AP starts only when the config is missing or invalid (`setup.py`).

- The AP is named `PENGY-setup`, the same for every device, and its password is fixed in the
  code.
- The HTTP server runs on port 80:
  - `/wifi` saves the SSID and password and resets the device;
  - `/admin` is a PIN form, followed by `admin_setup.html`.
- After 180 s with no request, the AP is switched off and the function returns. Nothing runs
  after that ([13](#13-reliability-and-recovery)).
- Limitations found by reading the code:
  - the admin form writes the legacy `mqtt` key, while the runtime reads only `mqtt_primary`
    and `mqtt_secondary`;
  - the form overwrites some fields with empty values;
  - a POST without `admin_pin` skips the PIN check;
  - `%XX` encoding is not decoded;
  - `DEFAULT_CONFIG` contains the data of one real device.
- `wifi_login.html` is not used.

## 16. LED

- The WS2812 is on **GPIO 48, hard-coded** (`led_status.py:5-11`). The board profile is not
  used.

| Mode | Display |
| --- | --- |
| startup | blue `(0,0,80)` |
| AQI 0–5 | `(0,200,120)`, `(0,160,40)`, `(200,180,0)`, `(150,27,0)`, `(150,0,0)`, `(150,0,90)` |
| OTA in progress | red/blue every 200 ms (the loop is not running then, so in practice it does not animate) |
| OTA error | red/off every 700 ms. **Not cleared until restart**, even after "no newer version". |
| no Wi-Fi | `(220,0,0)` blinking every 1 s |

**AQI** (`aqi_utils.py`): the worse of the PM2.5 and PM10 levels applies.
- PM2.5 thresholds are `[10, 20, 25, 50, 75]`, and PM10 thresholds are `[20, 35, 50, 100, 150]`.
- Above the last threshold is level 5.

**Night dimming:**
- keys `led.night_*`;
- from 17:00 to 06:00 **UTC**, at 10 % brightness;
- checked every 30 s;
- while the clock is not set (year < 2024), the LED is dimmed.

## 17. Boards

The profile is chosen with `device.board` (`boards/selector.py`). An unknown name
**silently** gives `c3_lolin`.

| Profile | Names | I2C | SDS011 UART | Other |
| --- | --- | --- | --- | --- |
| `c3_lolin` | `c3_lolin` (and the default) | I2C0, SDA 4, SCL 5, 100 kHz | UART1, TX 21, RX 20 | |
| `esp32s3_n16r8` | `esp32s3_n16r8`, `s3_n16r8`, `esp32s3` | same | — | `MIC_ADC = 6` (unused) |
| `esp32d` | `esp32d` | same | — | |

## 18. Configuration

The config is `config.json` at the root of the device's file system.

**Important:**
- the file is tracked in Git and contains real secrets;
- the local copy is currently modified;
- `tools/upload.ps1` copies it to the device.

Secret values are not listed here. "Local" marks the value in the current local config where
it differs from the default.

| Key | Code default | Note |
| --- | --- | --- |
| `wifi.ssid`, `wifi.password` | — | |
| `device.uid` | `unknown` | part of the topic |
| `device.board` | `""` → `c3_lolin` | local `esp32s3_n16r8` |
| `device.sensors` | empty → autodetect | local `["sps30","bme280"]` |
| `device.bme280_address` | 0x76 | |
| `device.sps30_diagnostics` | off | must be exactly `true` |
| `device.sds011_warmup_ms` | 3000 | |
| `device.sds011_keep_awake_pm_threshold` / `_hold_s` | 200.0 / 300 | |
| `device.sds011_suspect_pm_threshold` / `_hold_s` | 800.0 / 600 | |
| `device.lat/lon/altitude/ground_offset/streams` | — | only `/info` and `/status` |
| `device.name/description/status` | — | setup only |
| `mqtt_primary\|secondary.enabled` | false | |
| `….host` / `.port` | `test.mosquitto.org` / 1883 | |
| `….username` / `.password` | — | |
| `….tls` | false | |
| `….connect_retries` / `.connect_backoff_ms` / `.socket_timeout` | 2 / 500 / 5 | local 5 / 400 |
| `….base_topic` | `pengy/rs/nis` (not everywhere) | always set it |
| `….retain` | false | local primary `true` |
| `….allow_ota_commands` | false | the first such broker is the OTA slot |
| `sampling.samples_per_min` | 5 | local 10 |
| `sampling.trim` | true | |
| `sampling.agg_window` | 10 | number of minutes |
| `external.sensor_community.enabled` | false | |
| `….base_url` | SC URL | |
| `….sensor_id` | `pengy-wifi-unknown` | |
| `….software_version` | `pengy-wifi-1.0` | |
| `….interval_seconds` | 145 | |
| `….retry_interval_seconds` / `.retry_max` | 20 / 2 | |
| `….sc_socket_timeout_s` | 5 | |
| `external.pengy_api.*` | `enabled` false | stub |
| `watchdog.enabled` / `.timeout_ms` | true / 120000 | |
| `recovery.periodic_diag_s` | 600 | |
| `recovery.safe_mode_after_wdt_s` | 600 | local 300 |
| `recovery.sensor_fail_threshold` | 3 | |
| `recovery.flush_max_per_cycle` / `.flush_time_budget_ms` | 5 / 2000 | |
| `power.boot_quiet_s` | 20 | |
| `security.ota_enabled` | true | also gates `sps30_diag` |
| `security.ota_token` | — | empty = OTA without a token; `sps30_diag` requires it |
| `security.require_secure_ota` | false | the OTA slot must use TLS |
| `security.admin_pin` | — | setup only |
| `ota.manifest_url`, `.channel`, `.latest_manifest_url`, `.beta_manifest_url` | `""`, `latest`, `""`, `""` | [11.1](#111-manifest) |
| `led.night_dim_enabled` | true | |
| `led.night_start_hour_utc` / `.night_end_hour_utc` | 17 / 6 | |
| `led.night_brightness_percent` | 10 | |

## 19. Tools and deployment

### 19.1 `tools/`

The "Device/network" column shows whether a tool touches a device or the network.

| Tool | Purpose | Device/network |
| --- | --- | --- |
| `upload.ps1` | mpremote copies the modules and every root `*.py/*.json/*.html`, then resets | **device**; overwrites `config.json`, `ota_state.json` and `ota_manifest.json` with the repository copies |
| `build_rico_diagnostic_release.py` | builds an OTA release (manifest, `--bootstrap`) | local |
| `publish_rico_ota.py`, `publish_kowalski_ota.py` | publish a release to GitHub and verify the public URLs | **push / network** |
| `rico_mqtt.py` | MQTT commands (`ota`, `sps30_diag` actions, `watch`); without `--send`, plan only | network with `--send` |
| `kowalski_capture.py` | OTA for Kowalski after checking the public manifest | network with `--send` |
| `lab_ota_during_probe.py` | observe + OTA to the lab UID (**no dry run**) | network |
| `upgrade_kowalski_usb.py` | USB upgrade: UID check, backup, staging, `ota_recovery.activate` | device with `--apply` |
| `kowalski_combined.py` | wrapper for the `.04` USB kit | device / network |
| `kowalski_usb_preflight.py` | reads identity and 3 SPS30 frames, saves the device config locally | **device** |
| `test_kowalski_ota_lab.py`, `monitor_sps30_lab.py` | lab (COM12) tests and serial log | device |
| `install_skipper.py`, `monitor_skipper.py`, `build_skipper.py`, `prepare_skipper*.py` | Skipper (C3, `.mpy`) | device / local |
| `decode_sps30_capture.py`, `summarize_kowalski_capture.py`, `compare_sps30_upgrade.py` | PC-side analysis | local |
| `verify_sps30_target.py`, `check_*_target.py` | scripts that run **on the device** | device |
| `check_ota_scenarios.py` | old OTA test; **stale** | local |
| `commit_ota_stability_branch.py`, `prepare_sps30_local_test.py` | `.04` Git branch, lab install | local |

Per `AGENTS.md`: `upload.ps1` is not used for field devices. Kowalski has its own USB
procedure.

### 19.2 `deploy/`

Most of the content is in `.gitignore` and contains private backups.

| Folder | Content |
| --- | --- |
| `rico-2026-11-06/` | full install for Rico (MicroPython `.bin`, package, backups) |
| `kowalski-2026-11-10/` | first Kowalski deployment |
| `rico-sps30-2026-11-12_05/_06/_07` | OTA releases (bootstrap and normal) |
| `sps30-lab-2026-11-12/`, `sps30-clean-lab-2026-11-12/` | lab HTTP roots and installs |
| `kowalski-sps30-2026-11-13_01/` | `.01` package, OTA zip, USB kit |
| `ota-stability-2026-11-13/` | `.04` source and lab candidates |
| `kowalski-combined-2026-11-13_04/` | `.04` USB package and kit |
| `skipper-sen55-2026-11-13_05..08` | C3/SEN55 `.mpy` builds |

The USB ZIP archives are built from an allowlist of files and contain no config or backup.
The `usb-kit/` folder on disk, however, does contain a private config backup.

## 20. Tests

```powershell
cd D:\Daniel\mikrokontroleri\pengy\c3_mini
python -B -m unittest discover -s tests -v
```

Result on 2026-11-26: **109 tests, all pass**, in about 4 s. There are 102 distinct methods,
because 7 tests run twice through a subclass. The tests use simulated sockets and need no
device or network.

| File | Count | Covers |
| --- | --- | --- |
| `test_pm_validation.py` | 15 | PM rule, aliases, 0/1000, SPS30 cycle, minute/agg/SC/MQTT/buffer |
| `test_sps30_capture.py` | 10 | capture bounds, priority, rate limit, UID |
| `test_sps30_channel_mapping.py` | 3 | distinct PM channels end to end |
| `test_sps30_diagnostics.py` | 12 | passive diagnostics do not change the result |
| `test_sps30_probe.py` | 13 | command journal, token, retain, probe stages, cleaning |
| `test_ota_recovery.py` | 20 | journal, rollback, power loss, hash/size, confirmation |
| `test_kowalski_usb_upgrade.py` | 8 | USB tool: identity, backup, trial |
| `test_led_dimming.py` | 12 | night dimming |
| `test_mqtt_buffer_routing.py` | 6 | per-broker RAM buffer |
| `test_network_timeouts.py` | 10 | MQTT/TLS/HTTP timeouts |

**There are no tests** for:
- the SEN55, SDS011 and BME280 drivers;
- autodetect;
- key merging in the manager;
- sensor rebuild;
- the main loop as a whole.

## 21. Known issues and risks

From reading the code, 2026-11-26. Not confirmed on a device unless stated otherwise. N1–N16
refer to the analysis in
[CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md](CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md) (in Serbian).

### Security

| Issue | Consequence | Where |
| --- | --- | --- |
| `/config` on port 8080 without authentication | anyone on the LAN sees the Wi-Fi, MQTT account and OTA token (N1) | `main.py:327-329` |
| `reboot` without a token or retained check | anyone who can write to the broker can restart the device; a retained `reboot` causes a loop | `maintenance_handler.py:170-173` |
| An empty `ota_token` means OTA without a token; a retained `ota` is not rejected | | `maintenance_handler.py:159-164` |
| TLS without certificate verification (MQTT, OTA) | a fake server is possible | `net/mqtt_client.py:146-147` |
| Setup AP: fixed name and password, PIN bypass | | `setup.py` |
| `config.json` with secrets is in Git | `upload.ps1` spreads it to devices | `tools/upload.ps1` |

### Timing and stalls

| Issue | Consequence | Where |
| --- | --- | --- |
| The minute measurement blocks for about 40 s without feeding the WDT | the loop does nothing else (N2) | `sensors/manager.py`, `main.py:1315` |
| HTTP client without a timeout | one slow client can stall the loop until a WDT reset (N1) | `main.py:303-356` |
| SC "catch-up" after an NTP jump | about 5.9 million iterations without the WDT (N3) | `main.py:1292-1293, 1303-1304` |
| NTP is not repeated; the first `ts` is from the year 2000 | (N4) | `main.py:191-214` |
| DNS in `wait_for_network_ready` has no deadline | (N5) | `main.py:118` |
| After the setup timeout `main()` returns | the board sits at the REPL with no WDT until power-cycled (N11) | `main.py:891` |

### MQTT and data

| Issue | Consequence | Where |
| --- | --- | --- |
| Shared file buffer | duplicates on the primary, loss on the secondary (N6) | `offline_buffer.py`, `mqtt_client.py:296-300` |
| Keepalive 0, no LWT, QoS 0 | a half-open connection goes unnoticed (N9) | `umqtt/simple.py` |
| The command subscription can go "stale" after a reconnect through flush | commands do not arrive until the next reconnect (inference) | `main.py:510-514` |
| Count-based aggregate; `minutes` is always `agg_window` | after a stall the aggregate covers more than 10 min (N16) | `main.py:1380-1394` |
| Safe mode neither sends nor stores data | up to 10 min of data lost after a WDT reset | `main.py:1366-1409` |
| SC meteo `or` | 0 °C / 0 % is not sent (N14) | `uploader/sensor_community.py:216-218` |
| SC pressure unit (hPa or Pa) | not confirmed | |

### Sensors

| Issue | Consequence | Where |
| --- | --- | --- |
| Sensor rebuild when there is no pm2.5 and pm10 | a device without a PM sensor rebuilds every 3 min; minutes with PM > 1000 (Kowalski) also trigger it and send START again | `main.py:1335-1351` |
| SEN55 `fallback_to_last` | an old measurement is sent as new (N14) | `sensors/sen55.py:179, 226-227` |
| SEN55 Stop/Start every minute, 5 s warm-up; 0x7FFF not filtered | | `sensors/sen55.py` |
| SPS30 without Data-Ready in production | the same measurement may be read twice | `sensors/sps30.py:199-205` |
| Autodetect on 0x69 adds both SEN55 and SPS30 | | `sensors/factory.py:99-107` |
| Key collisions in the manager (later wins) | | `sensors/manager.py:48` |
| SDS011: the UART is not drained, so the oldest frame is read | | `sensors/sds011.py` |

### OTA and tools

| Issue | Consequence | Where |
| --- | --- | --- |
| UPDATE_MAP in `boot.py` | changes outside the transaction, no rollback | `boot.py:8-47` |
| No `ota_status` on `develop` | OTA progress is not visible remotely | fixed in `.04` |
| Rollback evidence is erased on the next boot | | `main.py:990-991` |
| Without an OTA slot (no `allow_ota_commands`) the trial cannot be confirmed | always rolls back | `main.py:739-750` |
| `watchdog.enabled=false` during a trial | the 120 s WDT from `boot.py` is never fed | `ota_recovery.py:128` |
| `check_ota_scenarios.py` is stale; `publish_rico_ota.py` expects 12/14 files while the builder produces 13/15 | | `tools/` |

### Other

- The LED on GPIO 48 is hard-coded, and on a C3 the import probably fails (N12).
- An OTA error stays on the LED until restart.
- `wifi_fail_count` is always 0 in diag.
- The same crash 3 times means an immediate reset, and the counter is cleared only after a
  successful boot diag.
- The Codex documents disagree with the code in places:
  - `PENGY_CONTEXT.md` does not mention `ota_recovery` in `boot.py`, `sps30_diag` or
    `sps30_raw`;
  - `RICO_SPS30_DIAGNOSTICS_2026-11-12.md` says there is no cleaning, but the code has
    `clean`;
  - branch `codex/ota-stability` exists on `origin`, although the documents say it was not
    pushed.

## 22. Source map

| File | Responsibility |
| --- | --- |
| `boot.py` | `ota_recovery.boot_check()`, UPDATE_MAP |
| `main.py` | config, Wi-Fi, NTP, MQTT slots, `publish_to_all`, buffers, measurement, aggregate, SC schedule, OTA cycle and trial boot, HTTP server, main loop |
| `maintenance_handler.py` | `ota`, `reboot`, `ping`, `sps30_diag` commands |
| `net/mqtt_client.py` | TCP probe, connection, TLS, publish, subscription |
| `umqtt/simple.py` | MQTT protocol |
| `offline_buffer.py` | file buffer |
| `uploader/sensor_community.py` | SC POST |
| `uploader/pengy_api.py`, `external_manager.py`, `base.py` | stub API, uploader management |
| `ota/ota_manager.py` | manifest, checks, download |
| `ota/ota_state.py` | `ota_state.json` |
| `ota_recovery.py` | transaction, trial boot, rollback |
| `sensors/factory.py`, `manager.py`, `base.py` | sensor creation and merging |
| `sensors/pm_validation.py` | PM rule |
| `sensors/sps30.py`, `sen55.py`, `sds011.py`, `bme280.py` | drivers |
| `sensors/sps30_diag.py`, `sps30_probe.py`, `sps30_service.py`, `sps30_capture.py` | SPS30 diagnostics and capture |
| `pengy_diag.py` | RTC record of stage, crash and network error |
| `led_status.py`, `aqi_utils.py` | LED, AQI |
| `setup.py`, `admin_setup.html` | setup AP |
| `boards/*` | board profiles |
| `urequests.py` | wrapper around `requests` |

## 23. Related documents

| Document | Content |
| --- | --- |
| [`../AGENTS.md`](../AGENTS.md) | Codex: current device status, working rules, PM policy |
| [PENGY_CONTEXT.md](PENGY_CONTEXT.md) | Codex: overview and code map |
| [HISTORY_AND_DECISIONS.md](HISTORY_AND_DECISIONS.md) | Codex: history and decisions |
| [ISSUES_AND_NEXT_STEPS.md](ISSUES_AND_NEXT_STEPS.md) | Codex: issues and next steps |
| [OTA_REVIEW.md](OTA_REVIEW.md), [OTA_STABILITY_BRANCH_2026-11-13.md](OTA_STABILITY_BRANCH_2026-11-13.md) | Codex: OTA (the first is historical) |
| `RICO_*`, `KOWALSKI_*`, `SPS30_*`, `IZVESTAJ_KOWALSKI_SKIPPER_*` | Codex: deployments, diagnostics, cleaning, field findings |
| [CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md](CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md) | Claude: analysis, findings N1–N16, proposal to move to C++ (in Serbian) |
| [`../../pengy_c/docs/`](../../pengy_c/docs/) | C++ port: technical documentation and report |
