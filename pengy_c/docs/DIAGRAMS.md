# Pengy: Diagrams (C++ Firmware and System)

The diagrams are written in [Mermaid](https://mermaid.js.org). GitHub renders them directly;
VS Code needs an extension (e.g. "Markdown Preview Mermaid Support"). They describe the code
of version `2026-11-26_01`; details are in [TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md).
MicroPython diagrams: [`../../c3_mini/docs/DIAGRAMS.md`](../../c3_mini/docs/DIAGRAMS.md).
Srpska verzija: [DIJAGRAMI.md](DIJAGRAMI.md).

## Contents

1. [System overview](#1-system-overview)
2. [Tasks and data flow](#2-tasks-and-data-flow)
3. [Main loop](#3-main-loop)
4. [Startup (boot)](#4-startup-boot)
5. [OTA update](#5-ota-update)
6. [New version states (trial boot)](#6-new-version-states-trial-boot)
7. [Message timing](#7-message-timing)
8. [Comparison with the MicroPython firmware](#8-comparison-with-the-micropython-firmware)
9. [Flash partitions](#9-flash-partitions)

## 1. System overview

The device publishes to HiveMQ (MQTT, TLS) and directly to Sensor.Community. The ESP32-C3
server writes the MQTT messages to a database. Commands and OTA arrive over MQTT only.

```mermaid
flowchart LR
    subgraph SEN["Sensors"]
        SPS["SPS30<br/>I2C 0x69"]
        BME["BME280<br/>I2C 0x76"]
        OPT["SEN55 / SDS011<br/>optional"]
    end
    DEV["Pengy device<br/>ESP32-S3 or ESP32"]
    HIVE["HiveMQ Cloud<br/>MQTT, TLS 8883"]
    SRV["ESP32-C3 server"]
    DB[("Database")]
    SC["Sensor.Community API"]
    HOST["HTTPS host<br/>OTA manifest and .bin"]
    OP["You or a tool<br/>commands and OTA"]

    SEN --> DEV
    DEV -- "minute, agg, diag,<br/>status, ota_status" --> HIVE
    HIVE -- "cmd/..." --> DEV
    HIVE --> SRV --> DB
    DEV -- "HTTPS POST every 145 s" --> SC
    DEV -- "HTTPS GET only on an OTA command" --> HOST
    OP -- "cmd/ota, cmd/reboot, cmd/ping" --> HIVE
```

## 2. Tasks and data flow

Measurement, publishing and OTA run in separate tasks and talk through queues, so
measurement never waits for the network. `main` and `sampler` are supervised by the task
watchdog (60 s).

```mermaid
flowchart LR
    subgraph TS["Task sampler: priority 5, WDT"]
        S1["Read all sensors<br/>every 3 s"] --> S2["MinuteWindow<br/>PM rule, trim"]
    end
    Q1[["Queue minutes, 4"]]
    subgraph TM["Task main: priority 1, WDT"]
        M1["on_minute"]
        M2["Aggregate<br/>10 min, clock-aligned"]
        M3["SC average<br/>since last post"]
        M4["Commands"]
        M5["Diagnostics, health,<br/>trial boot, LED"]
    end
    Q2[["SC queue, 1, overwritten"]]
    Q3[["Queue commands, 4"]]
    subgraph TC["Task sc: priority 3"]
        C1["HTTPS POST<br/>X-Pin 1 and 11"]
    end
    subgraph TO["Task ota: priority 4, only during OTA"]
        O1["Manifest, download,<br/>checks, restart"]
    end
    subgraph TE["esp-mqtt, ESP-IDF"]
        E1["TLS connection, keepalive,<br/>reconnect"]
    end

    S2 -- "Record at minute boundary" --> Q1 --> M1
    M1 -- "minute" --> E1
    M1 --> M2 -- "agg" --> E1
    M1 --> M3 -- "every 145 s" --> Q2 --> C1
    E1 -- "cmd/..." --> Q3 --> M4
    M4 -- "ota" --> O1
    O1 -- "ota_status" --> E1
    M5 -- "diag" --> E1
```

## 3. Main loop

One iteration takes at most about 200 ms. Each step is one short function in `main.cpp`.

```mermaid
flowchart TD
    A(["Start of iteration"]) --> B["esp_task_wdt_reset"]
    B --> C{"MQTT started?"}
    C -- "no, 20 s passed and Wi-Fi is up" --> C1["mqtt_start"] --> D
    C -- "yes" --> D
    D["Wait for a minute from the queue,<br/>at most 200 ms"] --> E{"Minute received?"}
    E -- "yes" --> E1["on_minute:<br/>LED AQI, MQTT minute,<br/>aggregate, SC window"] --> F
    E -- "no" --> F
    F["SC every 145 s:<br/>average goes to task sc"] --> G["Boot diag until<br/>the broker acknowledges it"]
    G --> H["Periodic diag every 600 s"] --> I["Commands:<br/>ping, reboot, ota"]
    I --> J["Trial boot:<br/>confirm or roll back"] --> K{"Health"}
    K -- "OTA longer than 15 min or<br/>30 min without broker ack" --> R(["esp_restart"])
    K -- "ok" --> L["LED"] --> A
```

## 4. Startup (boot)

```mermaid
flowchart TD
    P(["Power-on or reset"]) --> BL{"Bootloader: new version<br/>left unconfirmed?"}
    BL -- "yes" --> OLD["Starts the previous version"] --> APP
    BL -- "no" --> APP["app_main"]
    APP --> W["Task WDT, NVS,<br/>reset reason, core dump"]
    W --> OT["ota_init:<br/>trial boot, or a rollback<br/>not reported yet?"]
    OT --> CF{"config.json valid?"}
    CF -- "no" --> ERR["Config-error mode:<br/>LED fast red, WDT fed,<br/>on a trial boot rollback after 600 s"]
    CF -- "yes" --> HW["Board profile, LED"]
    HW --> NET["Wi-Fi STA, SNTP"]
    NET --> TS["Queues, task sampler,<br/>task sc if SC is enabled"]
    TS --> LOOP["Main loop"]
    LOOP --> MQ["After 20 s and Wi-Fi up:<br/>MQTT, status online,<br/>subscribe to cmd/..."]
    MQ --> BD["Boot diag,<br/>waits for the clock up to 90 s"]
    BD --> ACK{"Broker acknowledged?"}
    ACK -- "no, retry in 30 s" --> BD
    ACK -- "yes" --> OK["Core dump erased;<br/>trial version confirmed<br/>after 30 s of uptime;<br/>after a rollback: rolled_back"]
```

## 5. OTA update

```mermaid
sequenceDiagram
    autonumber
    participant T as You or a tool
    participant B as HiveMQ
    participant M as Task main
    participant O as Task ota
    participant H as HTTPS host
    participant L as Bootloader

    T->>B: cmd/ota with op, token, request_id (no retain)
    B->>M: command
    M->>M: check token and ota_enabled
    alt no manifest_url, trial boot in progress or OTA already running
        M-->>B: ota_status rejected
    else accepted
        M->>O: start task
        O-->>B: accepted
        O->>H: GET manifest.json
        H-->>O: device_type, chip, version, url, size, sha256
        alt version is not newer
            O-->>B: up_to_date
        else new version
            O-->>B: downloading
            O->>H: GET .bin into the other OTA slot
            O->>O: check image version, size and SHA-256
            alt a check failed
                O-->>B: failed with reason
            else all good
                O-->>B: rebooting
                O->>L: set the new slot and restart
                L->>M: start the new version (pending_verify)
                alt new version works
                    M-->>B: boot diag
                    B-->>M: PUBACK
                    M->>M: 30 s of uptime, confirm version
                    M-->>B: ota_status confirmed
                else crash, WDT or no confirmation within 600 s
                    L->>M: start the previous version
                    M-->>B: boot diag (old fw, ota_last_invalid)
                    B-->>M: PUBACK
                    M-->>B: ota_status rolled_back (every 30 s until PUBACK)
                end
            end
        end
    end
```

## 6. New version states (trial boot)

```mermaid
stateDiagram-v2
    state "Written to the other slot" as Written
    state "pending_verify, trial boot" as Trial
    state "valid" as Valid
    state "invalid or aborted" as Rejected
    state "Previous version running" as Old

    [*] --> Written: download and checks passed
    Written --> Trial: restart, bootloader starts the new slot
    Trial --> Valid: boot diag acknowledged and 30 s of uptime
    Trial --> Rejected: crash, WDT or no confirmation within 600 s
    Rejected --> Old: bootloader starts the previous slot, it reports rolled_back
    Valid --> [*]
    Old --> [*]
```

## 7. Message timing

Example: the device booted at 11:57:40 and the clock is set. A minute is published up to
3 s after the full minute, with `ts` = start of the minute. The aggregate covers :00–:10 and
is published with `ts` = end of the window. SC and the periodic diag run on uptime, not on
the wall clock.

```mermaid
gantt
    title Messages from 12.00 to 12.11
    dateFormat HH:mm:ss
    axisFormat %H:%M
    section Measurement
    Sample from all sensors every 3 s, about 20 per minute :active, s0, 12:00:00, 11m
    section Minutes
    Minute 12.00 :m0, 12:00:00, 60s
    Minute 12.01 :m1, after m0, 60s
    Minute 12.02 :m2, after m1, 60s
    Minute 12.03 :m3, after m2, 60s
    Minute 12.04 :m4, after m3, 60s
    Minute 12.05 :m5, after m4, 60s
    Minute 12.06 :m6, after m5, 60s
    Minute 12.07 :m7, after m6, 60s
    Minute 12.08 :m8, after m7, 60s
    Minute 12.09 :m9, after m8, 60s
    Minute 12.10 :m10, after m9, 60s
    Minute 12.00 published :milestone, p0, 12:01:03, 0s
    Minute 12.09 published :milestone, p9, 12:10:03, 0s
    section Aggregate
    Window 12.00 to 12.10 :a0, 12:00:00, 10m
    agg published, ts 12.10 :milestone, pa, 12:10:03, 0s
    section Sensor.Community
    POST :milestone, sc1, 12:00:05, 0s
    POST :milestone, sc2, 12:02:30, 0s
    POST :milestone, sc3, 12:04:55, 0s
    POST :milestone, sc4, 12:07:20, 0s
    POST :milestone, sc5, 12:09:45, 0s
    section Diagnostics
    Periodic diag, 600 s after boot :milestone, d1, 12:07:40, 0s
```

## 8. Comparison with the MicroPython firmware

### Architecture

```mermaid
flowchart TB
    subgraph PY["MicroPython: one loop, everything in turn"]
        direction TB
        P1["Wi-Fi check"] --> P2["HTTP server :8080"] --> P3["Diag and OTA commands"]
        P3 --> P4["Sensor.Community"] --> P5["Minute measurement<br/>about 40 s, blocks everything"]
        P5 --> P6["Publish to 2 brokers<br/>and buffer"] --> P1
    end
    subgraph CPP["C++: tasks run independently"]
        direction TB
        C1["sampler<br/>sample every 3 s"]
        C2["main<br/>iteration at most 200 ms"]
        C3["sc<br/>HTTPS POST"]
        C4["esp-mqtt<br/>connection and publishing"]
        C5["ota<br/>only during an update"]
        C1 -- "queue" --> C2
        C2 -- "queue" --> C3
        C2 -- "enqueue" --> C4
        C4 -- "commands" --> C2
        C2 --> C5
    end
```

### One minute

In the MicroPython firmware the loop spends about 40 s measuring (SPS30 then BME280, 10
samples each, 2 s apart). In the C++ firmware `sampler` does a read of a few milliseconds
every 3 s, and the other tasks run independently of it.

```mermaid
gantt
    title One minute of operation
    dateFormat HH:mm:ss
    axisFormat %M:%S
    section MicroPython loop
    SPS30, 10 samples 2 s apart :crit, py1, 00:00:00, 20s
    BME280, 10 samples 2 s apart :crit, py2, after py1, 20s
    Publishing, SC, HTTP, other :py3, after py2, 20s
    section C++ sampler
    Short read every 3 s, sleeps in between :active, c1, 00:00:00, 60s
    section C++ main
    Free, iteration at most 200 ms :c2, 00:00:00, 60s
    Minute published :milestone, c3, 00:00:03, 0s
    section C++ esp-mqtt and sc
    Publishing in the background :c4, 00:00:03, 5s
```

## 9. Flash partitions

The partition table can only be changed by flashing over USB, not by OTA.

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 30, "rankSpacing": 12}}}%%
flowchart LR
    subgraph S3["ESP32-S3 N16R8, 16 MB"]
        direction TB
        s0["0x000000 bootloader"]
        s1["0x008000 partition table"]
        s2["0x009000 nvs, 24 KB"]
        s3["0x00F000 otadata, 8 KB"]
        s4["0x011000 phy_init, 4 KB"]
        s5["0x020000 ota_0, 4 MB<br/>application A"]
        s6["0x420000 ota_1, 4 MB<br/>application B"]
        s7["0x820000 coredump, 64 KB"]
        s8["0x830000 storage, SPIFFS, 1 MB<br/>config.json"]
        s9["0x930000 free, about 6.8 MB"]
        s0 --- s1 --- s2 --- s3 --- s4 --- s5 --- s6 --- s7 --- s8 --- s9
    end
    subgraph E32["ESP32 devkit, 4 MB"]
        direction TB
        e0["0x001000 bootloader"]
        e1["0x008000 partition table"]
        e2["0x009000 nvs, 24 KB"]
        e3["0x00F000 otadata, 8 KB"]
        e4["0x011000 phy_init, 4 KB"]
        e5["0x020000 ota_0, 1856 KB<br/>application A"]
        e6["0x1F0000 ota_1, 1856 KB<br/>application B"]
        e7["0x3C0000 coredump, 64 KB"]
        e8["0x3D0000 storage, SPIFFS, 192 KB<br/>config.json"]
        e0 --- e1 --- e2 --- e3 --- e4 --- e5 --- e6 --- e7 --- e8
    end
    S3 ~~~ E32
```

OTA writes the new version into the slot that is not running (A or B), and `otadata`
records which slot to boot. `storage` with `config.json` is never touched by OTA, so a
valid config survives every update.
