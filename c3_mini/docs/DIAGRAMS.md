# Pengy MicroPython: Diagrams

The diagrams are written in [Mermaid](https://mermaid.js.org). GitHub renders them directly;
VS Code needs an extension (e.g. "Markdown Preview Mermaid Support"). They describe the
`develop` version `2026-11-13_01`; details are in [TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md).
Srpska verzija: [DIJAGRAMI.md](DIJAGRAMI.md).

The system overview, the C++ partitions and the comparison of the two versions are in
[`../../pengy_c/docs/DIAGRAMS.md`](../../pengy_c/docs/DIAGRAMS.md).

## Contents

1. [Startup (boot)](#1-startup-boot)
2. [Main loop](#2-main-loop)
3. [One minute over time](#3-one-minute-over-time)
4. [Publishing and buffers](#4-publishing-and-buffers)
5. [OTA update](#5-ota-update)
6. [OTA journal states](#6-ota-journal-states)
7. [SPS30 diagnostics order](#7-sps30-diagnostics-order)

## 1. Startup (boot)

```mermaid
flowchart TD
    P(["Power-on or reset"]) --> MP["MicroPython runtime"] --> BOOT["boot.py"]
    BOOT --> RC{"ota_recovery.boot_check:<br/>does an OTA journal exist?"}
    RC -- "no" --> UM
    RC -- "confirmed" --> DEL["Delete the journal"] --> UM
    RC -- "trial, boots less than 2" --> INC["WDT 120 s, boots + 1"] --> UM
    RC -- "other state or boots 2" --> RB(["Roll back .bak files and reset"])
    UM["UPDATE_MAP: copies update_*.py,<br/>outside any transaction"] --> MAIN["main.py: main()"]
    MAIN --> LED["LED blue on GPIO 48,<br/>reset_cause, RTC stage"]
    LED --> CF{"config.json valid?"}
    CF -- "no" --> AP["Setup AP PENGY-setup,<br/>180 s"] --> STUCK(["main() returns:<br/>board sits at the REPL with no WDT"])
    CF -- "yes" --> WDT["WDT 120 s"]
    WDT --> WF["Wi-Fi, waits up to 20 s"]
    WF --> SEN["Sensors"] --> MQ["MQTT slots,<br/>no connection yet"]
    MQ --> SC["SC uploader"] --> HTTP["HTTP server :8080"]
    HTTP --> MS["If there is no trial boot:<br/>mark_successful"] --> LOOP(["Main loop"])
```

## 2. Main loop

One iteration takes about 300 ms. When a minute is due, the measurement holds the loop for
about 40 s.

```mermaid
flowchart TD
    A(["Loop iteration"]) --> W["WDT feed"]
    W --> WF{"Wi-Fi up?"}
    WF -- "no, retry every 15 s" --> WR["Reconnect:<br/>up to 8 s, then DNS with no deadline"] --> H
    WF -- "yes" --> H
    H["HTTP :8080, one request,<br/>socket without timeout"] --> D["Boot diag and periodic diag"]
    D --> O["OTA slot: connect every 30 s,<br/>check_msg, OTA cycle"]
    O --> T["Trial boot:<br/>confirm or reset after 180 s"]
    T --> S["SPS30 service"]
    S --> SC["Sensor.Community every 145 s"]
    SC --> MIN{"60 s passed?"}
    MIN -- "yes" --> M["Minute measurement:<br/>about 40 s, WDT not fed"]
    M --> PUB["Publish minute to all brokers"]
    PUB --> AG{"10 minutes collected?"}
    AG -- "yes" --> AGP["Publish agg"] --> FL
    AG -- "no" --> FL
    MIN -- "no" --> FL
    FL["Flush buffers every 30 s"] --> A
```

## 3. One minute over time

Example with SPS30 + BME280 and `samples_per_min = 10`. The sensors are measured one after
the other, and the loop does nothing else meanwhile.

```mermaid
gantt
    title One minute of the MicroPython loop
    dateFormat HH:mm:ss
    axisFormat %M:%S
    section Measurement
    SPS30, 10 samples 2 s apart :crit, p1, 00:00:00, 20s
    BME280, 10 samples 2 s apart :crit, p2, after p1, 20s
    section Other
    Publish minute and agg, SC, HTTP, diag :p3, after p2, 20s
    section Watchdog
    WDT not fed during measurement :w1, 00:00:00, 40s
```

## 4. Publishing and buffers

```mermaid
flowchart TD
    P["publish_to_all: type and message"] --> BR["For each enabled broker"]
    BR --> W{"Wi-Fi up and<br/>broker not in cooldown?"}
    W -- "no" --> X["Skipped,<br/>nothing is stored"]
    W -- "yes" --> C["TCP probe, connect<br/>up to connect_retries times"]
    C --> PB{"Publish succeeded?"}
    PB -- "yes" --> OK["OK, QoS 0"]
    PB -- "no, network error" --> CD["Cooldown 15 s,<br/>30 s for the OTA slot"]
    CD --> T{"Message type"}
    T -- "minute" --> RAM["RAM buffer, at most 30,<br/>remembers the broker"]
    T -- "agg, diag" --> FILE["offline_buffer.jsonl,<br/>does not remember the broker"]
    RAM -- "flush every 30 s" --> RAM2["Resent only<br/>to its own broker"]
    FILE -- "flush every 30 s" --> FILE2["Sent to every broker in turn,<br/>primary first"]
    FILE2 -. "consequence" .-> DUP["The primary also gets messages<br/>the secondary missed: duplicates"]
```

## 5. OTA update

`develop` publishes no OTA status over MQTT. Progress is visible only in the serial log, on
the LED and in the `fw` field of diag messages. Version `.04` adds `ota_status`.

```mermaid
sequenceDiagram
    autonumber
    participant T as You or a tool
    participant B as Broker, OTA slot
    participant M as main.py
    participant G as ota_manager
    participant H as HTTP or HTTPS host
    participant R as boot.py and ota_recovery

    T->>B: cmd/ota with op and token
    B->>M: check_msg
    M->>M: token if configured, ota_enabled
    M->>G: start_update
    G->>H: GET manifest
    G->>G: check manifest, version, free space
    loop for each file
        G->>H: GET file
        G->>G: write to .ota, check size and SHA-256
    end
    G->>G: activate: journal, .bak, replace files, phase trial
    G->>M: machine.reset
    R->>R: boot_check: boots + 1, WDT 120 s
    M-->>B: diag
    alt subscribed, diag succeeded and 30 s of uptime
        M->>R: confirm, journal deleted
    else no confirmation within 180 s
        M->>M: reset
        R->>R: third boot without confirmation: roll back .bak files
    end
```

## 6. OTA journal states

The journal is `ota_transaction.json`. It is written atomically (`.tmp`, rename, `os.sync`).

```mermaid
stateDiagram-v2
    state "No journal" as NoJournal
    state "activate" as Act
    state "trial, boots 0 to 2" as Trial
    state "confirmed" as Conf
    state "rollback" as Rb

    [*] --> NoJournal
    NoJournal --> Act: activation starts
    Act --> Trial: all files replaced
    Act --> Rb: error or reset during activation
    Trial --> Trial: reset before confirmation, boots + 1
    Trial --> Conf: subscribed, diag and 30 s of uptime
    Trial --> Rb: third boot without confirmation
    Conf --> NoJournal: journal deleted
    Rb --> NoJournal: .bak files restored, reset
```

## 7. SPS30 diagnostics order

The `sps30_diag` command requires a token, a `test_id` and a `seq` greater than the
previous one. `restart`, `reset` and `clean` are allowed only after a delivered and completed
`observe` with the same `test_id`, and each only once.

```mermaid
flowchart LR
    OBS["observe<br/>always first"] -- "report delivered,<br/>outcome complete" --> R["restart<br/>STOP and 100 ms"]
    OBS -- "report delivered,<br/>outcome complete" --> CL["clean<br/>0x5607, PM paused 40 s"]
    R -- "restart report<br/>delivered" --> RS["reset<br/>0xD304"]
    X["cancel: always allowed,<br/>stops a running probe"]
```
