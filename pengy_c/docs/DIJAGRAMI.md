# Pengy: dijagrami (C++ verzija i sistem)

Dijagrami su pisani u [Mermaid](https://mermaid.js.org) formatu. GitHub ih sam iscrtava, a
VS Code traži dodatak (npr. „Markdown Preview Mermaid Support“). Opisuju kod verzije
`2026-11-26_01`; detalji su u [TEHNICKA_DOKUMENTACIJA.md](TEHNICKA_DOKUMENTACIJA.md).
Dijagrami MicroPython verzije: [`../../c3_mini/docs/DIJAGRAMI.md`](../../c3_mini/docs/DIJAGRAMI.md).
English version: [DIAGRAMS.md](DIAGRAMS.md).

## Sadržaj

1. [Sistem u celini](#1-sistem-u-celini)
2. [Taskovi i tok podataka](#2-taskovi-i-tok-podataka)
3. [Glavna petlja](#3-glavna-petlja)
4. [Pokretanje (boot)](#4-pokretanje-boot)
5. [OTA nadogradnja](#5-ota-nadogradnja)
6. [Stanja nove verzije (probni boot)](#6-stanja-nove-verzije-probni-boot)
7. [Raspored poruka u vremenu](#7-raspored-poruka-u-vremenu)
8. [Poređenje sa MicroPython verzijom](#8-poređenje-sa-micropython-verzijom)
9. [Particije flash memorije](#9-particije-flash-memorije)

## 1. Sistem u celini

Uređaj šalje podatke na HiveMQ (MQTT, TLS) i direktno na Sensor.Community. ESP32-C3 server
upisuje MQTT poruke u bazu. Komande i OTA stižu samo preko MQTT-a.

```mermaid
flowchart LR
    subgraph SEN["Senzori"]
        SPS["SPS30<br/>I2C 0x69"]
        BME["BME280<br/>I2C 0x76"]
        OPT["SEN55 / SDS011<br/>opciono"]
    end
    DEV["Pengy uređaj<br/>ESP32-S3 ili ESP32"]
    HIVE["HiveMQ Cloud<br/>MQTT, TLS 8883"]
    SRV["ESP32-C3 server"]
    DB[("Baza")]
    SC["Sensor.Community API"]
    HOST["HTTPS hosting<br/>OTA manifest i .bin"]
    OP["Ti ili alat<br/>komande i OTA"]

    SEN --> DEV
    DEV -- "minute, agg, diag,<br/>status, ota_status" --> HIVE
    HIVE -- "cmd/..." --> DEV
    HIVE --> SRV --> DB
    DEV -- "HTTPS POST na 145 s" --> SC
    DEV -- "HTTPS GET samo na OTA komandu" --> HOST
    OP -- "cmd/ota, cmd/reboot, cmd/ping" --> HIVE
```

## 2. Taskovi i tok podataka

Merenje, slanje i OTA rade u odvojenim taskovima i komuniciraju preko redova. Zato
merenje nikad ne čeka mrežu. `main` i `sampler` nadgleda task watchdog (60 s).

```mermaid
flowchart LR
    subgraph TS["Task sampler: prioritet 5, WDT"]
        S1["Čitanje svih senzora<br/>na 3 s"] --> S2["MinuteWindow<br/>PM pravilo, trim"]
    end
    Q1[["Red minutes, 4"]]
    subgraph TM["Task main: prioritet 1, WDT"]
        M1["on_minute"]
        M2["Agregat<br/>10 min po satu"]
        M3["SC prosek<br/>od poslednjeg slanja"]
        M4["Komande"]
        M5["Dijagnostika, zdravlje,<br/>probni boot, LED"]
    end
    Q2[["Red SC, 1, prepisuje se"]]
    Q3[["Red commands, 4"]]
    subgraph TC["Task sc: prioritet 3"]
        C1["HTTPS POST<br/>X-Pin 1 i 11"]
    end
    subgraph TO["Task ota: prioritet 4, samo tokom OTA"]
        O1["Manifest, preuzimanje,<br/>provere, restart"]
    end
    subgraph TE["esp-mqtt, ESP-IDF"]
        E1["TLS veza, keepalive,<br/>ponovno povezivanje"]
    end

    S2 -- "Record na granici minuta" --> Q1 --> M1
    M1 -- "minute" --> E1
    M1 --> M2 -- "agg" --> E1
    M1 --> M3 -- "na 145 s" --> Q2 --> C1
    E1 -- "cmd/..." --> Q3 --> M4
    M4 -- "ota" --> O1
    O1 -- "ota_status" --> E1
    M5 -- "diag" --> E1
```

## 3. Glavna petlja

Jedan krug traje najviše oko 200 ms. Svaki korak je jedna kratka funkcija u `main.cpp`.

```mermaid
flowchart TD
    A(["Početak kruga"]) --> B["esp_task_wdt_reset"]
    B --> C{"MQTT pokrenut?"}
    C -- "ne, prošlo 20 s i Wi-Fi radi" --> C1["mqtt_start"] --> D
    C -- "da" --> D
    D["Čeka minut iz reda,<br/>najviše 200 ms"] --> E{"Stigao minut?"}
    E -- "da" --> E1["on_minute:<br/>LED AQI, MQTT minute,<br/>agregat, SC prozor"] --> F
    E -- "ne" --> F
    F["SC na 145 s:<br/>prosek ide u task sc"] --> G["Boot diag dok ga<br/>broker ne potvrdi"]
    G --> H["Periodični diag na 600 s"] --> I["Komande:<br/>ping, reboot, ota"]
    I --> J["Probni boot:<br/>potvrda ili rollback"] --> K{"Zdravlje"}
    K -- "OTA duže od 15 min ili<br/>30 min bez potvrde brokera" --> R(["esp_restart"])
    K -- "u redu" --> L["LED"] --> A
```

## 4. Pokretanje (boot)

```mermaid
flowchart TD
    P(["Uključenje ili reset"]) --> BL{"Bootloader: nova verzija<br/>ostala nepotvrđena?"}
    BL -- "da" --> OLD["Pokreće prethodnu verziju"] --> APP
    BL -- "ne" --> APP["app_main"]
    APP --> W["Task WDT, NVS,<br/>razlog reseta, core dump"]
    W --> OT["ota_init:<br/>probni boot ili<br/>neprijavljen povratak?"]
    OT --> CF{"config.json ispravan?"}
    CF -- "ne" --> ERR["Režim greške config-a:<br/>LED brzo crveno, WDT radi,<br/>u probnom boot-u rollback posle 600 s"]
    CF -- "da" --> HW["Profil ploče, LED"]
    HW --> NET["Wi-Fi STA, SNTP"]
    NET --> TS["Redovi, task sampler,<br/>task sc ako je SC uključen"]
    TS --> LOOP["Glavna petlja"]
    LOOP --> MQ["Posle 20 s i Wi-Fi veze:<br/>MQTT, status online,<br/>pretplata na cmd/..."]
    MQ --> BD["Boot diag,<br/>čeka sat najviše 90 s"]
    BD --> ACK{"Broker potvrdio?"}
    ACK -- "ne, ponovo za 30 s" --> BD
    ACK -- "da" --> OK["Core dump obrisan;<br/>probna verzija se potvrđuje<br/>posle 30 s rada;<br/>posle povratka: rolled_back"]
```

## 5. OTA nadogradnja

```mermaid
sequenceDiagram
    autonumber
    participant T as Ti ili alat
    participant B as HiveMQ
    participant M as Task main
    participant O as Task ota
    participant H as HTTPS hosting
    participant L as Bootloader

    T->>B: cmd/ota sa op, token, request_id (bez retain-a)
    B->>M: komanda
    M->>M: provera tokena i ota_enabled
    alt nema manifest_url, probni boot u toku ili OTA već radi
        M-->>B: ota_status rejected
    else prihvaćeno
        M->>O: pokreće task
        O-->>B: accepted
        O->>H: GET manifest.json
        H-->>O: device_type, chip, version, url, size, sha256
        alt verzija nije novija
            O-->>B: up_to_date
        else nova verzija
            O-->>B: downloading
            O->>H: GET .bin u drugi OTA slot
            O->>O: provera verzije iz slike, veličine i SHA-256
            alt neka provera nije prošla
                O-->>B: failed i razlog
            else sve je u redu
                O-->>B: rebooting
                O->>L: postavlja novi slot i restartuje
                L->>M: pokreće novu verziju (pending_verify)
                alt nova verzija radi
                    M-->>B: boot diag
                    B-->>M: PUBACK
                    M->>M: 30 s rada, potvrda verzije
                    M-->>B: ota_status confirmed
                else pad, WDT ili nema potvrde za 600 s
                    L->>M: pokreće prethodnu verziju
                    M-->>B: boot diag (stari fw, ota_last_invalid)
                    B-->>M: PUBACK
                    M-->>B: ota_status rolled_back (na 30 s do PUBACK-a)
                end
            end
        end
    end
```

## 6. Stanja nove verzije (probni boot)

```mermaid
stateDiagram-v2
    state "Upisana u drugi slot" as Upisana
    state "pending_verify, probni boot" as Proba
    state "valid" as Vazeca
    state "invalid ili aborted" as Odbacena
    state "Radi prethodna verzija" as Stara

    [*] --> Upisana: preuzimanje i provere uspele
    Upisana --> Proba: restart, bootloader pokreće novi slot
    Proba --> Vazeca: boot diag potvrđen i 30 s rada
    Proba --> Odbacena: pad, WDT ili nema potvrde za 600 s
    Odbacena --> Stara: bootloader pokreće prethodni slot, ona šalje rolled_back
    Vazeca --> [*]
    Stara --> [*]
```

## 7. Raspored poruka u vremenu

Primer: uređaj je pokrenut u 11:57:40, a sat je podešen. Minut se šalje do 3 s posle pune
minute, sa `ts` = početak minuta. Agregat pokriva :00–:10 i šalje se sa `ts` = kraj prozora.
SC i periodični diag se računaju od boot-a (uptime), a ne po satu.

```mermaid
gantt
    title Raspored poruka od 12.00 do 12.11
    dateFormat HH:mm:ss
    axisFormat %H:%M
    section Merenje
    Uzorak sa svih senzora na 3 s, oko 20 po minutu :active, s0, 12:00:00, 11m
    section Minuti
    Minut 12.00 :m0, 12:00:00, 60s
    Minut 12.01 :m1, after m0, 60s
    Minut 12.02 :m2, after m1, 60s
    Minut 12.03 :m3, after m2, 60s
    Minut 12.04 :m4, after m3, 60s
    Minut 12.05 :m5, after m4, 60s
    Minut 12.06 :m6, after m5, 60s
    Minut 12.07 :m7, after m6, 60s
    Minut 12.08 :m8, after m7, 60s
    Minut 12.09 :m9, after m8, 60s
    Minut 12.10 :m10, after m9, 60s
    Poslat minut 12.00 :milestone, p0, 12:01:03, 0s
    Poslat minut 12.09 :milestone, p9, 12:10:03, 0s
    section Agregat
    Prozor 12.00 do 12.10 :a0, 12:00:00, 10m
    Poslat agg, ts 12.10 :milestone, pa, 12:10:03, 0s
    section Sensor.Community
    POST :milestone, sc1, 12:00:05, 0s
    POST :milestone, sc2, 12:02:30, 0s
    POST :milestone, sc3, 12:04:55, 0s
    POST :milestone, sc4, 12:07:20, 0s
    POST :milestone, sc5, 12:09:45, 0s
    section Dijagnostika
    Periodični diag, 600 s od boot-a :milestone, d1, 12:07:40, 0s
```

## 8. Poređenje sa MicroPython verzijom

### Arhitektura

```mermaid
flowchart TB
    subgraph PY["MicroPython: jedna petlja, sve redom"]
        direction TB
        P1["Wi-Fi provera"] --> P2["HTTP server :8080"] --> P3["Diag i OTA komande"]
        P3 --> P4["Sensor.Community"] --> P5["Merenje minuta<br/>oko 40 s, blokira sve"]
        P5 --> P6["Slanje na 2 brokera<br/>i buffer"] --> P1
    end
    subgraph CPP["C++: taskovi rade nezavisno"]
        direction TB
        C1["sampler<br/>uzorak na 3 s"]
        C2["main<br/>krug najviše 200 ms"]
        C3["sc<br/>HTTPS POST"]
        C4["esp-mqtt<br/>veza i slanje"]
        C5["ota<br/>samo tokom nadogradnje"]
        C1 -- "red" --> C2
        C2 -- "red" --> C3
        C2 -- "enqueue" --> C4
        C4 -- "komande" --> C2
        C2 --> C5
    end
```

### Jedan minut

U MicroPython verziji petlja je oko 40 s zauzeta merenjem (SPS30 pa BME280, po 10 uzoraka
na 2 s). U C++ verziji `sampler` svake 3 s radi kratko čitanje od nekoliko milisekundi, a
ostali taskovi rade nezavisno od njega.

```mermaid
gantt
    title Jedan minut rada
    dateFormat HH:mm:ss
    axisFormat %M:%S
    section MicroPython petlja
    SPS30, 10 uzoraka na 2 s :crit, py1, 00:00:00, 20s
    BME280, 10 uzoraka na 2 s :crit, py2, after py1, 20s
    Slanje, SC, HTTP, ostalo :py3, after py2, 20s
    section C++ sampler
    Kratko čitanje na 3 s, između spava :active, c1, 00:00:00, 60s
    section C++ main
    Slobodna, krug najviše 200 ms :c2, 00:00:00, 60s
    Slanje minute :milestone, c3, 00:00:03, 0s
    section C++ esp-mqtt i sc
    Slanje u pozadini :c4, 00:00:03, 5s
```

## 9. Particije flash memorije

Particiona tabela se menja samo upisom preko USB-a, ne preko OTA-a.

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 30, "rankSpacing": 12}}}%%
flowchart LR
    subgraph S3["ESP32-S3 N16R8, 16 MB"]
        direction TB
        s0["0x000000 bootloader"]
        s1["0x008000 particiona tabela"]
        s2["0x009000 nvs, 24 KB"]
        s3["0x00F000 otadata, 8 KB"]
        s4["0x011000 phy_init, 4 KB"]
        s5["0x020000 ota_0, 4 MB<br/>aplikacija A"]
        s6["0x420000 ota_1, 4 MB<br/>aplikacija B"]
        s7["0x820000 coredump, 64 KB"]
        s8["0x830000 storage, SPIFFS, 1 MB<br/>config.json"]
        s9["0x930000 slobodno, oko 6,8 MB"]
        s0 --- s1 --- s2 --- s3 --- s4 --- s5 --- s6 --- s7 --- s8 --- s9
    end
    subgraph E32["ESP32 devkit, 4 MB"]
        direction TB
        e0["0x001000 bootloader"]
        e1["0x008000 particiona tabela"]
        e2["0x009000 nvs, 24 KB"]
        e3["0x00F000 otadata, 8 KB"]
        e4["0x011000 phy_init, 4 KB"]
        e5["0x020000 ota_0, 1856 KB<br/>aplikacija A"]
        e6["0x1F0000 ota_1, 1856 KB<br/>aplikacija B"]
        e7["0x3C0000 coredump, 64 KB"]
        e8["0x3D0000 storage, SPIFFS, 192 KB<br/>config.json"]
        e0 --- e1 --- e2 --- e3 --- e4 --- e5 --- e6 --- e7 --- e8
    end
    S3 ~~~ E32
```

OTA upisuje novu verziju u slot koji trenutno ne radi (A ili B), a `otadata` pamti iz kog
slota se pokreće. `storage` sa `config.json` se ne menja OTA-om, pa ispravan config preživljava
svaku nadogradnju.
