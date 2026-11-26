# Pengy MicroPython firmware: tehnička dokumentacija

Stanje: 2026-11-26. Opisan je **`develop` checkout**, `FIRMWARE_VERSION = "2026-11-13_01"`
(`main.py:35`). English version: [TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md).
C++ verzija ima svoju dokumentaciju:
[`../../pengy_c/docs/TEHNICKA_DOKUMENTACIJA.md`](../../pengy_c/docs/TEHNICKA_DOKUMENTACIJA.md).
Dijagrami (Mermaid): [DIJAGRAMI.md](DIJAGRAMI.md).

> **Kako čitati ovaj dokument.**
> - Činjenice potiču iz čitanja koda, uz reference `fajl:linija`, i iz 109 host testova koji
>   prolaze.
> - Ponašanje na uređaju potvrđuju samo Codex dokumenti, i tamo gde se na njih oslanjam, to
>   je napisano.
> - Terenski uređaji ne rade svi verziju iz `develop`-a ([3](#3-verzije-i-gde-rade)).
> - Problemi u [odeljku 21](#21-poznati-problemi-i-rizici) nađeni su čitanjem koda. Osim
>   tamo gde piše drugačije, nisu potvrđeni na uređaju.
> - Ovaj dokument ne menja Codex dokumente i ne zamenjuje ih. Njihov spisak je u
>   [odeljku 23](#23-povezani-dokumenti).

## Sadržaj

1. [Namena](#1-namena)
2. [Sistem u celini](#2-sistem-u-celini)
3. [Verzije i gde rade](#3-verzije-i-gde-rade)
4. [Struktura projekta](#4-struktura-projekta)
5. [Pokretanje](#5-pokretanje)
6. [Glavna petlja](#6-glavna-petlja)
7. [Merenje](#7-merenje)
8. [MQTT](#8-mqtt)
9. [Sensor.Community i drugi uploaderi](#9-sensorcommunity-i-drugi-uploaderi)
10. [Komande](#10-komande)
11. [OTA nadogradnja](#11-ota-nadogradnja)
12. [SPS30 dijagnostika i snimanje sirovih okvira](#12-sps30-dijagnostika-i-snimanje-sirovih-okvira)
13. [Pouzdanost i oporavak](#13-pouzdanost-i-oporavak)
14. [Dijagnostika](#14-dijagnostika)
15. [Lokalni HTTP server i setup AP](#15-lokalni-http-server-i-setup-ap)
16. [LED](#16-led)
17. [Ploče](#17-ploče)
18. [Konfiguracija](#18-konfiguracija)
19. [Alati i isporuka](#19-alati-i-isporuka)
20. [Testovi](#20-testovi)
21. [Poznati problemi i rizici](#21-poznati-problemi-i-rizici)
22. [Mapa izvornog koda](#22-mapa-izvornog-koda)
23. [Povezani dokumenti](#23-povezani-dokumenti)

---

## 1. Namena

Pengy meri kvalitet vazduha na ESP32 mikrokontroleru: PM1, PM2.5, PM4, PM10, temperaturu,
vlažnost i pritisak. Uz SEN55 meri još i VOC i NOx indekse.

Rezultate šalje:
- na MQTT brokere: minutni podaci, agregat i dijagnostika;
- direktno na Sensor.Community.

Komande i OTA nadogradnja stižu preko MQTT-a. To je jedini daljinski kanal, jer uređaji na
kućama nisu fizički dostupni.

Ovo je firmware napisan u MicroPython-u. Paralelno postoji C++ verzija (`../pengy_c`) koja
još nije na hardveru.

## 2. Sistem u celini

```
  senzori (I2C / UART): SPS30 · SEN55 · BME280 · SDS011
            │
            ▼
  ┌──────────────────────┐  MQTT, TLS bez provere sertifikata  ┌──────────────┐    ┌───────────────────┐
  │ Pengy uređaj         │ ──────────────────────────────────▶ │ HiveMQ Cloud │ ─▶ │ ESP32-C3 „server“ │ ─▶ baza
  │ MicroPython, ESP32   │ ◀──────────── komande cmd/# ─────── │ (primarni)   │    └───────────────────┘
  │                      │ ── MQTT bez TLS-a (opciono) ──────▶ test.mosquitto.org (sekundarni)
  └──────────────────────┘
     │        │        └── HTTP :8080 u lokalnoj mreži (/status, /info, /config)
     │        └── HTTP(S) GET: manifest + .py fajlovi (OTA)
     └── HTTPS POST, prosek na 145 s ──▶ Sensor.Community
```

## 3. Verzije i gde rade

Prema Codex dokumentima (`AGENTS.md`), na dan 2026-11-26:

| Uređaj | Verzija | Napomena |
| --- | --- | --- |
| `develop` checkout | `2026-11-13_01` | verzija opisana ovde |
| Kowalski (S3 + SPS30 + BME280) | `.04` „combined“ | upisano preko USB-a 2026-11-13 |
| Lab S3 (COM12) | `.04` | rezervna ploča, SPS30 nije priključen |
| Rico (S3 + SPS30 + BME280) | `2026-11-12_07` | |
| Skipper (C3 + SEN55) | eksperimentalni `.05`–`.08` (`.mpy`) | nijedan nije potvrđen u radu |

Verzija `.04` („OTA stability“) je izvor u `deploy/ota-stability-2026-11-13/source/`, odnosno
grana `codex/ota-stability`. Od `develop`-a se razlikuje uglavnom po OTA-u i komandama
([11.7](#117-razlike-verzije-04)).

## 4. Struktura projekta

```
c3_mini/
  boot.py                 OTA recovery, pa stari UPDATE_MAP mehanizam
  main.py                 sve ostalo: start, glavna petlja, slanje, HTTP server (1454 linije)
  ota_recovery.py         transakcija OTA aktivacije, probni boot, rollback
  ota/                    ota_manager.py (preuzimanje, provere), ota_state.py
  maintenance_handler.py  MQTT komande (ota, reboot, ping, sps30_diag)
  net/mqtt_client.py      povezivanje, TLS, publish, TCP proba
  umqtt/simple.py         MQTT klijent (umqtt.simple sa lokalnim izmenama)
  offline_buffer.py       fajl buffer neposlatih poruka
  uploader/               sensor_community.py, pengy_api.py (stub), external_manager.py
  sensors/                drajveri, factory, manager, PM pravilo, SPS30 dijagnostika i snimanje
  boards/                 profili ploča (pinovi)
  pengy_diag.py           RTC zapis faze, pada i mrežne greške
  led_status.py, aqi_utils.py   LED i AQI
  setup.py, admin_setup.html    setup pristupna tačka (AP) kada nema config-a
  config.json             config uređaja (sadrži tajne; praćen u Git-u)
  tests/                  host testovi (unittest)
  tools/                  alati za isporuku, OTA, dijagnostiku
  deploy/                 paketi i bekapi (većina je u .gitignore)
  docs/                   dokumentacija
```

## 5. Pokretanje

### 5.1 `boot.py`

1. `ota_recovery.boot_check()` (`boot.py:6`) se izvršava pre bilo kog drugog importa
   ([11.5](#115-ota_recoveryboot_check-pri-boot-u)).
2. `apply_updates()` (`boot.py:40-47`) je stari **UPDATE_MAP** mehanizam:
   - ako postoje `update_sensor_community.py`, `update_pengy_api.py` ili `update_setup.py`,
     kopira ih preko odgovarajućeg modula i briše izvor;
   - nema provere hash-a, nema transakcije i nema rollback-a;
   - u `develop`-u je i dalje aktivan.

### 5.2 `main()` do glavne petlje

| # | Korak | Mesto |
| --- | --- | --- |
| 1 | import `led_status` pravi NeoPixel na GPIO 48 (fiksno) | `led_status.py:11` |
| 2 | LED „startup“ (plavo) | `main.py:862` |
| 3 | `machine.reset_cause()`, prethodna RTC faza, `last_stage_ms` | `main.py:864-879` |
| 4 | `load_config()`; ako config ne postoji ili je neispravan → **setup AP** ([15.2](#152-setup-ap)) i `return` | `main.py:111-116, 886-891` |
| 5 | LED podešavanja, vrednosti za dijagnostiku i safe mode; `reset_cause == 3` (WDT) uključuje safe mode | `main.py:893-908` |
| 6 | **uključuje se watchdog**: tek posle čitanja config-a, a pre Wi-Fi-ja | `main.py:914` |
| 7 | Wi-Fi: štednja isključena, čeka najviše 20 s, pa `wait_for_network_ready(15)` | `main.py:217-241, 922-928` |
| 8 | senzori (`create_sensors`, `SensorManager`) | `main.py:936-937` |
| 9 | MQTT „slotovi“ za `mqtt_primary` i `mqtt_secondary` (**bez povezivanja na startu**); OTA slot je prvi broker sa `allow_ota_commands` | `main.py:410-463, 941` |
| 10 | SC uploader (ako je uključen) i `ExternalManager` (bez SC) | `main.py:945-974` |
| 11 | HTTP server na portu 8080 | `main.py:977` |
| 12 | ako nema OTA probe: `ota_state.mark_successful(FIRMWARE_VERSION)`; zatim se pravi `Sps30Service` | `main.py:990-993` |

- Na startu nema NTP-a. Sat se prvi put podešava tokom prvog minutnog merenja
  (`main.py:624`).
- Config se proverava samo na „prazno ili neispravno“. Pogrešan tip vrednosti ili ključ koji
  nedostaje izaziva izuzetak. Spoljni handler ga zapisuje kao pad i radi `machine.reset()`
  (`main.py:1445-1454`).

## 6. Glavna petlja

Petlja je u `main.py:1010-1436`. Jedan krug traje oko 300 ms (pauza) plus do 100 ms
čekanja u HTTP `accept`-u. Na početku kruga se uzima `now = time.time() + 946684800`. To je
Unix epoch, jer MicroPython broji od 2000. godine. Isti `now` služi kao `ts` za poruke tog
kruga.

| # | Posao | Okidač | Šta radi | Koliko blokira |
| --- | --- | --- | --- | --- |
| 1 | Hranjenje WDT-a, faza `MAIN_LOOP_TICK` | svaki krug | | — |
| 2 | Ponovno Wi-Fi povezivanje | nema veze, na 15 s (`WIFI_COOLDOWN_S`) | `ensure_wifi_connected` | do 8 s + `wait_for_network_ready(10)` (DNS bez roka) |
| 3 | „Tvrdi“ reset Wi-Fi-ja | 5 neuspeha zaredom | STA isključi 500 ms i uključi; **nema restarta uređaja** | 0,5 s |
| 4 | LED | svaki krug | Wi-Fi greška, `tick()` | — |
| 5 | HTTP status | svaki krug | `handle_status_request` | `accept` do 0,1 s; socket klijenta **bez timeout-a** |
| 6 | Boot diag | jednom, posle `boot_quiet_s`, ponavlja se na 10 s dok ne uspe | `publish_to_all(..., "diag")` | MQTT; **ne zavisi od safe mode-a** |
| 7 | Periodični diag | na `periodic_diag_s` (600 s), ili na 30 s dok postoji zapis mrežne greške | | MQTT; preskače se u safe mode-u |
| 8 | Povezivanje OTA slota | OTA slot bez klijenta, na 30 s | `connect_mqtt` + pretplata | povezivanje |
| 9 | Prijem komandi | OTA slot ima klijenta | `check_msg()` (jedan paket po krugu) | — |
| 10 | OTA | kad je komanda primljena | `ota_manager.start_update` | **celo preuzimanje u petlji**, restart na kraju |
| 11 | Potvrda probnog boot-a | postoji OTA dnevnik | potvrda posle 30 s; `machine.reset()` posle 180 s | — |
| 12 | SPS30 servis | svaki krug | `sps30_service.tick`, slanje sirovih okvira i izveštaja | MQTT |
| 13 | Sensor.Community | interval 145 s, nije safe mode, posle boot quiet-a | prosek → POST, ponavljanje na 20 s najviše 2 puta | 0,5 s + do 2 s + HTTP |
| 14 | **Minutno merenje** | `now - last_minute_ts >= 60` | `perform_minute_sampling`, zatim slanje `minute` | **oko 40 s** za SPS30 + BME280, bez hranjenja WDT-a |
| 15 | Ponovno pravljenje senzora | `sensor_fail_threshold` (3) minuta zaredom bez pm2.5 i pm10 | `create_sensors` | — |
| 16 | Agregat | skupljeno `agg_window` (10) minuta | `calculate_aggregated`, slanje `agg` | MQTT |
| 17 | Pražnjenje buffera | na 30 s, nije safe mode | `flush_all_buffers` | MQTT |
| 18 | LED vraćanje | LED isključen | `restore()` | — |
| 19 | Izuzetak u krugu | bilo koji | zapis pada; **`machine.reset()` ako se isti pad ponovi 3 puta** | — |

- MQTT nema keepalive ni ping. Veza se otvara po potrebi, unutar slanja ([8.1](#81-klijent)).
- NTP se poziva samo iz minutnog merenja (`ensure_time_synced(3600)`). Posle prvog
  podešavanja sata se u praksi više ne ponavlja ([21](#21-poznati-problemi-i-rizici)).

## 7. Merenje

### 7.1 Okvir za senzore

- **Bazna klasa** (`sensors/base.py`) ima `get_supported_fields()` i
  `measure_one_minute(samples_count, interval_seconds, trim_extremes)`.
- **Factory** (`sensors/factory.py:27-117`):
  - uvek pravi I2C magistralu (I2C0, SDA 4, SCL 5, 100 kHz) i radi `scan()`;
  - ako je `device.sensors` zadat, pravi senzore tim redom (`sps30`, `sen55`, `bme280`,
    `sds011`);
  - nepoznato ime ili greška pri pravljenju se preskače.
- **Autodetect** se uključuje ako lista senzora ne postoji ili je prazna:
  - adresa 0x69 dodaje **i** SEN55 **i** SPS30;
  - adresa 0x76 ili 0x77 dodaje BME280 na 0x76;
  - SDS011 se nikad ne pronalazi automatski.
- **Manager** (`sensors/manager.py`) poziva senzore jedan za drugim i spaja rezultate sa
  `dict.update`. Ako dva senzora daju isti ključ, **kasniji tiho pregazi raniji**.

| Senzor | Polja |
| --- | --- |
| SPS30 | `pm1, pm2_5, pm4, pm10` |
| SEN55 | `pm1_0, pm2_5, pm4_0, pm10, temperature, humidity, voc_index, nox_index` |
| SDS011 | `pm25, pm10` |
| BME280 | `temperature, humidity, pressure` (BMP280: humidity je `None`) |

### 7.2 Minutno merenje

- Broj uzoraka je `sampling.samples_per_min`: u kodu 5, u lokalnom config-u 10.
- Razmak između uzoraka je **fiksno 2 s** (`main.py:605`).
- Senzori se mere **redom, jedan za drugim**, a svaki ceo svoj ciklus. Okvirno trajanje za
  10 uzoraka:

  | Senzor | Trajanje |
  | --- | --- |
  | SPS30 | oko 20 s (+1 s posle prvog START-a) |
  | BME280 | oko 20 s |
  | SEN55 | 25–34 s (5 s zagrevanja) |
  | SDS011 | 23–35 s (3 s zagrevanja) |

- Sa SPS30 + BME280 petlja je blokirana **oko 40 s od svakih 60 s**. WDT se hrani samo pre
  merenja, a timeout mu je 120 s.
- **Trim:** za svako polje posebno, ako ima više od 2 vrednosti, izbacuju se najmanja i
  najveća, a ostale se usrednjavaju.
- Posle merenja (`main.py:596-638`):
  1. `sanitize_pm` ([7.3](#73-pm-pravilo));
  2. AQI za LED;
  3. zadržavaju se samo podržana polja čija vrednost nije `None`;
  4. `ExternalManager.send_all`;
  5. vraća se `{device, ts, data}`.
- `ts` je vreme **pre** merenja, uzeto na početku kruga. Nije poravnat na minut.

### 7.3 PM pravilo

`sensors/pm_validation.py` važi za MQTT, agregat, SC i replay iz buffera:

> Ako je makar jedno prisutno PM polje izvan **0..1000 µg/m³**, nije broj, ili je NaN ili
> ±∞, **uklanjaju se sva PM polja** iz tog merenja. Meteo polja ostaju. 0 i 1000 su ispravne
> vrednosti. Vrednost se ne ograničava na 1000 i ne menja nulom.

Pravilo se primenjuje na više mesta:
- **SPS30 drajver**: jedan neispravan uzorak odbacuje PM **celog minuta**, još pre trima.
- **Minut** (`main.py:609`), **agregat** (`:683`) i **SC akumulacija** (`:801`).
- **SC POST**: PM se preskače, meteo se šalje.
- **MQTT granica** (`net/mqtt_client.py:211-214`).
- **Replay iz fajl buffera** (`offline_buffer.py:124-129`).

Poznati PM ključevi (aliasi): `pm1/pm1_0/pm01`, `pm25/pm2_5/pm_2_5`, `pm4/pm4_0/…`,
`pm10/pm10_0/pm_10`. Pošto se pravilo primenjuje na **spojene** podatke, jedna loša PM
vrednost sa bilo kog senzora briše PM svih senzora za taj minut.

### 7.4 Agregat

- Agregat se računa po **broju minuta**, ne po vremenu. Svaki minut ulazi u listu, pa i
  prazan minut i minut iz safe mode-a ili boot quiet-a.
- Kad lista dostigne `agg_window` (10), za svako polje se računa običan prosek preko minuta
  koji imaju to polje. Zatim se lista prazni.
- `ts` je vreme računanja, dakle kraj prozora. `minutes` je uvek `agg_window`, bez obzira na
  broj stvarno ispravnih minuta.

### 7.5 Drajveri

**SPS30** (I2C 0x69, `sensors/sps30.py`)
- START (0x0010, float format) se šalje samo ako merenje nije pokrenuto, uz `sleep(1)`.
  Nema STOP-a na kraju ciklusa.
- Čitanje:
  - 0x0300 vraća 60 B, odnosno 10 float vrednosti;
  - CRC-8 (polinom 0x31, početna vrednost 0xFF) proverava se po reči; loša reč daje `None`;
  - uzorak se prihvata samo ako su sva 4 PM ispravna.
- **U produkciji nema čekanja na Data-Ready** (0x0202).
- Druge komande se koriste samo u dijagnostici: verzija, proizvod, serijski broj, status
  registar, STOP, RESET, interval čišćenja (samo čitanje), čišćenje ventilatora (0x5607).
- Dok traje dijagnostička proba ili 40 s posle čišćenja, vraća `None`.

**SEN55** (I2C 0x69, `sensors/sen55.py`)
- Ciklus u svakom minutu:
  1. START (0x0021), pa 5 s čekanja;
  2. za svaki uzorak: Data-Ready (do 3 pokušaja na 300 ms), pa 0x03C4 i 24 B;
  3. STOP u `finally`.
- Skaliranje: PM /10, RH /100, T /200, VOC i NOx /10. Kao „nepoznato“ se filtrira samo
  0xFFFF.
- `fallback_to_last=True`: ako ciklus ne uspe, vraća **prethodni rezultat** kao novi.

**SDS011** (UART 9600 8N1, `sensors/sds011.py`)
- Okvir je `AA C0 … AB` sa checksum-om. Komanda za spavanje i rad je `AA B4 06 01 …`.
- Senzor spava i budi se za svaki minut. Zagrevanje traje `sds011_warmup_ms` (3000).
- Ostaje budan duže ako je PM ≥ 200 (300 s) ili ≥ 800 (600 s); pragovi se podešavaju.
- UART pinovi postoje samo u C3 profilu (UART1, TX 21, RX 20).

**BME280 / BMP280** (I2C 0x76, `sensors/bme280.py`)
- Chip ID 0x60 je BME280, a sve ostalo se tretira kao BMP280, bez odbijanja.
- Sledi soft reset i čitanje kalibracije. Podešavanje: `ctrl_hum` 0x01, `ctrl_meas` 0x27,
  `config` 0xA0 (standby 1000 ms).
- Kompenzacija je Bosch-ova celobrojna. Izlaz je °C, %RH i **hPa**.

## 8. MQTT

### 8.1 Klijent

| Stavka | Vrednost |
| --- | --- |
| Brokeri | `mqtt_primary` i `mqtt_secondary`, svaki samo ako je `enabled` |
| Podrazumevani host/port | `test.mosquitto.org` / 1883. Port ostaje 1883 i kad je `tls` uključen, pa mora biti zadat u config-u. |
| Client ID | `pengy_` + `hexlify(machine.unique_id())` (MAC), isti za oba brokera |
| TLS | `ssl=True`, `server_hostname` (SNI). **Sertifikat servera se ne proverava.** |
| Keepalive / LWT / sesija | keepalive 0 (isključen), nema LWT-a, `clean_session=True` |
| QoS | **0** za sve, i za slanje i za pretplatu |
| Pre povezivanja | TCP proba (DNS + connect na posebnom socket-u, najviše 2 s). Ako ne uspe, nema pokušaja. Greška `-202` izaziva prekid Wi-Fi veze. |
| Pokušaji | `connect_retries` (u kodu 2, lokalno 5), pauza `connect_backoff_ms` (500, lokalno 400) |
| Timeout | `connect(timeout=socket_timeout)` (5 s) na sirovom TCP socket-u; postavlja se ponovo pred svaki publish |
| Posle greške | broker ulazi u „cooldown“: 15 s, za OTA slot 30 s. Tada se slanje preskače. |

`umqtt/simple.py` sadrži lokalne izmene u odnosu na prvi commit:
- čuva sirovi socket (`_sock`), jer TLS stream nema `settimeout`;
- vraća timeout posle `check_msg`;
- callback dobija i `retained` (`cb(topic, msg, retained)`).

`connect(timeout=...)` je postojao od početka.

### 8.2 Topic-i

| Topic | Retain | Brokeri | Napomena |
| --- | --- | --- | --- |
| `{base}/{uid}/minute` | `retain` iz config-a | svi uključeni | lokalni config: primarni `true` |
| `{base}/{uid}/agg` | `retain` | svi | |
| `{base}/{uid}/diag` | `retain` | svi | boot i periodic |
| `{base}/{uid}/diag` | false | samo OTA slot | SPS30 dijagnostički izveštaj |
| `{base}/{uid}/sps30_raw` | false | samo OTA slot | samo za dva ugrađena UID-a ([12.2](#122-snimanje-sirovih-okvira-sps30_raw)) |
| `{base}/{uid}/cmd/#` | — | OTA slot | **pretplata**, QoS 0 |

- `{base}` je `base_topic` brokera. Podrazumevano je `pengy/rs/nis`, ali na nekim mestima
  default ne postoji, pa ključ mora biti u config-u.
- `{uid}` je `device.uid` (podrazumevano `unknown`).
- `develop` nema `status`, LWT ni `ota_status` topic. `ota_status` postoji u `.04`
  ([11.7](#117-razlike-verzije-04)).

### 8.3 Formati poruka

Vrednosti se na MQTT-u **ne zaokružuju**.

```json
{"device":"<uid>","ts":1794004633,"data":{"pm1":3.07,"pm2_5":4.6812,"pm4":5.2,"pm10":5.61,
 "temperature":21.34,"humidity":45.2,"pressure":1013.26}}
```

- **`minute`**: `{device, ts, data}`.
  - `ts` je vreme pre merenja.
  - Šalje se samo ako `data` nije prazan, posle `boot_quiet_s` i van safe mode-a.
- **`agg`**: `{device, ts, minutes, data}`.
  - `ts` je kraj prozora, a `minutes` je `agg_window`.
  - Ključ bez ijedne brojčane vrednosti postaje `null`.
- **`diag`**: polja su u [odeljku 14](#14-dijagnostika).
- Posle hladnog starta, boot diag i prvi minut imaju `ts` iz 2000. godine, jer se sat
  podešava tek tokom prvog merenja.

### 8.4 Slanje i buffer

- **Ako nema Wi-Fi-ja ili je broker u cooldown-u**, slanje se ne pokušava i **ništa se ne
  pamti** (`main.py:526-535`).
- **Ako je slanje pokušano i palo zbog mreže:**
  - `minute` ide u **RAM buffer**: zajednička lista od najviše 30 poruka, najstarija ispada,
    gubi se pri resetu;
  - ostale poruke (`agg`, `diag`) idu u **fajl buffer** `offline_buffer.jsonl` kao
    `{"type","payload"}`, **bez podatka o brokeru**. Fajl ima najviše 60 000 B; kad se pređe,
    zadržava se poslednjih 200 linija;
  - `sps30_raw` se nikad ne pamti.
- **Pražnjenje** (na 30 s, van safe mode-a):
  - fajl buffer se prazni po 5 poruka po pozivu, uz budžet 2000 ms, za svaki broker redom;
  - RAM buffer se prazni samo za svoj broker, a staje na prvoj mrežnoj grešci.
- **Posledice** (iz čitanja koda):
  - Fajl je zajednički, pa primarni broker dobija i poruke koje je propustio sekundarni.
    To su **duplikati** na primarnom, dok sekundarni tu poruku nikad ne dobije.
  - `agg` se u praksi retko pamti, jer neuspeh `minute`-a neposredno pre njega stavi broker
    u cooldown.
  - QoS 0: „uspeh“ znači samo da su bajtovi upisani u socket.

## 9. Sensor.Community i drugi uploaderi

### 9.1 Sensor.Community (`uploader/sensor_community.py`)

- **Podaci:** prosek svih minuta u intervalu, ne poslednji minut. Polja su pm1, pm2.5, pm4,
  pm10, temperatura, vlažnost i pritisak. Sabiranje traje i tokom boot quiet-a i safe
  mode-a.
- **Raspored** (`main.py:1240-1307`):
  - na `interval_seconds` (145) prosek se „zamrzne“ i pošalje;
  - neuspeh se ponavlja na `retry_interval_seconds` (20), najviše `retry_max` (2) puta, a
    onda se podaci odbacuju;
  - posle slanja, `last_sc_ts` se povećava za interval u `while` petlji dok ne stigne
    sadašnje vreme. Posle NTP skoka sa 2000. godine to je **oko 5,9 miliona iteracija** bez
    hranjenja WDT-a (procena, nije mereno).
- **Zahtev:**
  - POST na `base_url` (`https://api.sensor.community/v1/push-sensor-data/`);
  - zaglavlja: `Content-Type: application/json`, `X-Pin`, `X-Sensor` = `sensor_id`;
  - telo: `{"software_version", "sensordatavalues":[{"value_type","value": str(round(v,2))}]}`.

  | X-Pin | `value_type` |
  | --- | --- |
  | `1` (PM) | `P0` = PM1, `P2` = PM2.5, `P1` = PM10, `P4` = PM4 |
  | `11` (meteo) | `temperature`, `humidity`, `pressure` |

  - Pritisak se šalje u **hPa**. Vrednost iznad 2000 bi se podelila sa 100.
- **Rokovi:**
  - TCP proba do 2 s pre svakog POST-a;
  - zatim `requests.post(timeout=sc_socket_timeout_s)` (5 s);
  - uspeh je HTTP 200 ili 201; posle 403 nema unutrašnjeg ponavljanja.
- `send()` šalje PM i meteo. Ako oba padnu, posle 250 ms pokušava još jednom. U najgorem
  slučaju to je 12 POST-ova po intervalu.
- Kod meteo vrednosti koristi se `or`, pa se **0 °C ili 0 % tretira kao da nema vrednosti**.
- Neuspeh se upisuje kao mrežna greška (`sc_post:<pin>`) i ubrzava periodični diag na 30 s.

### 9.2 Pengy API i ExternalManager

- `ExternalManager.send_all` se poziva svakog minuta. Bez SC-a sadrži samo
  `PengyApiUploader`, i to samo ako je `external.pengy_api.enabled` (podrazumevano false).
- `PengyApiUploader` je **stub**: samo ispisuje „would send“ i ne šalje HTTP zahtev.
- `uploader/pengy_api.py.ota` je identičan `pengy_api.py`. To je ostatak starog OTA testa i
  nigde se ne koristi.

## 10. Komande

Komande stižu na `{base}/{uid}/cmd/#` preko OTA slota. Topic se ne gleda. Payload je JSON
objekat sa `op`.

| `op` | Provere | Efekat |
| --- | --- | --- |
| `ota` | `security.ota_enabled` (true). Token se proverava **samo ako je `ota_token` podešen**: prazan token znači da se prihvata svaka komanda. **Retained poruka se ne odbija.** | Postavlja zastavicu; glavna petlja pokreće OTA. URL iz komande se ignoriše. Nema odgovora na MQTT-u. |
| `reboot` | **nema tokena, nema provere retain-a** | `sleep(0.5)` i `machine.reset()` u samom callback-u |
| `ping` | — | samo ispis u logu |
| `sps30_diag` | nije retained, `ota_enabled`, tačan `ota_token` (obavezan), `test_id`, `seq` veći od prethodnog | [12.1](#121-komanda-sps30_diag) |

- Neispravan JSON ili odbijena komanda se samo ispisuju u log.
- Sa `clean_session` i QoS 0, komanda poslata dok je uređaj van mreže se gubi.
- Retained komanda se ponovo isporučuje pri svakoj pretplati. Retained `reboot` bi zato
  izazvao petlju restarta.

## 11. OTA nadogradnja

OTA menja **pojedinačne `.py` fajlove**, a ne celu sliku firmware-a.

### 11.1 Manifest

Adresa manifesta se bira ovim redom (`ota/ota_manager.py:116-146`):
1. `ota.manifest_url`;
2. `ota.beta_manifest_url` (kad je `ota.channel` = `beta`);
3. `ota.latest_manifest_url`;
4. ugrađeni GitHub raw URL.

```json
{"device_type":"pengy-wifi","firmware_version":"2026-11-13_01","base_url":"https://…/",
 "total_size":123456,
 "files":[{"path":"main.py","size":61234,"sha256":"<64 hex>","url":"main.py"}, …]}
```

| Polje | Pravilo (`ota_manager.py:24-54`) |
| --- | --- |
| `device_type` | mora biti `pengy-wifi` |
| `firmware_version` | `YYYY-MM-DD_NN` |
| `files[]` | 1–64 stavke; `main.py` je obavezan |
| `files[].path` | bezbedna relativna putanja, samo `.py`, ne sme biti zaštićen fajl, bez ponavljanja |
| `files[].size` | 1..250 000 |
| `files[].sha256` | 64 heksadecimalne cifre, mala slova |
| `files[].url` | apsolutan ili relativan u odnosu na `base_url`; `http(s)://` |
| `total_size` | zbir veličina |

`ota_manifest.json` na uređaju je samo keš poslednjeg preuzetog manifesta. Fajl istog imena
u repozitorijumu je zastareli lab test.

### 11.2 Tok

1. Komanda `ota` postavlja zastavicu, a glavna petlja zove `handle_ota_cycle` →
   `ota_manager.start_update(config, feed=wdt)`.
2. Manifest se preuzima preko `urequests.get(timeout=15)`, u delovima od 1 KB, najviše
   32 KB. Sertifikat se ne proverava.
3. Proverava se manifest. Ako je OTA transakcija u toku, nadogradnja se odbija. Ta provera
   dolazi **posle** preuzimanja manifesta.
4. **Verzija:** ako je `firmware_version <= current_version`, nadogradnja se odbija. Poređenje
   je **tekstualno** i radi samo zbog formata datuma. `unknown` je uvek starije.
5. **Prostor:** slobodno mora biti više od 2 × `total_size`.
6. **Preuzimanje:** svaki fajl ide u `<path>.ota`, u delovima od 1 KB, uz SHA-256 tokom
   preuzimanja i hranjenje WDT-a. Proveravaju se tačna veličina i hash.
7. **Aktivacija** (`ota_recovery.activate`):
   1. upisuje dnevnik `ota_transaction.json` sa `phase: "activate"`;
   2. za svaki fajl: `path → path.bak` (ako original postoji), pa `path.ota → path`;
   3. zatim `phase: "trial"`;
   4. kod greške radi `rollback()`.
8. `ota_state` prelazi u `try_update`, pa sledi `machine.reset()`.

JSON fajlovi stanja se upisuju atomski: `.tmp`, zatim rename, zatim `os.sync`.

| Fajl | Sadržaj |
| --- | --- |
| `ota_transaction.json` | `{phase: activate\|trial\|rollback\|confirmed, version, boots, files:[{path, original}], legacy?}` |
| `ota_state.json` | `{current_version, pending_version, state: idle\|download\|activate\|try_update\|error, attempt, last_error}` |

**OTA nikad ne menja:** `boot.py`, `ota_recovery.py`, `config.json`, `ota_state.json`,
`ota_manifest.json`, `ota_transaction.json`, `sps30_command.json` i `offline_buffer.jsonl`.
Dozvoljeni su samo `.py` fajlovi. Stari fajlovi se nikad ne brišu.

### 11.3 Probni boot i potvrda

- **Potvrda** (`main.py:739-750`) traži sva tri uslova:
  - OTA slot je pretplaćen;
  - diag je uspešno poslat na OTA broker;
  - prošlo je ≥ 30 s.

  Tada se izvršava `mark_successful(FIRMWARE_VERSION)` i `ota_recovery.confirm()`. PM nije
  uslov.
- **Bez potvrde posle 180 s** radi se `machine.reset()`.
- `boot_check` dozvoljava **dva probna boot-a**. Na trećem radi rollback. Padovi i WDT
  reseti se takođe računaju.

### 11.4 Rollback

`ota_recovery.py:53-74` radi sledeće:
1. vraća sve `.bak` fajlove;
2. briše fajlove koji ranije nisu postojali;
3. upisuje `ota_state.state = error` i `last_error = rolled_back`;
4. briše dnevnik i resetuje uređaj.

Na sledećem normalnom boot-u `mark_successful` briše trag rollback-a.

### 11.5 `ota_recovery.boot_check()` pri boot-u

| Stanje | Akcija |
| --- | --- |
| nema dnevnika | pokušaj da se prihvati stari probni boot (`try_update` + odgovarajući keš manifesta), inače ništa |
| `confirmed` | briše dnevnik |
| bilo koji drugi dnevnik | uključuje `machine.WDT(120000)`, da i greška pri importu dovede do reseta |
| nije `trial`, ili `boots >= 2` | rollback + reset |
| `trial` i `boots < 2` | `boots += 1` |

### 11.6 Stari mehanizmi

- **UPDATE_MAP** u `boot.py` ([5.1](#51-bootpy)) radi van transakcije.
- **`--bootstrap`** paketi (`tools/build_rico_diagnostic_release.py`) uključuju
  `ota_recovery.py` i `boot.py`, da bi se nova recovery logika uvela preko starog `.03`
  updater-a. Ta prva stara aktivacija nema zaštitu od nestanka struje.
- Stari `.03` ne obnavlja `current_version`, pa je ručno upisano `test-ota-1` blokiralo sve
  datumske verzije (`"2026…" <= "test-ota-1"`). Detalji su u Codex dokumentima.

### 11.7 Razlike verzije `.04`

| Tema | `develop` (`.01`) | `.04` |
| --- | --- | --- |
| Request ID | nema | `request_id` (≤ 48 znakova), inače `legacy-N` |
| Status na MQTT-u | nema | `{base}/{uid}/ota_status`, a u diag-u polje `ota` |
| Retained komanda | prihvata se | odbija se (`retained_command`) |
| Zauzetost | nova komanda samo ponovo postavlja zastavicu | `request_pending` |
| Probni boot u toku | provera posle preuzimanja manifesta | provera pre preuzimanja |
| Pinovan manifest | ne | opciono `manifest_url` + `manifest_sha256` po uređaju (`device == uid`) |
| `update_*.py` | ne proverava se | OTA se odbija dok takvi fajlovi postoje |
| Logovanje URL-a | URL manifesta se ispisuje | ne ispisuje se |

Statusi na `ota_status` u `.04`:
- `accepted`, `rejected` (sa razlogom), `starting`, `manifest_validated`, `downloading`;
- `activating`, `rebooting`, `not_newer`, `failed` (sa razlogom), `confirmed`.

`reboot` i `ping` su isti kao u `develop`-u.

## 12. SPS30 dijagnostika i snimanje sirovih okvira

### 12.1 Komanda `sps30_diag`

```json
{"op":"sps30_diag","action":"observe","test_id":"t1","seq":4,"token":"<ota_token>"}
```

**Prihvatanje komande** (`maintenance_handler.py:82-118`):
- poruka ne sme biti retained;
- mora važiti `ota_enabled`, a `ota_token` mora biti podešen i tačan;
- `test_id` ima 1–40 znakova;
- `seq` je ceo broj veći od prethodnog. Upisuje se atomski u `sps30_command.json` **pre**
  izvršenja, pa i odbijena akcija troši `seq`.

**Akcije:**
- `observe`;
- `restart` (STOP + 100 ms);
- `reset` (0xD304);
- `clean` (0x5607);
- `cancel`.

**Redosled:**
- `restart`, `reset` i `clean` su dozvoljeni samo posle isporučenog i završenog `observe`,
  sa istim `test_id`, i svaki samo jednom.
- `reset` traži i prethodni `restart`.
- `cancel` je uvek dozvoljen.

**Proba** (`sensors/sps30_probe.py`) radi jednu operaciju na magistrali po krugu petlje:
1. verzija → proizvod → serijski broj → interval čišćenja (samo čitanje) → status;
2. intervencija;
3. START po potrebi, pa 30 s čekanja;
4. do 10 okvira;
5. status posle.

Rok je 120 s, a za `clean` 180 s. Ishodi su `complete`, `timeout`, `cancelled` i
`command_failed`.

**Za vreme probe** produkciono PM merenje SPS30 je pauzirano. Posle `clean`, PM je
potisnut 40 s, čak i posle `cancel`.

**Izveštaj** ide na `{base}/{uid}/diag`, bez retain-a, kao
`{device, ts, fw, sensor_diagnostics: {Sps30Sensor: …}}`. Šalje se najviše 3 puta, na 30 s.
Sadrži:
- `test_id`, `phase`, `outcome`;
- `info`: firmware, serijski broj, interval čišćenja, status pre i posle (fan, laser), poslate
  komande;
- `ready`, CRC greške;
- `samples`: `raw_pm`, `pm_min`/`pm_max` i ostalo;
- `raw_all`.

Komande se šalju alatom `tools/rico_mqtt.py`. Bez `--send` alat samo prikazuje plan.

### 12.2 Snimanje sirovih okvira (`sps30_raw`)

- Snimanje je uključeno samo za **dva UID-a upisana u kodu**: Kowalski i lab ploču
  (`sensors/sps30_capture.py:8`).
- U jednom ciklusu snima najviše 16 PM redova i 3 puna primera. Prednost imaju neprihvaćeni
  okviri i okviri sa CRC greškom.
- Topic je `{base}/{uid}/sps30_raw`, samo preko OTA slota i bez retain-a. Ništa se ne
  pamti u buffer-u.
- Najviše jedan pokušaj na 60 s. Normalan ciklus se šalje najviše jednom u 600 s.
- Pre svakog čitanja dodaje Data-Ready transakciju, ali samo radi posmatranja: čitanje i
  dalje ne čeka na nju.
- Dekodiranje na računaru: `tools/decode_sps30_capture.py`.

## 13. Pouzdanost i oporavak

| Mehanizam | Okidač | Akcija |
| --- | --- | --- |
| Watchdog | `watchdog.enabled` (true), `timeout_ms` (120 000) | reset |
| Safe mode | `reset_cause == 3` (WDT) | `safe_mode_after_wdt_s` (u kodu 600, lokalno 300) ne šalje minute, agg, periodični diag, SC ni flush. Boot diag, OTA i SPS30 izveštaj i dalje rade. **Podaci se ne pamte.** |
| Ponovljen pad | isti „otisak“ izuzetka ≥ 3 puta (RTC) | `machine.reset()` |
| Senzori bez PM-a | 3 minuta bez pm2.5 i pm10 | ponovno pravljenje senzora |
| Wi-Fi | 5 neuspeha | ponovno pokretanje STA, **bez restarta uređaja** |
| OTA probni boot | nema potvrde za 180 s, ili treći boot | reset, pa rollback |
| Neispravan config | — | setup AP 180 s, zatim `main()` završava. **Ploča ostaje u REPL-u bez WDT-a.** |

**Gde se WDT ne hrani:**
- tokom merenja senzora (oko 40 s);
- tokom NTP-a;
- u `external_mgr.send_all`;
- dok se obrađuje HTTP klijent.

`reset_cause` se šalje kao broj iz `machine.reset_cause()`. U standardnom ESP32 portu kod 1
obuhvata i uključenje i brownout, a kod 3 je watchdog.

## 14. Dijagnostika

### 14.1 RTC zapis (`pengy_diag.py`)

Ceo zapis je jedan JSON u `rtc.memory()`, sa „čitaj-izmeni-upiši“ pri svakom pozivu. Sadrži:
- `stage`: `{stage, t_ms, ts}`, poslednja faza. `set_stage` se poziva desetine puta po krugu.
- `crash_last`: tip, poruka, kraj traceback-a, faza, memorija, Wi-Fi, RSSI, vreme.
  `crash_count` i `crash_key` se koriste za pravilo „isti pad 3 puta“.
- `net_last`: `{op, errno, ts}`, poslednja mrežna greška (MQTT publish, SC POST, SC TCP
  proba).

`last_stage_ms` je starost poslednje oznake pri boot-u, u rezoluciji od 1 s. **Nije**
trajanje poziva niti prethodni uptime.

### 14.2 Poruke

**`boot`** se šalje jednom posle boot-a i ponavlja na 10 s dok ne uspe. Polja:
- `device`, `ts`, `fw`, `kind: "boot"`;
- `reset_cause`, `last_stage`, `last_stage_ms`;
- `mem_free`, `mem_alloc`, `uptime_ms`;
- `wifi`, `wifi_fail_count`, `rssi`;
- `net_op`, `net_errno`;
- opciono `prev_crash`, `prev_crash_count` i `sensor_diagnostics`.

Kad boot diag uspe, brišu se zapisi o padu i mrežnoj grešci.

**`periodic`** se šalje na `periodic_diag_s` (600 s), odnosno na 30 s dok postoji zapis
mrežne greške. Polja su ista kao kod `boot`, bez polja o padu i fazi, plus
`kind: "periodic"` i `reset_cause_last`.

`wifi_fail_count` je u oba diag-a uvek 0. Diag se šalje samo kad Wi-Fi radi, a tada se
brojač nulira.

## 15. Lokalni HTTP server i setup AP

### 15.1 HTTP server (port 8080)

`0.0.0.0:8080` obrađuje jedan zahtev po krugu, sa jednim `recv(512)`. Nema autentifikacije.

| Putanja | Vraća |
| --- | --- |
| `/status` | podržana polja, ceo `config.device`, `last_sc` (uvek `null`) |
| `/info` | `fw`, uid, geo (lat, lon, altitude, ground_offset), `streams`, `ts` |
| `/config` | **ceo config, sa svim lozinkama i tokenima** |

### 15.2 Setup AP

Setup AP se pokreće samo kad config ne postoji ili je neispravan (`setup.py`).

- AP se zove `PENGY-setup`, isto za sve uređaje, a lozinka je fiksna u kodu.
- HTTP server radi na portu 80:
  - `/wifi` čuva SSID i lozinku i resetuje uređaj;
  - `/admin` je PIN forma, a zatim `admin_setup.html`.
- Posle 180 s bez zahteva AP se gasi i funkcija se završava. Posle toga se ništa ne
  pokreće ([13](#13-pouzdanost-i-oporavak)).
- Ograničenja iz čitanja koda:
  - admin forma piše stari ključ `mqtt`, a runtime čita samo `mqtt_primary` i
    `mqtt_secondary`;
  - forma prepisuje neka polja praznim vrednostima;
  - POST bez `admin_pin` preskače proveru PIN-a;
  - `%XX` kodiranje se ne dekodira;
  - `DEFAULT_CONFIG` sadrži podatke jednog stvarnog uređaja.
- `wifi_login.html` se ne koristi.

## 16. LED

- WS2812 je na **GPIO 48, fiksno** (`led_status.py:5-11`). Profil ploče se ne koristi.

| Režim | Prikaz |
| --- | --- |
| start | plavo `(0,0,80)` |
| AQI 0–5 | `(0,200,120)`, `(0,160,40)`, `(200,180,0)`, `(150,27,0)`, `(150,0,0)`, `(150,0,90)` |
| OTA u toku | crveno/plavo, 200 ms (petlja tada ne radi, pa se u praksi ne animira) |
| OTA greška | crveno/isključeno, 700 ms. **Ne briše se do restarta**, ni posle „nema nove verzije“. |
| nema Wi-Fi-ja | `(220,0,0)` treperi na 1 s |

**AQI** (`aqi_utils.py`): važi lošiji od PM2.5 i PM10 nivoa.
- Pragovi za PM2.5 su `[10, 20, 25, 50, 75]`, a za PM10 `[20, 35, 50, 100, 150]`.
- Iznad poslednjeg praga je nivo 5.

**Noćno prigušenje:**
- ključevi `led.night_*`;
- početak u 17 h i kraj u 6 h **po UTC-u**, svetlina 10 %;
- provera na 30 s;
- dok sat nije podešen (godina < 2024), LED je prigušen.

## 17. Ploče

Profil se bira preko `device.board` (`boards/selector.py`). Nepoznato ime **tiho** daje
`c3_lolin`.

| Profil | Imena | I2C | SDS011 UART | Ostalo |
| --- | --- | --- | --- | --- |
| `c3_lolin` | `c3_lolin` (i podrazumevano) | I2C0, SDA 4, SCL 5, 100 kHz | UART1, TX 21, RX 20 | |
| `esp32s3_n16r8` | `esp32s3_n16r8`, `s3_n16r8`, `esp32s3` | isto | — | `MIC_ADC = 6` (ne koristi se) |
| `esp32d` | `esp32d` | isto | — | |

## 18. Konfiguracija

Config je `config.json` u korenu fajl sistema uređaja.

**Važno:**
- fajl je praćen u Git-u i sadrži stvarne tajne;
- lokalna kopija je trenutno izmenjena;
- `tools/upload.ps1` ga prepisuje na uređaj.

Tajne vrednosti ovde nisu navedene. „Lokalno“ označava vrednost iz trenutnog lokalnog
config-a tamo gde se razlikuje od podrazumevane.

| Ključ | Podrazumevano u kodu | Napomena |
| --- | --- | --- |
| `wifi.ssid`, `wifi.password` | — | |
| `device.uid` | `unknown` | deo topic-a |
| `device.board` | `""` → `c3_lolin` | lokalno `esp32s3_n16r8` |
| `device.sensors` | prazno → autodetect | lokalno `["sps30","bme280"]` |
| `device.bme280_address` | 0x76 | |
| `device.sps30_diagnostics` | isključeno | mora biti tačno `true` |
| `device.sds011_warmup_ms` | 3000 | |
| `device.sds011_keep_awake_pm_threshold` / `_hold_s` | 200.0 / 300 | |
| `device.sds011_suspect_pm_threshold` / `_hold_s` | 800.0 / 600 | |
| `device.lat/lon/altitude/ground_offset/streams` | — | samo `/info` i `/status` |
| `device.name/description/status` | — | samo setup |
| `mqtt_primary\|secondary.enabled` | false | |
| `….host` / `.port` | `test.mosquitto.org` / 1883 | |
| `….username` / `.password` | — | |
| `….tls` | false | |
| `….connect_retries` / `.connect_backoff_ms` / `.socket_timeout` | 2 / 500 / 5 | lokalno 5 / 400 |
| `….base_topic` | `pengy/rs/nis` (ne svuda) | stavi ga uvek |
| `….retain` | false | lokalno primarni `true` |
| `….allow_ota_commands` | false | prvi takav broker je OTA slot |
| `sampling.samples_per_min` | 5 | lokalno 10 |
| `sampling.trim` | true | |
| `sampling.agg_window` | 10 | broj minuta |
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
| `recovery.safe_mode_after_wdt_s` | 600 | lokalno 300 |
| `recovery.sensor_fail_threshold` | 3 | |
| `recovery.flush_max_per_cycle` / `.flush_time_budget_ms` | 5 / 2000 | |
| `power.boot_quiet_s` | 20 | |
| `security.ota_enabled` | true | važi i za `sps30_diag` |
| `security.ota_token` | — | prazan = OTA bez tokena; `sps30_diag` ga traži |
| `security.require_secure_ota` | false | OTA slot mora imati TLS |
| `security.admin_pin` | — | samo setup |
| `ota.manifest_url`, `.channel`, `.latest_manifest_url`, `.beta_manifest_url` | `""`, `latest`, `""`, `""` | [11.1](#111-manifest) |
| `led.night_dim_enabled` | true | |
| `led.night_start_hour_utc` / `.night_end_hour_utc` | 17 / 6 | |
| `led.night_brightness_percent` | 10 | |

## 19. Alati i isporuka

### 19.1 `tools/`

Kolona „Uređaj/mreža“ pokazuje da li alat dira uređaj ili mrežu.

| Alat | Namena | Uređaj/mreža |
| --- | --- | --- |
| `upload.ps1` | mpremote kopira module i sve root `*.py/*.json/*.html`, pa resetuje | **uređaj**; prepisuje `config.json`, `ota_state.json` i `ota_manifest.json` iz repozitorijuma |
| `build_rico_diagnostic_release.py` | pravi OTA izdanje (manifest, `--bootstrap`) | lokalno |
| `publish_rico_ota.py`, `publish_kowalski_ota.py` | objavljuje izdanje na GitHub i proverava javne URL-ove | **push / mreža** |
| `rico_mqtt.py` | MQTT komande (`ota`, `sps30_diag` akcije, `watch`); bez `--send` samo plan | mreža sa `--send` |
| `kowalski_capture.py` | OTA za Kowalskog uz proveru javnog manifesta | mreža sa `--send` |
| `lab_ota_during_probe.py` | observe + OTA na lab UID-u (**bez dry-run-a**) | mreža |
| `upgrade_kowalski_usb.py` | USB nadogradnja: provera UID-a, bekap, stage, `ota_recovery.activate` | uređaj sa `--apply` |
| `kowalski_combined.py` | omotač za `.04` USB kit | uređaj / mreža |
| `kowalski_usb_preflight.py` | čita identitet i 3 SPS30 okvira, čuva config uređaja lokalno | **uređaj** |
| `test_kowalski_ota_lab.py`, `monitor_sps30_lab.py` | lab (COM12) testovi i serijski log | uređaj |
| `install_skipper.py`, `monitor_skipper.py`, `build_skipper.py`, `prepare_skipper*.py` | Skipper (C3, `.mpy`) | uređaj / lokalno |
| `decode_sps30_capture.py`, `summarize_kowalski_capture.py`, `compare_sps30_upgrade.py` | analiza na računaru | lokalno |
| `verify_sps30_target.py`, `check_*_target.py` | skripte koje se izvršavaju **na uređaju** | uređaj |
| `check_ota_scenarios.py` | stari test OTA-a; **zastareo** | lokalno |
| `commit_ota_stability_branch.py`, `prepare_sps30_local_test.py` | Git grana `.04`, lab instalacija | lokalno |

Prema `AGENTS.md`: `upload.ps1` se ne koristi za terenske uređaje. Za Kowalskog postoji
poseban USB postupak.

### 19.2 `deploy/`

Većina sadržaja je u `.gitignore` i sadrži privatne bekape.

| Folder | Sadržaj |
| --- | --- |
| `rico-2026-11-06/` | puna instalacija za Rico (MicroPython `.bin`, paket, bekapi) |
| `kowalski-2026-11-10/` | prva isporuka za Kowalskog |
| `rico-sps30-2026-11-12_05/_06/_07` | OTA izdanja (bootstrap i normalno) |
| `sps30-lab-2026-11-12/`, `sps30-clean-lab-2026-11-12/` | lab HTTP koreni i instalacije |
| `kowalski-sps30-2026-11-13_01/` | `.01` paket, OTA zip, USB kit |
| `ota-stability-2026-11-13/` | izvor `.04` i lab kandidati |
| `kowalski-combined-2026-11-13_04/` | `.04` USB paket i kit |
| `skipper-sen55-2026-11-13_05..08` | C3/SEN55 `.mpy` buildovi |

USB ZIP arhive su pravljene po listi dozvoljenih fajlova (allowlist) i ne sadrže config ni
bekap. Folder `usb-kit/` na disku ipak sadrži privatni bekap config-a.

## 20. Testovi

```powershell
cd D:\Daniel\mikrokontroleri\pengy\c3_mini
python -B -m unittest discover -s tests -v
```

Rezultat 2026-11-26: **109 testova, svi prolaze**, za oko 4 s. Ima 102 različite metode, jer
se 7 testova izvršava dvaput preko podklase. Testovi koriste simulirane socket-e i ne traže
uređaj ni mrežu.

| Fajl | Broj | Pokriva |
| --- | --- | --- |
| `test_pm_validation.py` | 15 | PM pravilo, aliasi, 0/1000, SPS30 ciklus, minute/agg/SC/MQTT/buffer |
| `test_sps30_capture.py` | 10 | granice snimanja, prioritet, rate limit, UID |
| `test_sps30_channel_mapping.py` | 3 | različiti PM kanali od kraja do kraja |
| `test_sps30_diagnostics.py` | 12 | pasivna dijagnostika ne menja rezultat |
| `test_sps30_probe.py` | 13 | dnevnik komandi, token, retain, faze probe, čišćenje |
| `test_ota_recovery.py` | 20 | dnevnik, rollback, nestanak struje, hash/veličina, potvrda |
| `test_kowalski_usb_upgrade.py` | 8 | USB alat: identitet, bekap, trial |
| `test_led_dimming.py` | 12 | noćno prigušenje |
| `test_mqtt_buffer_routing.py` | 6 | RAM buffer po brokeru |
| `test_network_timeouts.py` | 10 | MQTT/TLS/HTTP timeout-i |

**Nema testova** za:
- drajvere SEN55, SDS011 i BME280;
- autodetect;
- spajanje ključeva u manager-u;
- ponovno pravljenje senzora;
- glavnu petlju u celini.

## 21. Poznati problemi i rizici

Iz čitanja koda, 2026-11-26. Nisu potvrđeni na uređaju, osim tamo gde piše drugačije. Oznake
N1–N16 upućuju na analizu u
[CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md](CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md).

### Bezbednost

| Problem | Posledica | Mesto |
| --- | --- | --- |
| `/config` na portu 8080 bez autentifikacije | svako u lokalnoj mreži vidi Wi-Fi, MQTT nalog i OTA token (N1) | `main.py:327-329` |
| `reboot` bez tokena i bez provere retain-a | svako ko može da piše na broker restartuje uređaj; retained `reboot` pravi petlju | `maintenance_handler.py:170-173` |
| Prazan `ota_token` znači OTA bez tokena; retained `ota` se ne odbija | | `maintenance_handler.py:159-164` |
| TLS bez provere sertifikata (MQTT, OTA) | moguć lažni server | `net/mqtt_client.py:146-147` |
| Setup AP: fiksno ime i lozinka, preskakanje PIN-a | | `setup.py` |
| `config.json` sa tajnama je u Git-u | `upload.ps1` ga širi na uređaje | `tools/upload.ps1` |

### Tajming i zastoji

| Problem | Posledica | Mesto |
| --- | --- | --- |
| Minutno merenje blokira oko 40 s bez hranjenja WDT-a | petlja ne radi ništa drugo (N2) | `sensors/manager.py`, `main.py:1315` |
| HTTP klijent bez timeout-a | jedan spor klijent može da zaustavi petlju do WDT reseta (N1) | `main.py:303-356` |
| SC „nadoknađivanje“ posle NTP skoka | oko 5,9 miliona iteracija bez WDT-a (N3) | `main.py:1292-1293, 1303-1304` |
| NTP se ne ponavlja; prvi `ts` iz 2000. godine | (N4) | `main.py:191-214` |
| DNS u `wait_for_network_ready` nema rok | (N5) | `main.py:118` |
| Posle setup timeout-a `main()` se završava | ploča stoji u REPL-u bez WDT-a do isključenja (N11) | `main.py:891` |

### MQTT i podaci

| Problem | Posledica | Mesto |
| --- | --- | --- |
| Zajednički fajl buffer | duplikati na primarnom, gubitak na sekundarnom (N6) | `offline_buffer.py`, `mqtt_client.py:296-300` |
| Keepalive 0, bez LWT-a, QoS 0 | poluotvorena veza se ne primećuje (N9) | `umqtt/simple.py` |
| Pretplata na komande može da „zastari“ posle ponovnog povezivanja kroz flush | komande ne stižu do sledećeg ponovnog povezivanja (procena) | `main.py:510-514` |
| Agregat po broju minuta; `minutes` je uvek `agg_window` | posle zastoja agregat pokriva više od 10 min (N16) | `main.py:1380-1394` |
| Safe mode ne šalje i ne pamti podatke | gubitak do 10 min podataka posle WDT reseta | `main.py:1366-1409` |
| SC meteo `or` | 0 °C / 0 % se ne šalju (N14) | `uploader/sensor_community.py:216-218` |
| Jedinica pritiska za SC (hPa ili Pa) | nije potvrđena | |

### Senzori

| Problem | Posledica | Mesto |
| --- | --- | --- |
| Ponovno pravljenje senzora kad nema pm2.5 i pm10 | uređaj bez PM senzora ga radi na 3 min; minuti sa PM > 1000 (Kowalski) ga takođe pokreću i šalju ponovni START | `main.py:1335-1351` |
| SEN55 `fallback_to_last` | staro merenje se šalje kao novo (N14) | `sensors/sen55.py:179, 226-227` |
| SEN55 Stop/Start svakog minuta, 5 s zagrevanja; 0x7FFF se ne filtrira | | `sensors/sen55.py` |
| SPS30 bez Data-Ready u produkciji | moguće ponovno čitanje istog merenja | `sensors/sps30.py:199-205` |
| Autodetect na 0x69 dodaje i SEN55 i SPS30 | | `sensors/factory.py:99-107` |
| Kolizija ključeva u manager-u (kasniji pobeđuje) | | `sensors/manager.py:48` |
| SDS011: UART se ne prazni, pa se čita najstariji okvir | | `sensors/sds011.py` |

### OTA i alati

| Problem | Posledica | Mesto |
| --- | --- | --- |
| UPDATE_MAP u `boot.py` | izmene van transakcije, bez rollback-a | `boot.py:8-47` |
| Nema `ota_status` u `develop`-u | tok OTA-a se ne vidi daljinski | ispravljeno u `.04` |
| Trag rollback-a se briše na sledećem boot-u | | `main.py:990-991` |
| Bez OTA slota (nema `allow_ota_commands`) probni boot ne može da se potvrdi | uvek rollback | `main.py:739-750` |
| `watchdog.enabled=false` za vreme probnog boot-a | WDT od 120 s iz `boot.py` se ne hrani | `ota_recovery.py:128` |
| `check_ota_scenarios.py` zastareo; `publish_rico_ota.py` očekuje 12/14 fajlova, a builder pravi 13/15 | | `tools/` |

### Ostalo

- LED na GPIO 48 je fiksan, a na C3 import verovatno puca (N12).
- OTA greška ostaje na LED-u do restarta.
- `wifi_fail_count` je u diag-u uvek 0.
- Isti pad 3 puta znači odmah reset, a brojač se briše tek posle uspešnog boot diag-a.
- Codex dokumenti se mestimično ne slažu sa kodom:
  - `PENGY_CONTEXT.md` ne pominje `ota_recovery` u `boot.py`, `sps30_diag` ni `sps30_raw`;
  - `RICO_SPS30_DIAGNOSTICS_2026-11-12.md` kaže da nema čišćenja, a kod ima `clean`;
  - grana `codex/ota-stability` postoji na `origin`-u, iako dokumenti kažu da nije poslata.

## 22. Mapa izvornog koda

| Fajl | Odgovornost |
| --- | --- |
| `boot.py` | `ota_recovery.boot_check()`, UPDATE_MAP |
| `main.py` | config, Wi-Fi, NTP, MQTT slotovi, `publish_to_all`, buffer, merenje, agregat, SC raspored, OTA ciklus i probni boot, HTTP server, glavna petlja |
| `maintenance_handler.py` | komande `ota`, `reboot`, `ping`, `sps30_diag` |
| `net/mqtt_client.py` | TCP proba, povezivanje, TLS, publish, pretplata |
| `umqtt/simple.py` | MQTT protokol |
| `offline_buffer.py` | fajl buffer |
| `uploader/sensor_community.py` | SC POST |
| `uploader/pengy_api.py`, `external_manager.py`, `base.py` | stub API, upravljanje uploaderima |
| `ota/ota_manager.py` | manifest, provere, preuzimanje |
| `ota/ota_state.py` | `ota_state.json` |
| `ota_recovery.py` | transakcija, probni boot, rollback |
| `sensors/factory.py`, `manager.py`, `base.py` | pravljenje i spajanje senzora |
| `sensors/pm_validation.py` | PM pravilo |
| `sensors/sps30.py`, `sen55.py`, `sds011.py`, `bme280.py` | drajveri |
| `sensors/sps30_diag.py`, `sps30_probe.py`, `sps30_service.py`, `sps30_capture.py` | SPS30 dijagnostika i snimanje |
| `pengy_diag.py` | RTC zapis faze, pada i mrežne greške |
| `led_status.py`, `aqi_utils.py` | LED, AQI |
| `setup.py`, `admin_setup.html` | setup AP |
| `boards/*` | profili ploča |
| `urequests.py` | omotač oko `requests` |

## 23. Povezani dokumenti

| Dokument | Sadržaj |
| --- | --- |
| [`../AGENTS.md`](../AGENTS.md) | Codex: trenutno stanje uređaja, pravila rada, PM politika |
| [PENGY_CONTEXT.md](PENGY_CONTEXT.md) | Codex: pregled i mapa koda |
| [HISTORY_AND_DECISIONS.md](HISTORY_AND_DECISIONS.md) | Codex: istorija i odluke |
| [ISSUES_AND_NEXT_STEPS.md](ISSUES_AND_NEXT_STEPS.md) | Codex: problemi i sledeći koraci |
| [OTA_REVIEW.md](OTA_REVIEW.md), [OTA_STABILITY_BRANCH_2026-11-13.md](OTA_STABILITY_BRANCH_2026-11-13.md) | Codex: OTA (prvi je istorijski) |
| `RICO_*`, `KOWALSKI_*`, `SPS30_*`, `IZVESTAJ_KOWALSKI_SKIPPER_*` | Codex: isporuke, dijagnostika, čišćenje, nalazi sa terena |
| [CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md](CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md) | Claude: analiza, nalazi N1–N16, predlog prelaska na C++ |
| [`../../pengy_c/docs/`](../../pengy_c/docs/) | C++ verzija: tehnička dokumentacija i izveštaj |
