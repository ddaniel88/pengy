# Pengy MicroPython: dijagrami

Dijagrami su pisani u [Mermaid](https://mermaid.js.org) formatu. GitHub ih sam iscrtava, a
VS Code traži dodatak (npr. „Markdown Preview Mermaid Support“). Opisuju `develop` verziju
`2026-11-13_01`; detalji su u [TEHNICKA_DOKUMENTACIJA.md](TEHNICKA_DOKUMENTACIJA.md).
English version: [DIAGRAMS.md](DIAGRAMS.md).

Sistem u celini, particije C++ verzije i poređenje dve verzije nalaze se u
[`../../pengy_c/docs/DIJAGRAMI.md`](../../pengy_c/docs/DIJAGRAMI.md).

## Sadržaj

1. [Pokretanje (boot)](#1-pokretanje-boot)
2. [Glavna petlja](#2-glavna-petlja)
3. [Jedan minut u vremenu](#3-jedan-minut-u-vremenu)
4. [Slanje poruka i buffer](#4-slanje-poruka-i-buffer)
5. [OTA nadogradnja](#5-ota-nadogradnja)
6. [Stanja OTA dnevnika](#6-stanja-ota-dnevnika)
7. [Redosled SPS30 dijagnostike](#7-redosled-sps30-dijagnostike)

## 1. Pokretanje (boot)

```mermaid
flowchart TD
    P(["Uključenje ili reset"]) --> MP["MicroPython runtime"] --> BOOT["boot.py"]
    BOOT --> RC{"ota_recovery.boot_check:<br/>postoji OTA dnevnik?"}
    RC -- "ne" --> UM
    RC -- "confirmed" --> DEL["Briše dnevnik"] --> UM
    RC -- "trial, boots manji od 2" --> INC["WDT 120 s, boots + 1"] --> UM
    RC -- "drugo stanje ili boots 2" --> RB(["Rollback .bak fajlova i reset"])
    UM["UPDATE_MAP: kopira update_*.py,<br/>van transakcije"] --> MAIN["main.py: main()"]
    MAIN --> LED["LED plavo na GPIO 48,<br/>reset_cause, RTC faza"]
    LED --> CF{"config.json ispravan?"}
    CF -- "ne" --> AP["Setup AP PENGY-setup,<br/>180 s"] --> STUCK(["main() se završava:<br/>ploča stoji u REPL-u bez WDT-a"])
    CF -- "da" --> WDT["WDT 120 s"]
    WDT --> WF["Wi-Fi, čeka do 20 s"]
    WF --> SEN["Senzori"] --> MQ["MQTT slotovi,<br/>bez povezivanja"]
    MQ --> SC["SC uploader"] --> HTTP["HTTP server :8080"]
    HTTP --> MS["Ako nema probnog boot-a:<br/>mark_successful"] --> LOOP(["Glavna petlja"])
```

## 2. Glavna petlja

Jedan krug traje oko 300 ms. Kad dođe vreme za minut, merenje drži petlju oko 40 s.

```mermaid
flowchart TD
    A(["Krug petlje"]) --> W["WDT feed"]
    W --> WF{"Wi-Fi radi?"}
    WF -- "ne, pokušaj na 15 s" --> WR["Ponovno povezivanje:<br/>do 8 s, pa DNS bez roka"] --> H
    WF -- "da" --> H
    H["HTTP :8080, jedan zahtev,<br/>socket bez timeout-a"] --> D["Boot diag i periodični diag"]
    D --> O["OTA slot: povezivanje na 30 s,<br/>check_msg, OTA ciklus"]
    O --> T["Probni boot:<br/>potvrda ili reset posle 180 s"]
    T --> S["SPS30 servis"]
    S --> SC["Sensor.Community na 145 s"]
    SC --> MIN{"Prošlo 60 s?"}
    MIN -- "da" --> M["Merenje minuta:<br/>oko 40 s, bez WDT feed-a"]
    M --> PUB["Slanje minute na sve brokere"]
    PUB --> AG{"Skupljeno 10 minuta?"}
    AG -- "da" --> AGP["Slanje agg"] --> FL
    AG -- "ne" --> FL
    MIN -- "ne" --> FL
    FL["Flush buffera na 30 s"] --> A
```

## 3. Jedan minut u vremenu

Primer sa SPS30 + BME280 i `samples_per_min = 10`. Senzori se mere jedan za drugim, a za
to vreme petlja ne radi ništa drugo.

```mermaid
gantt
    title Jedan minut MicroPython petlje
    dateFormat HH:mm:ss
    axisFormat %M:%S
    section Merenje
    SPS30, 10 uzoraka na 2 s :crit, p1, 00:00:00, 20s
    BME280, 10 uzoraka na 2 s :crit, p2, after p1, 20s
    section Ostalo
    Slanje minute i agg, SC, HTTP, diag :p3, after p2, 20s
    section Watchdog
    WDT se ne hrani tokom merenja :w1, 00:00:00, 40s
```

## 4. Slanje poruka i buffer

```mermaid
flowchart TD
    P["publish_to_all: tip i poruka"] --> BR["Za svaki uključen broker"]
    BR --> W{"Wi-Fi radi i<br/>broker nije u cooldown-u?"}
    W -- "ne" --> X["Preskače se,<br/>ništa se ne pamti"]
    W -- "da" --> C["TCP proba, povezivanje<br/>do connect_retries puta"]
    C --> PB{"Publish uspeo?"}
    PB -- "da" --> OK["OK, QoS 0"]
    PB -- "ne, mrežna greška" --> CD["Cooldown 15 s,<br/>za OTA slot 30 s"]
    CD --> T{"Tip poruke"}
    T -- "minute" --> RAM["RAM buffer, najviše 30,<br/>pamti broker"]
    T -- "agg, diag" --> FILE["offline_buffer.jsonl,<br/>ne pamti broker"]
    RAM -- "flush na 30 s" --> RAM2["Ponovo šalje samo<br/>svom brokeru"]
    FILE -- "flush na 30 s" --> FILE2["Šalje svakom brokeru redom,<br/>primarni prvi"]
    FILE2 -. "posledica" .-> DUP["Primarni dobija i poruke koje je<br/>propustio sekundarni: duplikati"]
```

## 5. OTA nadogradnja

`develop` ne šalje OTA statuse na MQTT. Tok se vidi samo u serijskom logu, na LED-u i po
`fw` polju u diag porukama. Verzija `.04` dodaje `ota_status`.

```mermaid
sequenceDiagram
    autonumber
    participant T as Ti ili alat
    participant B as Broker, OTA slot
    participant M as main.py
    participant G as ota_manager
    participant H as HTTP ili HTTPS hosting
    participant R as boot.py i ota_recovery

    T->>B: cmd/ota sa op i token
    B->>M: check_msg
    M->>M: token ako je podešen, ota_enabled
    M->>G: start_update
    G->>H: GET manifest
    G->>G: provera manifesta i verzije, slobodan prostor
    loop za svaki fajl
        G->>H: GET fajl
        G->>G: upis u .ota, provera veličine i SHA-256
    end
    G->>G: activate: dnevnik, .bak, zamena fajlova, phase trial
    G->>M: machine.reset
    R->>R: boot_check: boots + 1, WDT 120 s
    M-->>B: diag
    alt pretplata, diag uspeo i 30 s rada
        M->>R: confirm, dnevnik se briše
    else nema potvrde za 180 s
        M->>M: reset
        R->>R: treći boot bez potvrde: rollback .bak fajlova
    end
```

## 6. Stanja OTA dnevnika

Dnevnik je `ota_transaction.json`. Upisuje se atomski (`.tmp`, rename, `os.sync`).

```mermaid
stateDiagram-v2
    state "Nema dnevnika" as Nema
    state "activate" as Act
    state "trial, boots 0 do 2" as Trial
    state "confirmed" as Conf
    state "rollback" as Rb

    [*] --> Nema
    Nema --> Act: aktivacija počinje
    Act --> Trial: svi fajlovi zamenjeni
    Act --> Rb: greška ili reset usred aktivacije
    Trial --> Trial: reset pre potvrde, boots + 1
    Trial --> Conf: pretplata, diag i 30 s rada
    Trial --> Rb: treći boot bez potvrde
    Conf --> Nema: dnevnik obrisan
    Rb --> Nema: .bak fajlovi vraćeni, reset
```

## 7. Redosled SPS30 dijagnostike

Komanda `sps30_diag` traži token, `test_id` i `seq` veći od prethodnog. `restart`, `reset`
i `clean` su dozvoljeni samo posle isporučenog i završenog `observe` sa istim `test_id`, i
svaki samo jednom.

```mermaid
flowchart LR
    OBS["observe<br/>uvek prvi"] -- "izveštaj isporučen,<br/>ishod complete" --> R["restart<br/>STOP i 100 ms"]
    OBS -- "izveštaj isporučen,<br/>ishod complete" --> CL["clean<br/>0x5607, PM pauza 40 s"]
    R -- "izveštaj restart-a<br/>isporučen" --> RS["reset<br/>0xD304"]
    X["cancel: uvek dozvoljen,<br/>prekida probu u toku"]
```
