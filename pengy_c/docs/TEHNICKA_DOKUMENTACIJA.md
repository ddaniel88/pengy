# Pengy — tehnička dokumentacija

Stanje: 2026-12-14, firmware `2026-12-14_05`. English version: [TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md).
Dijagrami (Mermaid): [DIJAGRAMI.md](DIJAGRAMI.md).

> **Važno o statusu.** C++ firmware (`pengy_c`) kompajlira se za obe ploče, a 37 testova
> prolazi u QEMU emulatoru. **Od 2026-12-14 radi na jednoj pravoj ploči** (Rico, ESP32-S3
> N16R8, na stolu, USB napajanje): provereni su Wi-Fi, TLS ka HiveMQ-u, SPS30, Sensor.Community,
> komande (`ping`, sve `sps30_diag` akcije), OTA, povratak posle 600 s bez potvrde i povratak
> posle pada pri startu ([README, Dnevnik provera](../README.md#dnevnik-provera)). BME280 na
> toj ploči je u kvaru, pa meteo nije proveren; ESP32 devkit, terensko napajanje i dug rad
> nisu provereni. Terenski uređaji i dalje rade MicroPython iz `c3_mini`. Gde nije drugačije
> rečeno, dokument opisuje **kod**.

## Sadržaj

1. [Namena](#1-namena)
2. [Sistem u celini](#2-sistem-u-celini)
3. [Repozitorijum](#3-repozitorijum)
4. [MicroPython firmware (c3_mini) ukratko](#4-micropython-firmware-c3_mini-ukratko)
5. [C++ firmware: arhitektura](#5-c-firmware-arhitektura)
6. [Merenje i obrada podataka](#6-merenje-i-obrada-podataka)
7. [Senzori](#7-senzori)
8. [Mreža: Wi-Fi, vreme, MQTT, Sensor.Community](#8-mreža-wi-fi-vreme-mqtt-sensorcommunity)
9. [Komande](#9-komande)
10. [OTA nadogradnja](#10-ota-nadogradnja)
11. [Pouzdanost i oporavak](#11-pouzdanost-i-oporavak)
12. [Dijagnostika](#12-dijagnostika)
13. [LED](#13-led)
14. [Konfiguracija](#14-konfiguracija)
15. [Ploče i particije](#15-ploče-i-particije)
16. [Build, upis i alati](#16-build-upis-i-alati)
17. [Testovi](#17-testovi)
18. [Razlike u odnosu na MicroPython verziju](#18-razlike-u-odnosu-na-micropython-verziju)
19. [Ograničenja i otvorena pitanja](#19-ograničenja-i-otvorena-pitanja)
20. [Mapa izvornog koda](#20-mapa-izvornog-koda)

---

## 1. Namena

Pengy je uređaj za merenje kvaliteta vazduha na ESP32 mikrokontroleru. Meri:

- čestice: PM1, PM2.5, PM4 i PM10 (µg/m³);
- temperaturu (°C), relativnu vlažnost (%) i pritisak (hPa);
- kod SEN55 još i VOC i NOx indekse.

Uređaj šalje podatke na MQTT broker i, ako je to uključeno, direktno na
[Sensor.Community](https://sensor.community). Uređaji su postavljeni na kućama i nisu fizički
dostupni, pa su MQTT i OTA nadogradnja jedini daljinski kanal. Zato su stabilnost i bezbedna
nadogradnja najvažniji zahtevi. Prednost ima stabilan rad čak i po cenu da se izgubi
povremena poruka.

## 2. Sistem u celini

```
  senzori (I2C / UART)
  SPS30 · SEN55 · BME280 · SDS011
            │
            ▼
  ┌──────────────────────┐  MQTT, TLS, 8883   ┌──────────────┐      ┌───────────────────┐
  │ Pengy uređaj         │ ─────────────────▶ │ HiveMQ Cloud │ ───▶ │ ESP32-C3 „server“ │ ──▶ baza
  │ ESP32-S3 N16R8 ili   │ ◀── komande cmd/# ─│ (broker)     │      │ upisuje poruke    │
  │ ESP32 devkit         │                    └──────────────┘      └───────────────────┘
  └──────────────────────┘
       │            │
       │            │ HTTPS GET manifest + .bin (samo na OTA komandu)
       │            ▼
       │      javni HTTPS (npr. GitHub raw)
       │
       │ HTTPS POST, prosek na 145 s
       ▼
  Sensor.Community API
```

| Deo | Uloga |
| --- | --- |
| Pengy uređaj | Meri, računa minutne proseke i 10-minutne agregate, šalje ih na MQTT i SC, prima komande i OTA. |
| HiveMQ Cloud | Primarni MQTT broker (TLS). To je jedini daljinski kanal ka uređaju. |
| ESP32-C3 „server“ | Poseban uređaj koji je pretplaćen na brokeru i upisuje poruke u bazu. Nije deo ovog firmware-a. |
| Sensor.Community | Javna mreža senzora. Uređaj šalje direktno, sa sopstvenim ID-jem. |
| HTTPS hosting | Čuva OTA manifest i `.bin` sliku. Mora biti dostupan preko HTTPS-a sa važećim sertifikatom. |

## 3. Repozitorijum

```
pengy/                    Git koren
  c3_mini/                MicroPython firmware koji danas radi na terenu
    AGENTS.md, docs/      dokumentacija koju vodi Codex agent
    docs/CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md   analiza i nalazi pre C++ verzije
  pengy_c/                C++ / ESP-IDF firmware (glavna tema ovog dokumenta)
    README.md             kratko uputstvo i dnevnik provera
    docs/                 ova dokumentacija i izveštaj
```

Ostali folderi u korenu repozitorijuma nisu obuhvaćeni ovim dokumentom.

## 4. MicroPython firmware (c3_mini) ukratko

Ovo je verzija koja danas radi na terenskim uređajima (npr. Rico, Kowalski: S3 + SPS30 +
BME280). Potpuna tehnička dokumentacija je u
[`../../c3_mini/docs/TEHNICKA_DOKUMENTACIJA.md`](../../c3_mini/docs/TEHNICKA_DOKUMENTACIJA.md).
Istoriju i stanje uređaja vode Codex dokumenti u `c3_mini` (`AGENTS.md`,
`docs/PENGY_CONTEXT.md`, `docs/HISTORY_AND_DECISIONS.md`, `docs/ISSUES_AND_NEXT_STEPS.md`).

Glavne osobine:

- **Jedna blokirajuća petlja u `main.py`** (1454 linije, verzija `2026-11-13_01`). Minutno
  merenje drži petlju oko 41 s od svakih 60 s. Za mrežne pozive se koriste `umqtt.simple`
  i HTTP sa delimičnim rokovima.
- Dva brokera: HiveMQ sa TLS-om i test.mosquitto.org. Postoje fajl i RAM buffer za poruke
  koje nisu poslate.
- OTA zamenjuje `.py` fajlove. Ima transakcioni dnevnik, probni (trial) boot i
  `ota_recovery.py` koji se pokreće pri boot-u.
- SPS30 dijagnostika preko MQTT-a (`sps30_diag`: observe, restart, reset, clean, cancel) i
  snimanje sirovih okvira.
- 109 host testova (`python -B -m unittest discover -s tests -v`).

Nalazi analize (N1–N16), na primer blokiranje, petlja posle NTP skoka, HTTP server koji
otkriva lozinke i buffer koji pravi duplikate, opisani su u
`c3_mini/docs/CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md`. [Odeljak 18](#18-razlike-u-odnosu-na-micropython-verziju)
pokazuje kako se C++ verzija od nje razlikuje.

## 5. C++ firmware: arhitektura

Platforma: **ESP-IDF 5.5.6**, C++, FreeRTOS. Ciljevi su `esp32s3` i `esp32`. Za ESP32-C3
postoji profil ploče, ali C3 nije cilj.

### 5.1 Principi

1. **Merenje nikad ne čeka mrežu.** Senzori se čitaju u posebnom tasku. Mreža radi u svojim
   taskovima (esp-mqtt, SC, OTA).
2. **Svaki mrežni poziv ima rok.** Taskovi koji bi mogli da zaglave nadgleda task watchdog.
3. **Jedan broker, TLS sa proverom sertifikata** (ugrađeni ESP-IDF CA paket).
4. **Nema trajnog buffera.** Ako u trenutku slanja nema MQTT veze, poruka se odbacuje i
   broji u `mqtt_dropped`. To je svesna odluka: jednostavnost i stabilnost su važniji od
   povremeno izgubljene poruke.
5. **Malo jasnih pravila oporavka** umesto mnogo slojeva zaštite: task watchdog, restart
   kad broker dugo ništa ne potvrdi i OTA rollback u bootloader-u.
6. **Čista logika je odvojena od ESP-IDF-a** (`main/logic/`): PM pravilo, proseci, verzije
   i AQI. Zato može da se testira bez ploče.

### 5.2 Taskovi

| Task | Fajl | Stack | Prioritet | Task WDT | Uloga |
| --- | --- | --- | --- | --- | --- |
| `main` | `main.cpp` | 8192 | 1 | da | Glavna petlja: slanje minuta, agregata i dijagnostike, SC raspored, komande, zdravlje, LED. Krug traje najviše oko 200 ms. |
| `sampler` | `sampler.cpp` | 6144 (do `2026-12-14_01`: 4096) | 5 | da | Na svakih `sample_interval_s` (3 s) čita sve senzore. Na granici minuta šalje `Record`. Izvršava i SPS30 dijagnostiku (`sps30_diag`) i pravi njen izveštaj (cJSON), zato veći stack. |
| `sc` | `sensor_community.cpp` | 8192 | 3 | ne | HTTPS POST na Sensor.Community. Čeka na red, a HTTP ima timeout. |
| `ota` | `ota_update.cpp` | 8192 | 4 | ne | Postoji samo dok traje nadogradnja. Glavna petlja ga ograničava na 15 min. |
| ESP-IDF | — | — | — | ne | esp-mqtt (veza, keepalive, ponovno povezivanje), Wi-Fi, lwIP, SNTP, esp_timer. |

Redovi (FreeRTOS queue):

| Red | Element | Dužina | Ko piše → ko čita |
| --- | --- | --- | --- |
| `minutes` | `Record` | 4 | `sampler` → `main` |
| `commands` | `CommandMsg` (512 B JSON) | 4 | esp-mqtt događaj → `main` |
| SC red | `Record` | 1 (prepisuje se) | `main` → `sc` |
| SPS30 zahtevi | `sps30_diag` akcija ili rezultat isporuke izveštaja | 4 | `main` → `sampler` |
| SPS30 izveštaji | `char*` (JSON) | 1 | `sampler` → `main` |

### 5.3 Tok podataka

```
sampler (na 3 s)
  └─ Sample ──▶ MinuteWindow ── granica minuta ──▶ Record ──▶ red "minutes"
                                                               │
main petlja ◀──────────────────────────────────────────────────┘
  ├─ MQTT  <base>/<uid>/minute
  ├─ AverageWindow (10 min, poravnato po satu) ──▶ MQTT <base>/<uid>/agg
  └─ AverageWindow (od poslednjeg SC slanja) ── na 145 s ──▶ red SC ──▶ task sc ──▶ HTTPS POST

esp-mqtt ── <base>/<uid>/cmd/# ──▶ red "commands" ──▶ main ──▶ ping / reboot / OTA task / sps30_diag → sampler
```

### 5.4 Pokretanje

1. **Bootloader.** Ako nova verzija posle OTA-a nije potvrdila da radi pre prethodnog
   reseta, bootloader pokreće prethodnu verziju ([10.5](#105-probni-boot-i-rollback)).
2. **`app_main`**:
   1. upisuje `main` task u task watchdog;
   2. inicijalizuje NVS (ako je format promenjen, NVS se briše);
   3. `diag_init`: čita razlog reseta i proverava da li postoji core dump;
   4. `ota_init`: proverava da li je ovo probni boot;
   5. `config_load`: montira SPIFFS particiju `storage` na `/cfg` i čita `/cfg/config.json`
      (najviše 16 KB). Ako to ne uspe, uređaj ulazi u **režim greške konfiguracije**
      ([11](#11-pouzdanost-i-oporavak));
   6. određuje profil ploče i pokreće LED;
   7. pokreće netif, event loop, Wi-Fi (STA) i SNTP;
   8. pravi redove, pokreće `sampler` i, ako je SC uključen, task `sc`;
   9. ulazi u glavnu petlju.
3. **MQTT** se pokreće iz glavne petlje tek kad prođe `power.boot_quiet_s` (20 s) **i** kad
   postoji Wi-Fi veza. Tako se izbegava strujni udar od Wi-Fi-ja i TLS-a odmah na startu.

### 5.5 Glavna petlja

```cpp
for (;;) {
    esp_task_wdt_reset();
    const uint32_t now = uptime_s();
    start_mqtt_when_ready(now);          // jednom: posle boot_quiet_s i Wi-Fi veze
    Record minute;
    if (xQueueReceive(minutes_, &minute, pdMS_TO_TICKS(200)) == pdTRUE) on_minute(minute);
    send_sc_if_due(now);                 // na sc_interval_s (po uptime-u)
    send_boot_diag(now);                 // dok broker ne potvrdi boot diag
    send_periodic_diag(now);             // na periodic_diag_s
    handle_commands(now);                // ping / reboot / ota / sps30_diag
    send_sps30_report(now);              // SPS30 izveštaj iz sampler-a, do 3 pokušaja
    ota_trial_tick(boot_delivered_, now);// potvrda ili rollback nove verzije
    check_wifi(now);                     // čuvar Wi-Fi-ja: novi pokušaj / gašenje-paljenje / restart
    check_health(now);                   // OTA predugo / nema MQTT potvrde -> restart
    update_led();
}
```

Svi rasporedi se računaju po **uptime-u** (`esp_timer`), a ne po satu. Zato skok sata posle
NTP sinhronizacije ne pomera rasporede. Sat (UTC) se koristi samo za `ts` u porukama, za
granice minuta i agregata i za noćno prigušenje LED-a.

## 6. Merenje i obrada podataka

### 6.1 Uzorkovanje

- `sampler` se budi preko `vTaskDelayUntil` na svakih `sampling.sample_interval_s` (3 s), pa
  u minutu ima oko 20 uzoraka.
- U svakom krugu čita po jedan uzorak sa svakog senzora i spaja ih u jedan `Sample`. Ako dva
  senzora daju isto polje, važi senzor koji je prvi u `device.sensors`.
- Senzor koji se nije pokrenuo (`begin()` nije uspeo) pokušava se ponovo na svakih 30 s.
- Posle **10 uzastopnih grešaka** čitanja ponovo se poziva `begin()` i povećava se brojač
  `restarts`.
- Rezultat čitanja može biti `Ok`, `NoData` (senzor još nema novo merenje, to nije greška)
  ili `Error`. Za svaki senzor se vode brojači `ok`, `no_data`, `errors` i `restarts`
  ([12](#12-dijagnostika)).

### 6.2 Minutni prozor (`logic/minute_window.*`)

- Minut je određen po satu: `minute = epoch / 60`, a `ts` poruke je **početak minuta**
  (npr. 12:34:00).
- Prozor se zatvara pri prvom uzorku posle granice minuta, dakle do 3 s posle pune minute.
- Minut se šalje samo ako:
  - sat je podešen (epoch > 1 700 000 000);
  - to nije **prvi, nepotpuni minut** posle podešavanja sata;
  - ima najmanje `sampling.min_samples_per_minute` (3) uzorka;
  - ima bar jedno polje.
- Dok sat nije podešen, minuti se ne šalju, a prozor se prazni kad dostigne 60 uzoraka.
- **Trimovani prosek** se računa za svako polje posebno: ako je `sampling.trim` uključen i
  ima više od 2 vrednosti, izbacuju se najmanja i najveća, a ostale se usrednjavaju.
  Primer: devet vrednosti 5 i jedna 100 daju 5 sa trimom, odnosno 14,5 bez trima.
- Po polju se čuva najviše 64 vrednosti. Višak se ignoriše bez pada.
- Nekonačna meteo vrednost (NaN, ∞) se preskače pojedinačno.

### 6.3 PM pravilo

Pravilo važi za MQTT, agregat i Sensor.Community, isto kao u MicroPython verziji:

> Ako je u minutu **makar jedna** PM vrednost (pm1, pm2_5, pm4, pm10) izvan **0..1000 µg/m³**
> ili nije konačan broj, **cela PM grupa tog minuta se izostavlja**. Vrednost se ne
> ograničava na 1000 i ne menja nulom. 0 i 1000 su ispravne vrednosti. Meteo polja istog
> minuta se šalju normalno.

Od `2026-12-14_01`: ako u nekom uzorku **PM1, PM2.5 i PM10 postoje i sva tri su strogo
manja od 1 µg/m³**, PM grupa tog minuta se izostavlja na isti način. Tačno 1 je ispravno.
Senzor bez nekog od ta tri kanala (npr. SDS011 bez PM1) nije obuhvaćen; PM1 se ne izmišlja.
Mesto provere: `MinuteWindow::add()` u `main/logic/minute_window.cpp`.

Agregat i SC prosek se računaju od poslatih minuta, pa odbačeni PM ne ulazi ni u njih.
`Record.pm_rejected` beleži da je PM odbačen i ispisuje se u serijskom logu.

### 6.4 Agregat (`agg`)

- Prozor je dug `sampling.agg_window` minuta (10) i **poravnat je po satu** (:00, :10, :20…
  UTC epoch).
- Agregat se šalje kad stigne poslednji minut prozora (`(ts + 60) % prozor == 0`). Ako taj
  minut nedostaje, agregat se šalje kad stigne prvi minut sledećeg prozora.
- Za svako polje računa se običan prosek minuta koji imaju to polje, bez trima.
- `ts` agregata je **kraj prozora**, a `count` je broj minuta u prozoru.

### 6.5 Sensor.Community prosek

- Glavna petlja na svakih `interval_seconds` (145 s, po uptime-u) uzima prosek minuta
  skupljenih od prethodnog slanja i predaje ga tasku `sc`. Ako minuta nije bilo, ne šalje
  ništa.
- Nema „nadoknađivanja“ propuštenih intervala.

## 7. Senzori

Zajednički interfejs je `Sensor` (`sensors/sensor.h`) sa metodama `name()`, `begin()` i
`read(Sample&)`.

| Senzor | Interfejs | Adresa / port | Polja |
| --- | --- | --- | --- |
| SPS30 | I2C | 0x69 | pm1, pm2_5, pm4, pm10 |
| SEN55 | I2C | 0x69 | pm1, pm2_5, pm4, pm10, temperature, humidity, voc_index, nox_index |
| BME280 / BMP280 | I2C | 0x76 (ili 0x77) | temperature, pressure, humidity (samo BME280) |
| SDS011 | UART 9600 8N1 | S3: UART1 TX17/RX18; ESP32: UART2 TX17/RX16 | pm2_5, pm10 |

SPS30 i SEN55 imaju istu I2C adresu, pa ne mogu da budu na istoj magistrali.

**I2C** (`sensors/i2c_bus.*`) koristi novi ESP-IDF master drajver: 100 kHz, timeout 100 ms
po transakciji, glitch filter 7 i uključeni interni pull-up otpornici.

### 7.1 SPS30 (`sensors/sps30.cpp`)

- `begin()` šalje *Start Measurement* (0x0010, format float 0x03 0x00) **bez RESET-a**.
  Uspehom se smatra to što senzor odgovara na *Data-Ready* (0x0202) sa ispravnim CRC-om. Tako
  se pokriva i slučaj kad je ESP32 restartovan a senzor ostao uključen i već meri, pa odbije
  ponovni Start.
- `read()`:
  1. Čita *Data-Ready*. Ako merenje nije spremno, vraća `NoData`.
  2. Čita *Measured Values* (0x0300): 60 bajtova, odnosno 10 float vrednosti. Svaka ima
     2 × (2 bajta + CRC).
  3. Proverava CRC svih reči. Kod greške vraća `Error`.
  4. Prve četiri vrednosti su masene koncentracije PM1, PM2.5, PM4 i PM10.
- Merenje radi neprekidno. Automatsko čišćenje ventilatora radi sam senzor, po svom
  podešenom intervalu.
- Od `2026-12-14_02` drajver ima i komande za dijagnostiku (`Sps30Port`): verzija
  (0xD100), product (0xD002), serijski broj (0xD033), interval automatskog čišćenja (0x8004,
  samo čitanje), status registar (0xD206, samo čitanje), stop (0x0104), reset (0xD304),
  start (0x0010) i ručno čišćenje ventilatora (0x5607). Poziva ih samo `sps30_probe` u tasku
  `sampler`, na komandu `sps30_diag` ([9.1](#91-sps30_diag-dijagnostika-i-čišćenje-sps30)).
  Pri pokretanju se i dalje ne šalje RESET, a interval automatskog čišćenja se ne menja.
- **Nije preneto iz MicroPython verzije**: automatsko snimanje sirovih okvira (`/sps30_raw`)
  i SPS30 brojači u periodičnom `diag`-u.

### 7.2 SEN55 (`sensors/sen55.cpp`)

- `begin()`: Start (0x0021) uključuje PM, RH/T, VOC i NOx. Uspeh se proverava preko
  *Data-Ready*, isto kao kod SPS30.
- `read()`:
  1. *Data-Ready* (0x0202), pa čekanje 20 ms.
  2. *Read Measured Values* (0x03C4), pa čekanje 20 ms: 24 bajta, 8 reči sa CRC-om.
  3. PM je `uint16/10`, gde 0xFFFF znači „nepoznato“.
  4. RH je `int16/100`, T je `int16/200`, a VOC i NOx su `int16/10`. 0x7FFF znači „nepoznato“.
- Merenje je neprekidno, bez Stop/Start u svakom minutu. Staro merenje se ne vraća kao novo.

### 7.3 BME280 / BMP280 (`sensors/bme280.cpp`)

- Chip ID je 0x60 za BME280 i 0x58 za BMP280. Posle toga ide soft reset (0xB6) i čitanje
  kalibracije.
- Podešavanje:
  - `ctrl_hum` = 0x01 (vlažnost ×1, samo BME280);
  - `config` = 0xA0 (standby 1000 ms, filter isključen);
  - `ctrl_meas` = 0x27 (T ×1, P ×1, normal mode).
- Kompenzacija je Bosch-ova celobrojna (32/64-bitna). Pritisak se vraća u **hPa**.
- Ako je sirova temperatura 0x80000 (još nema merenja), rezultat je `NoData`. Temperatura
  van −40..85 °C daje `Error`.
- Adresa se bira preko `device.bme280_address` (JSON broj 118 ili 119, tj. 0x76 ili 0x77).

### 7.4 SDS011 (`sensors/sds011.cpp`)

- Senzor šalje okvir `AA C0 … AB` (10 bajtova, sa checksum-om) svake sekunde.
- Kad je `device.sds011_duty` = true (podrazumevano), ciklus traje 60 s:
  - 30 s rada, a uzorci se prihvataju tek posle 15 s zagrevanja;
  - ostatak ciklusa senzor spava (komanda `AA B4 06 01 …`). Tako duže traju laser i
    ventilator.
- Kad je `sds011_duty` = false, senzor radi stalno, a uzorci se prihvataju posle 15 s od
  starta.
- Ako tokom rada nema okvira duže od 10 s, rezultat je `Error`. Isti okvir se ne koristi dva
  puta.

## 8. Mreža: Wi-Fi, vreme, MQTT, Sensor.Community

### 8.1 Wi-Fi (`wifi_link.*`)

- Režim je STA, uz skeniranje svih kanala. Kad više AP-ova ima isto ime, bira se najjači.
- Štednja energije je isključena (`WIFI_PS_NONE`), kao u MicroPython verziji.
- Posle prekida se ponovo povezuje preko `esp_timer`-a, sa pauzom 1, 2, 4… do 60 s. Pauza
  se vraća na 1 s kad uređaj dobije IP adresu. Ako drajver odbije pokušaj (`esp_wifi_connect`
  vrati grešku, pa `STA_DISCONNECTED` ne stiže), sledeći pokušaj se ipak zakazuje (od
  `2026-12-15_08`).
- **Čuvar Wi-Fi-ja** (`logic/wifi_watchdog.*`, poziva ga glavna petlja, ne radi dok traje
  OTA; od `2026-12-15_08`). Dodat posle 2026-12-15, kad je Kowalski 26 minuta bio bez
  Wi-Fi-ja bez restarta, dok ga nismo ručno restartovali:
  1. 90 s bez pokušaja i bez događaja prekida (izgubljen pokušaj) → odmah novi pokušaj;
  2. 5 neuspelih pokušaja zaredom → Wi-Fi interfejs se gasi i pali (`esp_wifi_stop` +
     `esp_wifi_start`), kao `sta.active(False/True)` u MicroPython-u posle
     `wifi_fail_count >= 5`. Pauza između pokušaja ostaje, pa mrtav ruter ne izaziva
     gašenje i paljenje svakog minuta;
  3. 10 min bez Wi-Fi-ja → restart (`restart_by: wifi_watchdog` u boot diag-u).
- Hostname se pravi od `device.uid`: mala slova, `[a-z0-9-]`, najviše 31 znak.

### 8.2 Vreme (`clock.*`)

- SNTP koristi servere `pool.ntp.org`, `time.google.com` i `time.cloudflare.com`.
  Sinhronizacija se ponavlja **na svakih sat vremena**.
- Smatra se da je sat podešen kad je epoch veći od 1 700 000 000 (novembar 2023). Pre toga
  se ne šalju minuti, a boot diag čeka sat najviše 90 s.
- Sav rad sa satom je u UTC-u.

### 8.3 MQTT (`mqtt_link.*`)

Koristi se esp-mqtt biblioteka iz ESP-IDF-a. Ona radi u svom tasku i sama se brine za
keepalive i ponovno povezivanje.

| Podešavanje | Vrednost |
| --- | --- |
| URI | `mqtts://host:port` (ili `mqtt://` ako je `tls: false`) |
| Provera sertifikata | ESP-IDF CA paket (`esp_crt_bundle_attach`) |
| Client ID | `pengy_` + MAC adresa (12 heksadecimalnih cifara), isto kao MicroPython |
| Keepalive | `mqtt_primary.keepalive_s` (60 s) |
| LWT | `<base>/<uid>/status` = `offline`, QoS 1, retained |
| Posle povezivanja | `status` = `online` (retained), pretplata na `<base>/<uid>/cmd/#` (QoS 1) |
| Ponovno povezivanje | 15 s |
| Mrežni timeout | 10 s |
| Outbox | najviše 16 KB poruka koje čekaju potvrdu |
| Slanje | QoS 1, `esp_mqtt_client_enqueue` (ne blokira pozivaoca) |

**Bez veze nema slanja.** Ako veza ne postoji u trenutku slanja, poruka se odbacuje
(`mqtt_publish` vraća −1, a `mqtt_dropped` raste). Poruke koje su već u outbox-u esp-mqtt
obrađuje po svojim pravilima: ponavlja ih dok broker ne potvrdi, ali poruku koja nije
potvrđena za 30 s briše (`OUTBOX_EXPIRED_TIMEOUT_MS`, podrazumevana vrednost ESP-IDF-a). Takva
poruka se **ne** broji u `mqtt_dropped`, nego u `mqtt_expired` (od `2026-12-17_09`:
`CONFIG_MQTT_REPORT_DELETED_MESSAGES=y` u `sdkconfig.defaults`, događaj `MQTT_EVENT_DELETED`).
Zastoj mreže duži od 30 s, bez prekida veze, zato gubi minute. Rok može da se produži u
`sdkconfig` (`CONFIG_MQTT_USE_CUSTOM_CONFIG`, `CONFIG_MQTT_OUTBOX_EXPIRED_TIMEOUT_MS`); za sada
nije menjan ([LISTA_ZADATAKA.md](LISTA_ZADATAKA.md), B8).

**Gde se poruka izgubila.** Brojači od boot-a u periodičnom `diag`-u važe kao
`mqtt_enqueued = mqtt_acked + mqtt_expired + (poruke koje još čekaju u outbox-u)`. Ako u bazi
nedostaje poruka, a `mqtt_expired` nije porastao i `mqtt_acked` raste normalno, broker ju je
primio, pa se izgubila između brokera i servera. Ako je porastao `mqtt_expired`, izgubila se
na uređaju. Brojači obuhvataju sve poruke (`minute`, `agg`, `diag`, `status`, ...), ne samo
minute.

Potvrde brokera (PUBACK) se pamte: poslednjih 16 `msg_id` i vreme poslednje potvrde. Na njima
se zasniva potvrda boot diag-a i pravilo „nema potvrde N minuta → restart“.

**Topic-i** (`<base>` = `mqtt_primary.base_topic`, `<uid>` = `device.uid`):

| Topic | Smer | Retain | Sadržaj |
| --- | --- | --- | --- |
| `<base>/<uid>/minute` | izlaz | `mqtt_primary.retain` | minutni prosek |
| `<base>/<uid>/agg` | izlaz | `mqtt_primary.retain` | 10-minutni agregat |
| `<base>/<uid>/diag` | izlaz | ne | `kind`: `boot`, `periodic`, `ping`, `sps30_diag` |
| `<base>/<uid>/ota_status` | izlaz | ne | tok OTA-a |
| `<base>/<uid>/status` | izlaz | da | `online` / `offline` (običan tekst) |
| `<base>/<uid>/cmd/...` | ulaz | **ne sme** | komande ([9](#9-komande)) |

### 8.4 Formati poruka

Vrednosti su zaokružene na 2 decimale. Polje koje nema vrednost se izostavlja. Poruka bez
ijednog polja se ne šalje.

`minute` (`ts` = početak minuta, UTC epoch u sekundama):

```json
{"device":"pengy-wifi-primer-0000","ts":1794004620,
 "data":{"pm1":3.1,"pm2_5":4.68,"pm4":5.2,"pm10":5.6,"temperature":21.3,"humidity":45.2,"pressure":1013.26}}
```

`agg` (`ts` = kraj prozora, `minutes` = dužina prozora, `count` = broj minuta sa podacima):

```json
{"device":"pengy-wifi-primer-0000","ts":1794005200,"minutes":10,"count":10,
 "data":{"pm1":3.0,"pm2_5":4.5,"pm4":5.1,"pm10":5.4,"temperature":21.1,"humidity":45.8,"pressure":1013.2}}
```

Nazivi polja su isti za sve senzore: `pm1`, `pm2_5`, `pm4`, `pm10`, `temperature`,
`humidity`, `pressure`, `voc_index`, `nox_index`.

`ota_status`:

```json
{"status":"downloading","request_id":"ota-2026-11-27-01","detail":"2026-11-27_01",
 "fw":"2026-11-26_01","chip":"esp32s3","ts":1794004620}
```

Polja `diag` poruka su opisana u [odeljku 12](#12-dijagnostika).

### 8.5 Sensor.Community (`sensor_community.*`)

- Poseban task `sc` prima prosek ([6.5](#65-sensorcommunity-prosek)) kroz red dužine 1.
  Novi prosek prepisuje stari koji još nije poslat.
- Šalju se dva HTTP POST-a na `base_url`:

  | X-Pin | Sadržaj | `value_type` |
  | --- | --- | --- |
  | `1` | PM (ako minut ima PM) | `P0` = pm1, `P2` = pm2.5, `P1` = pm10, `P4` = pm4 |
  | `11` | meteo (ako postoji) | `temperature`, `humidity`, `pressure` |

- Zaglavlja su `Content-Type: application/json`, `X-Pin` i `X-Sensor` = `sensor_id`. Telo
  izgleda ovako:
  `{"software_version":"…","sensordatavalues":[{"value_type":"P2","value":"4.68"}, …]}`.
- Pritisak se šalje u hPa. Ako je `pressure_unit` = `"Pa"`, šalje se ×100.
- Svaki POST se pokušava jednom, sa timeout-om `sc_socket_timeout_s` (5 s). Uspeh je HTTP 200
  ili 201. Rezultat ulazi u brojače `sc_ok` i `sc_fail`.
- Ako nema Wi-Fi-ja ili traje OTA, slanje se preskače i broji kao neuspeh.
- Vrednost 0 se šalje normalno (nema `or` greške iz MicroPython verzije).

## 9. Komande

Komanda je JSON objekat koji se šalje **bez retain-a** na `<base>/<uid>/cmd/<bilo šta>`, npr.
`…/cmd/ota`. Uređaj ignoriše:

- retained poruke, da se stara komanda ne bi izvršila pri svakom povezivanju;
- poruke stigle u delovima;
- poruke od 512 bajtova i veće.

| `op` | Token | Šta radi |
| --- | --- | --- |
| `ping` | ne | Odmah šalje `diag` sa `kind: "ping"`. |
| `reboot` | da | Restartuje uređaj posle 2 s. |
| `ota` | da, i `security.ota_enabled` | Pokreće OTA ([10](#10-ota-nadogradnja)). |
| `sps30_diag` | da, i `security.ota_enabled` | SPS30 dijagnostika i servisne akcije, uključujući daljinsko čišćenje ([9.1](#91-sps30_diag-dijagnostika-i-čišćenje-sps30)). Od `2026-12-14_02`. |

```json
{"op":"ota","token":"<security.ota_token>","request_id":"ota-2026-11-27-01"}
```

- Token se poredi sa `security.ota_token`. Ako token **nije podešen** (prazan), `reboot` i
  `ota` se uvek odbijaju.
- `request_id` se čisti na `[A-Za-z0-9._:-]` i najviše 40 znakova. Vraća se u `ota_status`
  porukama.
- Odbijena komanda (pogrešan token, nepoznat `op`, neispravan JSON) se samo ispisuje u
  serijskom logu. Na MQTT ide odgovor samo za odbijen OTA (`ota_status: rejected`) i za
  `sps30_diag` akciju koja nije dozvoljena u tom trenutku (`outcome: "refused"`).

### 9.1 `sps30_diag`: dijagnostika i čišćenje SPS30

Ista poruka, ista pravila i isti izveštaj kao u MicroPython verziji, pa radi i alat
`c3_mini/tools/rico_mqtt.py`. Potpun opis polja i izveštaja: [OTA_KOMANDE.md, odeljak 6](OTA_KOMANDE.md#6-komanda-sps30_diag).

```json
{"op":"sps30_diag","token":"<security.ota_token>","action":"observe","test_id":"kow-20261214","seq":1765700000}
```

| Akcija | Šta radi | Kada je dozvoljena |
| --- | --- | --- |
| `observe` | Čita verziju, product, serijski broj, interval automatskog čišćenja i status registar, pa do 10 okvira. Ne menja stanje senzora. | nijedna faza ne radi, čišćenje ne traje, nema neposlatog izveštaja; počinje novu sesiju (`test_id`) |
| `restart` | Stop → Start (30 s smirivanja) → okviri | ista sesija, `observe` izveštaj isporučen, jednom po sesiji |
| `reset` | Reset senzora → Start (30 s) → okviri | kao `restart`, plus isporučen `restart` izveštaj |
| `clean` | Ručno čišćenje ventilatora (0x5607, jednom, bez ponavljanja) → 40 s čišćenja i smirivanja → okviri | kao `restart`; senzor mora da meri, inače `command_failed` |
| `cancel` | Prekida fazu koja radi (`outcome: "cancelled"`) | ista sesija i faza radi |

Tok u kodu:

1. `commands.cpp` proverava token, `ota_enabled`, akciju, `test_id` (1–40) i `seq`
   (0 < seq < 2147483647).
2. `main.cpp` proverava da je SPS30 u `device.sensors` i da je red slobodan, pa `seq` mora
   biti **strogo veći** od poslednjeg u NVS-u (`pengy_sps30`/`seq`). Novi `seq` se upiše
   **pre** prosleđivanja, pa se posle restarta komanda nikad ne ponavlja. Ako NVS nije
   dostupan, komanda se odbija.
3. `sampler` prima zahtev kroz red i pokreće `Sps30Probe` (`sps30_probe.cpp`). Proba
   napreduje jedan korak po ciklusu sampler-a (3 s), sa rokom od 120 s (`clean`: 180 s).
4. Dok faza radi i još 40 s posle komande čišćenja, sampler ne čita SPS30 za minut. PM tog
   minuta izostaje, a meteo se šalje normalno. Nula ili stara vrednost se nikad ne upisuju.
5. Izveštaj (`{"device","ts","fw","kind":"sps30_diag","sensor_diagnostics":{"Sps30Sensor":{…}}}`)
   šalje glavna petlja na `diag`. Isporučen je tek kad ga broker potvrdi (PUBACK). Ako ne
   stigne potvrda, slanje se ponavlja na 30 s, najviše 3 puta.
6. Okviri koje PM pravilo odbije (van 0..1000, NaN, PM1/PM2.5/PM10 sva tri < 1) ostaju u
   `raw_pm` i `raw_all`, sa `accepted: false`. `result` postoji samo ako nijedan okvir faze
   nije odbijen.
7. Posle `restart`/`reset` proba sama pokreće merenje. Ako to ne uspe, sampler pokušava
   ponovo posle najviše 30 s.

## 10. OTA nadogradnja

### 10.1 Princip

OTA zamenjuje **celu sliku firmware-a**. Koriste se dva slota (A/B, `ota_0` / `ota_1`):
- nova slika se upisuje u slot koji trenutno ne radi;
- tek posle svih provera taj slot se postavlja za sledeći boot;
- nova verzija je posle restarta „na probi“;
- bootloader vraća staru verziju ako nova ne potvrdi da radi.

### 10.2 Manifest

Uređaj čita manifest sa `ota.manifest_url`. Oznaka `{chip}` u URL-u se menja sa `esp32s3`
ili `esp32`, pa isti config radi za obe vrste ploča.

```json
{"device_type":"pengy-c","chip":"esp32s3","version":"2026-11-27_01",
 "url":"https://…/esp32s3/pengy_c-esp32s3-2026-11-27_01.bin",
 "size":1075024,"sha256":"<64 heksadecimalne cifre, mala slova>"}
```

### 10.3 Tok

1. Komanda `ota` sa ispravnim tokenom.
2. Odbija se odmah (`rejected`) ako:
   - nema `manifest_url` (`no_manifest_url`);
   - traje probni boot (`trial_pending`);
   - OTA već radi (`busy`);
   - task ne može da se napravi (`no_memory`).
3. Task `ota` šalje `accepted`.
4. Preuzima manifest preko HTTPS-a: provera sertifikata, timeout 15 s, najviše 4 KB.
5. Proverava manifest:
   - `device_type` = `pengy-c`;
   - `chip` = čip uređaja;
   - `version` je oblika `YYYY-MM-DD_NN`;
   - `url` počinje sa `https://`;
   - `size` > 0;
   - `sha256` ima 64 heksadecimalne cifre.
6. Ako verzija **nije novija** od trenutne, šalje `up_to_date` i staje. Novija znači veća po
   leksikografskom poređenju. Neispravna trenutna verzija se smatra starijom.
7. Šalje `downloading`. Tek kad je slika preuzeta i proverena (neposredno pre koraka 10), `request_id` i nova
   verzija se upisuju u NVS, da bi se prijavili posle restarta (`confirmed` ili `rolled_back`).
8. `esp_https_ota` preuzima sliku u drugi slot. Pre preuzimanja provere se:
   - **verzija upisana u samoj slici** (`esp_app_desc`) mora biti jednaka verziji iz
     manifesta;
   - veličina ne sme da pređe slot.
9. Posle preuzimanja provere se:
   - da su svi podaci primljeni;
   - **tačna veličina**;
   - **SHA-256** upisanih bajtova u particiji;
   - ispravnost slike (`esp_https_ota_finish`).
10. Šalje `rebooting`, čeka 3 s da poruka stigne do brokera i restartuje uređaj.
11. Posle boot-a sledi probni boot ([10.5](#105-probni-boot-i-rollback)), a zatim `confirmed`
    sa istim `request_id`.

### 10.4 Statusi i razlozi grešaka

| `status` | Značenje |
| --- | --- |
| `accepted` | OTA task je pokrenut. |
| `up_to_date` | Verzija u manifestu nije novija (`detail` = verzija iz manifesta). |
| `downloading` | Preuzimanje je počelo (`detail` = nova verzija). |
| `rebooting` | Slika je proverena i postavljena za boot. |
| `confirmed` | Nova verzija je posle restarta potvrdila da radi. |
| `rolled_back` | Posle restarta radi prethodna verzija jer se nova nije potvrdila (`detail` = odbijena verzija, `fw` = stara). Od `2026-12-14_05`. |
| `rejected` | `detail`: `no_manifest_url`, `trial_pending`, `busy`, `no_memory`. |
| `failed` | `detail` je razlog iz donje liste. |

Razlozi za `failed`:

- `http_init`, `manifest_connect`, `manifest_http_<kod>`, `manifest_too_large`,
  `manifest_read`, `manifest_json`;
- `manifest_device_type`, `manifest_chip`, `manifest_version`, `manifest_url`,
  `manifest_size`, `manifest_sha256`;
- `no_ota_partition`, `image_too_large`, `download_begin`, `image_version_mismatch`,
  `download_incomplete`, `size_mismatch`, `sha256_mismatch`, `image_invalid`.

Posle neuspeha uređaj nastavlja rad na trenutnoj verziji, bez restarta.

### 10.5 Probni boot i rollback

Uključeno je `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`. Nova verzija se pokreće u stanju
`pending_verify`.

- **Potvrda.** Nova verzija se potvrđuje (`esp_ota_mark_app_valid_cancel_rollback`) kad:
  - broker potvrdi (PUBACK) njenu **boot diag** poruku;
  - i prođe najmanje **30 s** rada.

  Tada se šalje `ota_status: confirmed`. Potvrda boot diag-a znači da rade Wi-Fi, TLS, MQTT
  i glavna petlja.
- **Automatski povratak** na prethodnu verziju dešava se:
  - ako se nova verzija sruši, zaglavi (task WDT) ili restartuje **pre potvrde**: tada
    bootloader pri sledećem boot-u pokreće staru;
  - ako potvrda ne stigne za **600 s**: tada firmware sam poziva
    `esp_ota_mark_app_invalid_rollback_and_reboot`;
  - ako nova verzija nema ispravan config: režim greške konfiguracije nikad ne potvrđuje
    verziju.
- Dok traje probni boot, nova OTA komanda se odbija (`trial_pending`).
- **Prijava povratka** (od `2026-12-14_05`): zapis u NVS-u (`ota_req` = `request_id`,
  `ota_ver` = nova verzija) upisuje se neposredno pre restarta u novu sliku i briše kad se
  ona potvrdi. Boot koji nije probni, a nađe taj zapis, znači da se nova slika nikad nije
  potvrdila. Tada se, kad broker potvrdi boot diag, šalje `ota_status: rolled_back`
  (`detail` = odbijena verzija), ponavlja na 30 s do PUBACK-a, i tek tada briše zapis.
  Prijavu šalje verzija na koju se uređaj vratio, pa je nema ako je ona starija od `_05`.
- Stanje se vidi u boot diag-u (`ota_state`, `partition`, `ota_last_invalid`).

### 10.6 Izdavanje nove verzije

1. Povećaj `PROJECT_VER` u `CMakeLists.txt` (format `YYYY-MM-DD_NN`).
2. `.\tools\build.ps1 -Target esp32s3` (i/ili `esp32`).
3. `python tools\make_release.py build-esp32s3 --base-url https://…/pengy_c/releases`.
   Skripta čita čip i verziju **iz same slike** i pravi
   `releases/<chip>/pengy_c-<chip>-<verzija>.bin` i `releases/<chip>/manifest.json` sa
   veličinom i SHA-256.
4. Sačuvaj `build-<target>/pengy_c.elf` van Git-a: backtrace iz boot diag-a se dekodira samo
   `.elf`-om iste verzije.
5. Commit manifesta i `.bin`-a (root `.gitignore` ignoriše `*.bin`, pa `git add -f`) i push
   na `develop`. Izdanja se čitaju sa
   `https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/develop/pengy_c/releases`;
   repozitorijum mora biti javan, a GitHub kešira fajlove do 5 min.
6. `python tools\ota_send.py` (bez slanja) proveri da su javni manifest i `.bin` isti kao
   lokalni; `python tools\ota_send.py --send` pošalje OTA komandu bez retain-a i prati
   `ota_status` do konačnog odgovora.

Ceo postupak, za početnike, sa greškama i testom povratka: [UPUTSTVO_OTA.md](UPUTSTVO_OTA.md).

## 11. Pouzdanost i oporavak

| Mehanizam | Okidač | Akcija |
| --- | --- | --- |
| Task watchdog | `main` ili `sampler` se ne javi 60 s | panic → core dump u flash → restart |
| Nema MQTT potvrde | Nijedan PUBACK `recovery.no_publish_reboot_min` minuta (30), računato od boot-a ako ga još nije bilo | `esp_restart()` |
| OTA predugo | Task `ota` radi duže od 15 min | `esp_restart()`. Stara verzija ostaje jer nova nije postavljena za boot. |
| OTA probni boot | Pad, zastoj ili nema potvrde za 600 s | povratak na prethodnu verziju |
| Senzor ne odgovara | 10 uzastopnih grešaka | ponovni `begin()` (bez RESET-a SPS30) |
| Senzor nije pokrenut | `begin()` neuspešan | novi pokušaj na 30 s |
| Wi-Fi prekid | `STA_DISCONNECTED` | ponovno povezivanje, pauza 1→60 s |
| Wi-Fi se ne vraća | 90 s bez pokušaja / 5 neuspelih pokušaja / 10 min bez Wi-Fi-ja | novi pokušaj / gašenje i paljenje interfejsa / restart (`wifi_watchdog`), vidi [8.1](#81-wi-fi-wifi_link) |
| MQTT prekid | esp-mqtt | ponovno povezivanje na 15 s |
| Neispravan config | nema fajla, neispravan JSON, nedostaje obavezno polje | **režim greške konfiguracije**: LED brzo trepće crveno, ništa se ne šalje, WDT se hrani, a u probnom boot-u sledi rollback posle 600 s |

Pravilo „nema MQTT potvrde“ pokriva i dug prekid Wi-Fi-ja i zaglavljenu MQTT sesiju. Zdrav
uređaj dobija potvrdu bar jednom u minutu (poruka `minute`), a bez senzora bar na
`periodic_diag_s` (10 min).

**Razlog reseta** (`esp_reset_reason`) se prijavljuje precizno (`reset_reason`). Pored njega
ide i broj kompatibilan sa MicroPython-om (`reset_cause`), da stari upiti nad bazom rade:

| `reset_reason` | `reset_cause` |
| --- | --- |
| `power_on`, `brownout` | 1 |
| `external` | 2 |
| `interrupt_wdt`, `task_wdt`, `other_wdt` | 3 |
| `deep_sleep` | 4 |
| `software`, `panic` | 5 |
| ostalo | 0 |

U MicroPython-u kod 1 ne razlikuje uključenje od brownout-a. Ovde `reset_reason` ih razlikuje.

## 12. Dijagnostika

Sve `diag` poruke idu na `<base>/<uid>/diag` bez retain-a.

**Zajednička polja:**

| Polje | Opis |
| --- | --- |
| `device` | uid uređaja |
| `ts` | epoch u sekundama, samo ako je sat podešen |
| `fw` | verzija firmware-a |
| `kind` | `boot`, `periodic`, `ping` ili `sps30_diag` (izveštaj SPS30 dijagnostike, [9.1](#91-sps30_diag-dijagnostika-i-čišćenje-sps30)) |
| `uptime_ms` | vreme rada u ms |
| `heap_free`, `heap_min_free` | slobodna memorija sada i najmanje od boot-a |
| `heap_internal_free`, `heap_internal_largest` | slobodna interna RAM memorija i najveći slobodan blok |
| `rssi` | jačina Wi-Fi signala (0 ako nema veze) |

**`boot`** se šalje jednom posle svakog boot-a. Šalje se ponovo na 30 s dok je broker ne
potvrdi, a ako sat nije podešen, čeka ga najviše 90 s uptime-a.

| Polje | Opis |
| --- | --- |
| `reset_cause`, `reset_reason` | vidi [11](#11-pouzdanost-i-oporavak) |
| `restart_by` | samo posle namernog restarta koji je firmware sam uradio (`reset_reason: software`): `wifi_watchdog`, `no_mqtt_ack`, `ota_hang` ili `command`. Čuva se u RTC memoriji, pa se gubi pri nestanku struje. Ne šalje se posle restarta koji sledi uspešan OTA. Od `2026-12-15_08` |
| `chip`, `board`, `idf` | čip, profil ploče iz configa, ESP-IDF verzija |
| `partition`, `ota_state` | slot iz kog radi (`ota_0`/`ota_1`) i stanje (`valid`, `pending_verify`, …) |
| `ota_last_invalid` | samo ako postoji: verzija slike koju je bootloader poslednju odbacio (`esp_ota_get_last_invalid_partition`); ostaje dok sledeći OTA ne prepiše tu particiju. Od `2026-12-14_05` |
| `crash` | samo ako postoji core dump: `task`, `pc`, `cause`, `backtrace` (do 16 adresa) |

Kad broker potvrdi boot diag, core dump se briše iz flash-a, da se isti pad ne bi prijavio
ponovo.

**`periodic`** se šalje na `recovery.periodic_diag_s` (600 s), a **`ping`** na komandu:

| Polje | Opis |
| --- | --- |
| `reset_cause_last`, `reset_reason_last` | razlog poslednjeg reseta |
| `wifi_disconnects`, `mqtt_disconnects` | broj prekida od boot-a |
| `wifi_failed` | neuspeli Wi-Fi pokušaji plus prekidi od boot-a (od `2026-12-15_08`) |
| `wifi_iface_restarts` | koliko puta je čuvar Wi-Fi-ja ugasio i upalio interfejs (od `2026-12-15_08`) |
| `wifi_last_reason` | kod razloga poslednjeg Wi-Fi prekida (`wifi_err_reason_t`, npr. 201 = AP nije nađen, 15 = pogrešna lozinka; 0 = još nije bilo; od `2026-12-15_08`) |
| `mqtt_dropped` | poruke odbačene jer nije bilo veze |
| `mqtt_enqueued` | poruke primljene u MQTT outbox od boot-a (od `2026-12-17_09`) |
| `mqtt_acked` | poruke koje je broker potvrdio (PUBACK) od boot-a (od `2026-12-17_09`) |
| `mqtt_expired` | poruke koje je esp-mqtt obrisao jer ih broker nije potvrdio za 30 s (od `2026-12-17_09`) |
| `sc_ok`, `sc_fail` | uspešni i neuspešni SC POST-ovi |
| `sensors.<ime>` | `started`, `ok`, `no_data`, `errors`, `restarts` |

Adrese iz `crash.backtrace` prevode se u funkcije i linije alatom
`xtensa-esp32s3-elf-addr2line -e build-esp32s3/pengy_c.elf <adrese>`. Za ESP32 se koristi
`xtensa-esp32-elf-addr2line`. Potreban je `.elf` **iste** verzije, i to verzije koja je
pala. Posle povratka (`ota_status: rolled_back`, `ota_last_invalid` u boot diag-u) core dump
je od **odbijene** verzije (`ota_last_invalid` / `detail`), a ne od `fw` koja ga prijavljuje.
Sa `.elf` pogrešne verzije adrese daju besmislena mesta (provereno 2026-12-14: pad
`_07` u `app_main` je sa `.elf` verzije `_05` izgledao kao `uart_module_disable`). Zato
`.elf` svakog izdanja treba sačuvati.

## 13. LED

WS2812 (NeoPixel) LED se pokreće preko RMT-a (10 MHz, bytes encoder). Na S3 je na GPIO 48.
Klasični devkit nema RGB LED (pin −1), pa je LED isključen. Pin se menja preko
`device.led_pin`.

| Režim | Prikaz | Prioritet |
| --- | --- | --- |
| OTA | crveno/plavo, menja se na 200 ms | 1 |
| Nema Wi-Fi-ja | crveno trepće, 1 s | 2 |
| AQI | boja prema kvalitetu vazduha poslednjeg minuta | 3 |
| Start | plavo, dok ne stigne prvi minut sa PM | 4 |
| Greška konfiguracije | crveno trepće na 200 ms | poseban režim |

**AQI nivoi** važe za poslednji minut. Računaju se posebno za PM2.5 i PM10, a važi lošiji
od dva:

| Nivo | PM2.5 do | PM10 do | Boja |
| --- | --- | --- | --- |
| 0 dobar | 10 | 20 | tirkizno-zelena |
| 1 prihvatljiv | 20 | 35 | zelena |
| 2 umeren | 25 | 50 | žuta |
| 3 loš | 50 | 100 | narandžasto-crvena |
| 4 vrlo loš | 75 | 150 | crvena |
| 5 izuzetno loš | više | više | ljubičasta |

**Noćno prigušenje:** od `night_start_hour_utc` (17) do `night_end_hour_utc` (6) **po UTC-u**
svetlina je `night_brightness_percent` (10 %). Nema automatskog letnjeg i zimskog vremena.
Dok sat nije podešen, LED je prigušen. Provera se radi na 30 s u postojećoj petlji, bez
dodatnih tajmera.

## 14. Konfiguracija

Config je `config.json` na SPIFFS particiji `storage`. Format je **isti kao u MicroPython
verziji**, pa se postojeći config sa uređaja može direktno koristiti. Ključevi koje C++ ne
zna se ignorišu. Vrednost van dozvoljenog opsega se **ignoriše** i ostaje podrazumevana.
Primer: [`config/config.example.json`](../config/config.example.json).

Obavezna polja su `wifi.ssid`, `device.uid`, `mqtt_primary.host` i
`mqtt_primary.base_topic`. Ako je SC uključen, obavezan je i `sensor_id`.

| Ključ | Podrazumevano | Opseg / napomena |
| --- | --- | --- |
| `wifi.ssid` | — | obavezno |
| `wifi.password` | `""` | |
| `device.uid` | — | obavezno; deo topic-a i hostname-a |
| `device.board` | po čipu | `esp32s3_n16r8` (`s3_n16r8`, `esp32s3`), `esp32d` (`esp32`), `c3_lolin` |
| `device.sensors` | `[]` | `sps30`, `sen55`, `bme280`, `sds011`; redosled određuje prednost za isto polje |
| `device.bme280_address` | 118 (0x76) | 118–119 |
| `device.i2c_sda`, `device.i2c_scl` | iz profila | 0–48 |
| `device.led_pin` | iz profila | −1 (bez LED-a) do 48 |
| `device.sds011_duty` | `true` | rad 30 s u svakom minutu |
| `mqtt_primary.host` | — | obavezno |
| `mqtt_primary.port` | 8883 | 1–65535 |
| `mqtt_primary.tls` | `true` | |
| `mqtt_primary.username`, `password` | `""` | |
| `mqtt_primary.base_topic` | — | obavezno |
| `mqtt_primary.retain` | `false` | za `minute` i `agg` |
| `mqtt_primary.keepalive_s` | 60 | 10–1200 |
| `sampling.sample_interval_s` | 3 | 1–30 |
| `sampling.trim` | `true` | izbacuje min/max u minutu |
| `sampling.agg_window` | 10 | 1–60 minuta |
| `sampling.min_samples_per_minute` | 3 | 1–60 |
| `external.sensor_community.enabled` | `false` | |
| `….base_url` | `https://api.sensor.community/v1/push-sensor-data/` | |
| `….sensor_id` | — | obavezno ako je SC uključen (`X-Sensor`) |
| `….software_version` | `pengy-wifi-1.0` | |
| `….interval_seconds` | 145 | 145–3600 |
| `….sc_socket_timeout_s` | 5 | 1–30 |
| `….pressure_unit` | `"hPa"` | `"Pa"` šalje ×100 |
| `security.ota_enabled` | `true` | |
| `security.ota_token` | `""` | prazan = `reboot` i `ota` uvek odbijeni |
| `ota.manifest_url` | `""` | prazan = OTA odbijen; `{chip}` → `esp32s3`/`esp32` |
| `recovery.periodic_diag_s` | 600 | 60–86400 |
| `recovery.no_publish_reboot_min` | 30 | 5–1440 |
| `power.boot_quiet_s` | 20 | 0–300 |
| `led.night_dim_enabled` | `true` | |
| `led.night_start_hour_utc` | 17 | 0–23 |
| `led.night_end_hour_utc` | 6 | 0–23 |
| `led.night_brightness_percent` | 10 | 0–100 |

**Ignoriše se:**
- `mqtt_secondary`, `mqtt_primary.enabled`;
- `ota.channel`, `ota.latest_manifest_url`, `ota.beta_manifest_url`;
- `watchdog`, `security.admin_pin`, `security.require_secure_ota`;
- `sampling.samples_per_min`;
- `recovery.safe_mode_after_wdt_s`, `recovery.flush_*`;
- `external.pengy_api`;
- `device.name`, `lat`, `lon`, `altitude`.

Config se menja samo preko USB-a ([16.2](#162-prvi-upis-na-ploču)). Ne postoji daljinska
izmena, lokalni HTTP server ni setup AP. Lozinke i tokeni se nikad ne ispisuju u log niti u
MQTT poruke.

## 15. Ploče i particije

### 15.1 Profili ploča (`board.cpp`)

| Profil | Čip | I2C SDA/SCL | LED | SDS011 UART (TX/RX) | Napomena |
| --- | --- | --- | --- | --- | --- |
| `esp32s3_n16r8` | ESP32-S3 | 4 / 5 | 48 | UART1 (17 / 18) | 16 MB flash, 8 MB octal PSRAM; GPIO 35–37 zauzima PSRAM, 19/20 USB |
| `esp32d` | ESP32 | 4 / 5 | — | UART2 (17 / 16) | 4 MB flash, bez PSRAM-a; GPIO 6–11 su flash |
| `c3_lolin` | ESP32-C3 | 4 / 5 | 7 | UART1 (21 / 20) | nije cilj; nema build podešavanja |

Ako `device.board` nije prepoznat, koristi se profil za čip za koji je firmware izgrađen.
`device.board` treba da odgovara čipu.

### 15.2 Particije

ESP32-S3 N16R8 (`partitions_16mb.csv`):

| Ime | Tip | Offset | Veličina |
| --- | --- | --- | --- |
| nvs | data/nvs | 0x9000 | 24 KB |
| otadata | data/ota | 0xF000 | 8 KB |
| phy_init | data/phy | 0x11000 | 4 KB |
| ota_0 | app | 0x20000 | 4 MB |
| ota_1 | app | 0x420000 | 4 MB |
| coredump | data/coredump | 0x820000 | 64 KB |
| storage | data/spiffs | 0x830000 | 1 MB |

ESP32 devkit (`partitions_4mb.csv`):

| Ime | Tip | Offset | Veličina |
| --- | --- | --- | --- |
| nvs | data/nvs | 0x9000 | 24 KB |
| otadata | data/ota | 0xF000 | 8 KB |
| phy_init | data/phy | 0x11000 | 4 KB |
| ota_0 | app | 0x20000 | 1856 KB |
| ota_1 | app | 0x1F0000 | 1856 KB |
| coredump | data/coredump | 0x3C0000 | 64 KB |
| storage | data/spiffs | 0x3D0000 | 192 KB |

Particiona tabela može da se promeni samo upisom preko USB-a, ne preko OTA-a.

### 15.3 Važna `sdkconfig` podešavanja

Podešavanja se nalaze u `sdkconfig.defaults`, a ono što je posebno za ploču u
`sdkconfig.defaults.esp32s3` i `sdkconfig.defaults.esp32`.

- sopstvena particiona tabela; rollback u bootloader-u;
- task WDT 60 s sa panic-om; core dump u flash, ELF format;
- CA paket sertifikata (pun);
- SNTP: 3 servera, ponovna sinhronizacija na 1 h;
- stack `main` taska 8192; optimizacija za veličinu; log nivo INFO;
- S3: 16 MB flash, octal PSRAM 80 MHz, `malloc` može da koristi PSRAM;
- ESP32: 4 MB flash.

### 15.4 Veličina firmware-a (build 2026-11-26)

| Ploča | `pengy_c.bin` | Slot | Slobodno |
| --- | --- | --- | --- |
| ESP32-S3 | 1 075 024 B (0x106750) | 4 MB | 74 % |
| ESP32 | 1 055 792 B (0x101C30) | 1856 KB | 44 % |

## 16. Build, upis i alati

### 16.1 Okruženje

ESP-IDF 5.5.6 je instaliran u `C:\esp\v5.5.6`. Aktivira se sa
`C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1`. Skripte ga aktiviraju same.
Detaljno uputstvo za početnike (pojmovi, svaki korak, greške):
[UPUTSTVO_BUILD_I_UPIS.md](UPUTSTVO_BUILD_I_UPIS.md).

```powershell
cd C:\Daniel\Projects\pengy\pengy_c
.\tools\build.ps1 -Target esp32s3                             # samo build
.\tools\build.ps1 -Target esp32s3 -Port COMx -Erase -Flash    # prvi upis: briše ceo flash (traži YES), pa sve
.\tools\build.ps1 -Target esp32s3 -Port COMx -Flash           # bootloader, particije, otadata, app i config
.\tools\build.ps1 -Target esp32s3 -Port COMx -AppOnly         # erase-otadata + samo aplikacija; config ostaje
.\tools\build.ps1 -Target esp32s3 -Port COMx -Monitor         # serijski log
```

`-AppOnly` prvo briše `otadata`: `app-flash` uvek piše u `ota_0`, a posle OTA-a ploča može
da radi iz `ota_1`, pa bi inače i dalje pokretala staru verziju.

Svaka ploča ima svoj build folder (`build-esp32s3`, `build-esp32`) i svoj `sdkconfig`
unutar njega.

### 16.2 Prvi upis na ploču

Prvi upis **briše MicroPython i sve fajlove** na ploči. Uvek se radi prvo na ploči koja je
pri ruci (prva je bila Rico, 2026-12-14), a tek onda na terenskim uređajima.

1. Napravi bekap cele ploče: `..\c3_mini\tools\mp_backup.ps1 -Port COMx` (ide u
   `c3_mini\deploy\backup_<port>_<datum>_<vreme>\`), pa iz njega kopiraj `config.json` u
   `config\device\config.json`. `config/device/` je u `.gitignore`.
2. U config dodaj `ota.manifest_url`, pa proveri `device.board` i `device.sensors`.
3. `.\tools\build.ps1 -Target esp32s3 -Port COMx -Erase -Flash -Monitor`
   (isto kao `idf.py -B build-esp32s3 -p COMx erase-flash`, pa `-Flash -Monitor`).
4. U logu proveri `reset reason`, `uid=…`, `wifi: connected` i `mqtt: connected`. Na brokeru
   proveri `status=online`, boot `diag` i, posle oko 2 min, prvi `minute`.

Kad postoji `config/device/config.json`, build pravi `storage.bin` (SPIFFS) i upisuje ga sa
`-Flash`. Kad se fajl doda ili ukloni, `build.ps1` sam ponovo konfiguriše projekat (CMake
odlučuje da li postoji `storage.bin`).

### 16.3 Alati (`tools/`)

| Alat | Namena |
| --- | --- |
| `build.ps1` | build, flash (`-Erase` briše ceo flash pre toga), app-flash (sa `erase-otadata`) i monitor za `esp32s3` ili `esp32`; `-Baud` za sporiji upis; automatski reconfigure kad se promeni prisustvo config-a |
| `ports.ps1` | spisak COM portova; označava USB čipove ESP32 ploča (Espressif, CP210x, CH34x, FTDI) |
| `*.cmd` | omotači za `build`, `ports` i `run_tests_qemu`: pokreću `.ps1` iz `cmd`-a ili kad PowerShell ne dozvoljava skripte |
| `make_release.py` | OTA izdanje: iz `build-<target>/pengy_c.bin` čita čip (offset 12) i verziju (app descriptor), kopira `.bin` i piše `manifest.json` sa veličinom i SHA-256; traži `--base-url https://…` |
| `run_tests_qemu.ps1` | gradi `test/` za ESP32, pokreće ga u QEMU-u i čeka `PENGY_TESTS_DONE failures=0` |
| `ota_send.py` | OTA na terenu: bez `--send` proveri da su javni manifest i `.bin` isti kao lokalni; sa `--send` pošalje komandu (QoS 1, bez retain-a) i prati `ota_status`/boot `diag`/`status` do `confirmed`/`up_to_date` (izlaz 0) ili `failed`/`rejected`/`rolled_back`/isteka (izlaz 1); `--watch` samo prati; token čita iz config-a i ne ispisuje ga ([UPUTSTVO_OTA.md](UPUTSTVO_OTA.md)) |

## 17. Testovi

Testovi su Unity testovi u posebnom ESP-IDF projektu `test/`. Pokreću se u **QEMU
emulatoru ESP32**, bez ploče:

```powershell
.\tools\run_tests_qemu.ps1
```

QEMU se instalira jednom: `python $env:IDF_PATH\tools\idf_tools.py install qemu-xtensa`.
Ista test aplikacija može da radi i na ploči: `cd test; idf.py -p COMx flash monitor`.

Pokriveno je 37 testova (2026-11-26: 27/27 prolazi; 2026-12-14 posle PM < 1 pravila 31/31,
a posle `sps30_diag` 37/37).

`test_logic.cpp`, 19 testova:
- trimovani prosek: konstanta, jedan ekstrem, dve vrednosti bez trima;
- granice PM-a;
- normalan minut;
- jedna loša PM vrednost odbacuje celu PM grupu a meteo ostaje;
- NaN;
- 0 i 1000 su ispravni;
- PM < 1 (od `2026-12-14_01`): sva tri ispod 1 odbacuju PM grupu a meteo ostaje; sva tri nula;
  jedan kanal tačno 1 ili iznad 1 zadržava PM; nedostajući kanal (bez PM1) nikad ne pokreće pravilo;
- `reset` briše odbacivanje;
- prepunjen prozor;
- prazan uzorak;
- prosek po polju;
- format verzije i poređenje verzija (uključujući `test-ota-1`);
- AQI nivoi.

`test_app.cpp`, 12 testova:
- config u starom MicroPython formatu, nedostaje uid, neispravan JSON, vrednosti van opsega;
- komande: ping bez tokena, reboot traži token, ota sa tokenom i čišćenjem `request_id`,
  isključen OTA ili prazan token, neispravan JSON;
- tačan JSON izgled `minute` i `agg` poruka, a minut bez podataka se ne šalje.

`test_sps30.cpp`, 6 testova (lažni SPS30, bez I2C-a):
- parsiranje `sps30_diag`: token, `ota_enabled`, akcija, `test_id`, granice `seq`;
- `observe` izveštaj (verzija, serijski broj, interval, status, 10 okvira, rezultat) bez
  ijedne komande koja menja senzor;
- `clean` tek posle isporučenog `observe` izveštaja, jednom po sesiji, 40 s pauze PM-a;
- `reset` tek posle isporučenog `restart` izveštaja; stop/reset/start se zaista šalju;
- odbijeni okviri (sva tri < 1, > 1000, NaN, loš CRC) ostaju u sirovom tragu, bez proseka;
- `cancel`, `timeout`, senzor koji nikad nije spreman, `clean` dok senzor ne meri.

**Testovi ne pokrivaju:**
- drajvere senzora (dekodiranje okvira na pravim bajtovima i I2C komande na pravom SPS30);
- Wi-Fi, MQTT, SC i OTA tok;
- tajming na pravoj ploči.

To može da se proveri samo na hardveru.

## 18. Razlike u odnosu na MicroPython verziju

| Tema | MicroPython (`c3_mini`) | C++ (`pengy_c`) |
| --- | --- | --- |
| Izvršavanje | jedna blokirajuća petlja; merenje oko 41 s/min | taskovi; merenje ne čeka mrežu |
| Brokeri | HiveMQ (TLS) + test.mosquitto.org | samo `mqtt_primary` (TLS sa proverom sertifikata) |
| Buffer | fajl/RAM buffer, zajednički za oba brokera | nema; bez veze poruka se odbacuje |
| Keepalive, LWT | keepalive 0, bez LWT-a | keepalive 60 s, LWT `status=offline` |
| `minute.ts` | trenutak početka merenja, nije poravnat; posle uključenja prvi `ts` može biti iz 2000. godine | početak minuta (poravnato); bez sata nema minuta |
| `agg` | broji merenja | prozor po satu; `ts` = kraj prozora; novo polje `count` |
| Nazivi polja | zavise od senzora (SEN55 `pm1_0`, SDS011 `pm25`) | isti za sve senzore |
| Decimale (MQTT) | bez zaokruživanja | 2 decimale |
| SC raspored | po satu; „nadoknađivanje“ posle NTP skoka | po uptime-u, bez nadoknađivanja |
| NTP | pri prvom merenju; posle toga se u praksi ne ponavlja | na 1 h, tri servera |
| OTA | zamena `.py` fajlova, transakcija i trial | cela slika, A/B, rollback u bootloader-u |
| `reboot` | bez tokena | traži token |
| `ping` | samo ispis u logu uređaja | odgovara `diag` porukom `kind: ping` |
| Lokalni HTTP (8080), setup AP | postoje | ne postoje; config preko USB-a |
| SEN55 | Stop/Start svakog minuta | neprekidno merenje |
| SDS011 | budi se za minutno merenje (zagrevanje 3 s), inače spava | 30 s rada u svakom minutu, uzorci posle 15 s zagrevanja |
| SPS30 dijagnostika | `sps30_diag`, sirovi okviri (`/sps30_raw`) | `sps30_diag` od `2026-12-14_02`, isti protokol (razlike: [OTA_KOMANDE.md 6.8](OTA_KOMANDE.md#68-razlike-c-i-micropython)); nema `/sps30_raw` |
| Razlog reseta | `reset_cause` (1 = uključenje ili brownout) | `reset_reason` precizno + `reset_cause` za kompatibilnost |
| Mesto zastoja ili pada | RTC oznaka faze (`last_stage`) | core dump, sažetak u boot diag-u (task, PC, backtrace) |

Za SPS30 + BME280 (Rico, Kowalski) `minute` ima ista imena polja kao do sada, pa upiti nad
bazom ne moraju da se menjaju. Promene su značenje `ts` i novo polje `count` u `agg`.

## 19. Ograničenja i otvorena pitanja

- Provereno je samo na jednoj ploči (Rico, S3), na stolu, sa USB napajanjem i kraće od 2 h
  neprekidno. Nisu provereni: ESP32 devkit, BME280 (na Ricu u kvaru), terensko napajanje,
  rad 24–48 h i ponašanje tokom prekida Wi-Fi-ja i brokera.
- Jedinica pritiska za SC (hPa kao do sada ili Pa) nije potvrđena.
- Meteo se uvek šalje kao X-Pin 11 (BME280), bez obzira na izvor (npr. SEN55 ili BMP280).
- Nema trajnog buffera, pa se poruke iz vremena prekida gube (svesna odluka).
- Config se ne može menjati daljinski.
- Odbijene komande (osim OTA) nemaju odgovor na MQTT-u, samo u serijskom logu.
- SPS30 dijagnostika i jednokratno čišćenje (`sps30_diag`) postoje od `2026-12-14_02`; sve
  akcije su probane na pravom SPS30 (Rico, 2026-12-14). Automatsko snimanje sirovih okvira
  (`/sps30_raw`) nije preneto.
- Stari config-ovi sa `retain: true` i dalje važe za `minute` i `agg` dok se ne promene.
- Test povratka na staru verziju (rollback) urađen je na Ricu 2026-12-14 u oba scenarija
  (bez potvrde i pad pri startu). Ponoviti ga pre važnih promena (ESP-IDF, particije, MQTT);
  postupak je u [UPUTSTVO_OTA.md, odeljak 8](UPUTSTVO_OTA.md#8-test-povratka-rollback).
- Prvi prelazak sa MicroPython-a traži **jedan USB upis po uređaju** (nova particiona
  tabela). OTA ne može da pređe sa MicroPython-a na C++.

## 20. Mapa izvornog koda

| Fajl | Odgovornost |
| --- | --- |
| `CMakeLists.txt` | `PROJECT_VER` (verzija firmware-a) |
| `main/main.cpp` | `app_main`, glavna petlja (`App`), režim greške konfiguracije |
| `main/app_config.*` | učitavanje i provera `config.json` |
| `main/board.*` | profili ploča i pinovi |
| `main/clock.*` | SNTP, UTC sat, uptime |
| `main/wifi_link.*` | Wi-Fi STA, ponovno povezivanje |
| `main/logic/wifi_watchdog.*` | eskalacija kad se Wi-Fi ne vraća (bez ESP-IDF zavisnosti, testira se u QEMU-u) |
| `main/mqtt_link.*` | MQTT veza, slanje, potvrde, prijem komandi |
| `main/commands.*` | parsiranje komandi i proveru tokena |
| `main/sps30_probe.*` | `sps30_diag`: sesija, faze, pravila, JSON izveštaj (bez ESP-IDF zavisnosti, testira se u QEMU-u) |
| `main/payloads.*` | JSON za `minute` i `agg` |
| `main/sampler.*` | task merenja, minutni prozor, stanje senzora, redovi i izvršavanje `sps30_diag` |
| `main/sensor_community.*` | task i HTTP POST za SC |
| `main/ota_update.*` | OTA tok, manifest, probni boot, rollback |
| `main/diag.*` | boot, periodic i ping dijagnostiku, razlog reseta, core dump |
| `main/led.*` | WS2812 preko RMT-a, režime, AQI boje, noćno prigušenje |
| `main/logic/measurement.h` | polja, `Sample`, `Record` |
| `main/logic/minute_window.*` | PM pravilo, trimovani prosek, minutni prozor |
| `main/logic/average_window.*` | prosek minuta (agregat, SC) |
| `main/logic/version.*` | format i poređenje verzija |
| `main/logic/aqi.*` | AQI nivo za LED |
| `main/sensors/*` | I2C magistralu, Sensirion CRC, SPS30, SEN55, BME280, SDS011 |
| `test/main/*` | Unity testove |
| `tools/*` | build, izdanje, testove |
| `config/config.example.json` | primer config-a |
| `partitions_*.csv`, `sdkconfig.defaults*` | particije i podešavanja ESP-IDF-a |
