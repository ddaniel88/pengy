# Pengy C++ (ESP-IDF)

C++ verzija Pengy firmware-a za **ESP32-S3 N16R8** i **klasični ESP32 devkit**.
Nastala 2026-11-26 na osnovu analize u
[`../c3_mini/docs/CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md`](../c3_mini/docs/CLAUDE_ANALIZA_I_PREDLOG_REFAKTORA.md).
MicroPython projekat u `../c3_mini` nije menjan.

> **Status:** kompajlira se za obe ploče (ESP-IDF 5.5.6), testovi logike prolaze u
> QEMU emulatoru, start bez konfiguracije proveren u QEMU-u. **Od 2026-12-14 radi na
> pravoj ploči** (Rico, ESP32-S3 N16R8, ~85 min): Wi-Fi, TLS ka HiveMQ-u, SPS30,
> Sensor.Community, `ping`, sve `sps30_diag` akcije, **OTA preko GitHub-a i automatski
> povratak (rollback)**, i posle pada pri startu, provereni; videti Dnevnik provera.
> **Od 2026-12-15 radi i na Kowalskom** (`pengy-wifi-kowalski-a9a4`, S3, terasa, terensko
> napajanje): prvi C++ uređaj u produkciji, trenutno `2026-12-15_08` (čuvar Wi-Fi-ja).
> OTA korak po korak: [docs/UPUTSTVO_OTA.md](docs/UPUTSTVO_OTA.md).

Detaljna dokumentacija:
- [docs/UPUTSTVO_BUILD_I_UPIS.md](docs/UPUTSTVO_BUILD_I_UPIS.md): build i upis na ploču korak po korak, za početnike (pojmovi, svaki korak, greške). Za MicroPython: [../c3_mini/docs/UPUTSTVO_PRENOS_MICROPYTHON.md](../c3_mini/docs/UPUTSTVO_PRENOS_MICROPYTHON.md)
- [docs/TEHNICKA_DOKUMENTACIJA.md](docs/TEHNICKA_DOKUMENTACIJA.md) (srpski)
- [docs/TECHNICAL_DOCUMENTATION.md](docs/TECHNICAL_DOCUMENTATION.md) (English)
- [docs/DIJAGRAMI.md](docs/DIJAGRAMI.md): dijagrami sistema, taskova, boot-a, OTA-a, rasporeda i particija (English: [docs/DIAGRAMS.md](docs/DIAGRAMS.md))
- [docs/UPUTSTVO_OTA.md](docs/UPUTSTVO_OTA.md): daljinsko ažuriranje (OTA) korak po korak: izdanje, objava, slanje alatom `ota_send.py`, odgovori, greške, povratak
- [docs/OTA_KOMANDE.md](docs/OTA_KOMANDE.md): sve MQTT komande (`ota`, `reboot`, `ping`, `sps30_diag`) za obe verzije: polja, odgovori, kodovi grešaka, zamke
- [docs/IZVESTAJ_2026-11-26.md](docs/IZVESTAJ_2026-11-26.md): šta je urađeno i kako
- [docs/POREDJENJE_PYTHON_I_CPP.md](docs/POREDJENJE_PYTHON_I_CPP.md): MicroPython i C++ verzija, ispravljeni problemi
- [docs/LISTA_ZADATAKA.md](docs/LISTA_ZADATAKA.md): šta treba uraditi (lista za štikliranje)
- [docs/UPUTSTVO_NAPAJANJE.md](docs/UPUTSTVO_NAPAJANJE.md): napajanje preko 12 V i buck modula (5 V) protiv brownout-a na dugom kablu: delovi, potrošnja, šema, sastavljanje
- SPS30: [docs/UPUTSTVO_MONTAZA_SPS30.md](docs/UPUTSTVO_MONTAZA_SPS30.md) (montaža), [docs/UPUTSTVO_CISCENJE_SPS30.md](docs/UPUTSTVO_CISCENJE_SPS30.md) (čišćenje), [docs/ANALIZA_SPS30_KOWALSKI_I_RICO_2026-12-09.md](docs/ANALIZA_SPS30_KOWALSKI_I_RICO_2026-12-09.md) (analiza nula i niskih vrednosti)

## Šta radi

| Deo | Ponašanje |
| --- | --- |
| Merenje | Task `sampler` na svake 3 s čita po jedan uzorak sa svakog senzora (bez dugih pauza). Na granici minuta po satu (12:34:00) računa trimovani prosek. |
| PM pravilo | Ako je u minutu makar jedna PM vrednost van 0..1000 ili nije broj, ili su u nekom uzorku PM1, PM2.5 i PM10 sva tri prisutna i < 1 (od `2026-12-14_01`; tačno 1 prolazi, senzor bez sva tri kanala nije obuhvaćen), cela PM grupa tog minuta se izostavlja (MQTT, agregat, SC). Meteo ostaje. Isto kao MicroPython (PM < 1 deo je tamo na grani `micropython/pm-below-1`, ne na `develop`). |
| MQTT | Jedan broker (`mqtt_primary`, HiveMQ, TLS **sa proverom sertifikata**). Keepalive, `status` = online/offline (retained, LWT). Bez buffera: ako nema veze, poruka se odbacuje. |
| Agregat | Prosek minuta u prozoru od 10 min poravnatom po satu (:00, :10, ...). |
| Sensor.Community | Poseban task, prosek minuta na 145 s, jedan pokušaj (PM X-Pin 1, meteo X-Pin 11). |
| OTA | Cela slika firmware-a, A/B particije. Nova verzija se potvrđuje tek kad broker primi njenu boot poruku; inače bootloader vraća staru, a stara to prijavi kao `ota_status: rolled_back` (od `2026-12-14_05`). |
| Oporavak | Task watchdog 60 s (sa core dump-om). Nema potvrđene MQTT poruke 30 min → restart. |
| Dijagnostika | Boot: tačan razlog reseta (`brownout` ≠ `power_on`), sažetak pada iz core dump-a. Periodično: memorija, RSSI, brojači, stanje senzora. |
| SPS30 dijagnostika i čišćenje | Od `2026-12-14_02`: MQTT komanda `sps30_diag` (`observe`, `restart`, `reset`, `clean`, `cancel`), ista poruka i isti izveštaj na `diag` kao u MicroPython-u, pa radi i `c3_mini/tools/rico_mqtt.py`. `clean` = daljinsko čišćenje ventilatora (0x5607), dozvoljeno tek posle isporučenog `observe` izveštaja iste sesije. Proba radi u tasku `sampler`; dok traje (i 40 s posle čišćenja) SPS30 PM izostaje iz minuta, meteo ostaje. Detalji: [OTA_KOMANDE.md](docs/OTA_KOMANDE.md#6-komanda-sps30_diag). |
| LED | WS2812 na ploči (S3: GPIO 48). Boje i noćno prigušenje kao ranije. Devkit nema RGB LED (pin -1). |

### Razlike u odnosu na MicroPython verziju

- `mqtt_secondary` (test.mosquitto.org) se ignoriše.
- Nema lokalnog HTTP servera (port 8080) ni setup AP-a; config se upisuje preko USB-a.
- `minute.ts` je početak minuta (poravnato), `agg.ts` je kraj prozora; `agg` ima novo polje `count`.
- Nazivi polja su isti za sve senzore: `pm1, pm2_5, pm4, pm10, temperature, humidity, pressure, voc_index, nox_index`.
  Za SPS30 + BME280 to je isto kao do sada; SEN55 (`pm1_0`, `pm4_0`) i SDS011 (`pm25`) sada šalju kanonske nazive.
- Vrednosti su zaokružene na 2 decimale.
- `reboot` traži token; `ping` odgovara `diag` porukom (`kind: "ping"`).
- SEN55 meri neprekidno (bez Stop/Start svakog minuta) i ne vraća staro merenje kao novo.
- SDS011 radi 30 s u svakom minutu (prvih 15 s zagrevanje), ostalo spava (`device.sds011_duty`).
- `sps30_diag` postoji od `2026-12-14_02` (isti protokol); razlike su navedene u [OTA_KOMANDE.md](docs/OTA_KOMANDE.md#68-razlike-c-i-micropython).
  Nema automatskog snimanja sirovih okvira (`/sps30_raw`, Kowalski capture) ni SPS30 brojača u periodičnom `diag`-u.

## Struktura

```
pengy_c/
  CMakeLists.txt            verzija firmware-a (PROJECT_VER)
  sdkconfig.defaults*       podešavanja; *.esp32s3 / *.esp32 po ploči
  partitions_16mb.csv       S3 N16R8: ota_0/ota_1 po 4 MB, coredump, storage
  partitions_4mb.csv        ESP32 devkit: ota_0/ota_1 po 1.8 MB, coredump, storage
  config/
    config.example.json     primer
    device/config.json      config uređaja koji se flešuje (NIJE u Git-u)
  main/
    main.cpp                glavna petlja: slanje, SC prozor, komande, zdravlje, LED
    sampler.*               task za merenje
    mqtt_link.*             MQTT veza
    ota_update.*            OTA i probni boot
    sensor_community.*      SC task
    diag.*  commands.*  payloads.*  led.*  wifi_link.*  clock.*  board.*  app_config.*
    sensors/                SPS30, SEN55, BME280, SDS011, I2C
    logic/                  čista logika bez ESP-IDF-a (PM pravilo, proseci, verzije, AQI)
  docs/                     tehnička dokumentacija (sr/en), uputstva, izveštaji
  releases/<chip>/          objavljena OTA izdanja: manifest.json + .bin (čita ih uređaj)
  test/                     Unity testovi logike (QEMU ili ploča)
  tools/
    build.ps1               build / flash / monitor
    ports.ps1               spisak COM portova (koji je ploča)
    *.cmd                   isto, za cmd ili kad PowerShell ne dozvoljava skripte
    make_release.py         pravi OTA manifest od .bin fajla
    ota_send.py             proverava javno izdanje, šalje OTA komandu i prati odgovore
    run_tests_qemu.ps1      testovi u emulatoru
```

## Build

Potreban je ESP-IDF 5.5 (instaliran u `C:\esp\v5.5.6`, aktivacija
`C:\Espressif\tools\Microsoft.v5.5.6.PowerShell_profile.ps1`).

```powershell
cd C:\Daniel\Projects\pengy\pengy_c
.\tools\build.ps1 -Target esp32s3      # S3 N16R8
.\tools\build.ps1 -Target esp32        # ESP32 devkit
```

Svaka ploča ima svoj build folder (`build-esp32s3`, `build-esp32`).

## Konfiguracija

Isti format kao `config.json` MicroPython verzije; postojeći config može da se
preuzme sa uređaja i koristi. Nova ili promenjena polja:

| Ključ | Podrazumevano | Značenje |
| --- | --- | --- |
| `ota.manifest_url` | — | URL manifesta; `{chip}` se zamenjuje sa `esp32s3`/`esp32`. Bez njega OTA je odbijen. |
| `mqtt_primary.keepalive_s` | 60 | MQTT keepalive |
| `mqtt_primary.retain` | false | retain za minute/agg (preporuka: false) |
| `sampling.sample_interval_s` | 3 | razmak uzoraka; `samples_per_min` se više ne koristi |
| `sampling.min_samples_per_minute` | 3 | minut sa manje uzoraka se ne šalje |
| `recovery.no_publish_reboot_min` | 30 | restart ako broker toliko dugo ništa ne potvrdi |
| `external.sensor_community.pressure_unit` | `"hPa"` | `"Pa"` ako se potvrdi da SC očekuje paskale (otvoreno pitanje) |
| `device.i2c_sda`, `i2c_scl`, `led_pin` | iz profila | pregaze profil ploče |
| `device.sds011_duty` | true | SDS011 radi 30 s u minuti |

Ignoriše se: `mqtt_secondary`, `ota.channel/latest_manifest_url/beta_manifest_url`,
`watchdog`, `security.admin_pin`, `security.require_secure_ota`, `sampling.samples_per_min`,
`recovery.safe_mode_after_wdt_s`, `recovery.flush_*`, `external.pengy_api`.

## Prvi upis na ploču (USB)

Ovo **briše MicroPython i sve fajlove** sa ploče. Prvo na ploči koja je pri ruci
(prva je bila Rico, 2026-12-14), tek onda na terenskim uređajima.

1. Bekap cele ploče, pa config iz bekapa u `config\device\config.json`:
   ```powershell
   ..\c3_mini\tools\mp_backup.ps1 -Port COMx
   Copy-Item ..\c3_mini\deploy\backup_COMx_<datum>_<vreme>\config.json config\device\config.json
   ```
2. U `config/device/config.json` dodaj `ota.manifest_url`, proveri `device.board`
   (`esp32s3_n16r8` ili `esp32d`) i `device.sensors`.
3. Upis (`-Erase` briše ceo flash i traži da se ukuca `YES`):
   ```powershell
   .\tools\build.ps1 -Target esp32s3 -Port COMx -Erase -Flash -Monitor
   ```
4. Proveri u logu: `reset reason`, `uid=...`, `wifi: connected`, `mqtt: connected`,
   a na brokeru `status=online`, boot `diag`, pa posle ~2 min prvi `minute`.

Kasnije samo aplikacija (config ostaje): `-AppOnly`. Pre `app-flash` skripta briše
`otadata`, da ploča posle ranijeg OTA-a (rad iz `ota_1`) sigurno pokrene novu aplikaciju
iz `ota_0`. Sporiji upis za loše kablove: `-Baud 115200`. Port: `.\tools\ports.ps1`.
Kada se `config/device/config.json` doda ili ukloni, `build.ps1` sam ponovo konfiguriše
projekat (sa direktnim `idf.py` treba ručno `idf.py reconfigure`).

## OTA izdanje

Detaljno, za početnike: [docs/UPUTSTVO_OTA.md](docs/UPUTSTVO_OTA.md). Ukratko:

1. Povećaj `PROJECT_VER` u `CMakeLists.txt` (npr. `2026-12-20_01`; uvek veći od verzije na
   uređaju, nikad ponovo iskorišćen broj).
2. Build za ploču, pa:
   ```powershell
   python tools\make_release.py build-esp32s3 --base-url https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/develop/pengy_c/releases
   ```
   Skripta čita verziju i čip **iz same slike** i pravi `releases/esp32s3/manifest.json`
   i `.bin`. Sačuvaj i `build-esp32s3\pengy_c.elf` van Git-a (za dekodiranje padova).
3. Commit samo manifesta i `.bin`-a (root `.gitignore` ignoriše `*.bin`, zato
   `git add -f releases/...`) i `git push origin develop`. Repozitorijum mora biti **javan**
   (uređaj preuzima bez prijave; inače `failed` `manifest_http_404`).
4. `python tools\ota_send.py` proveri da su javni manifest i `.bin` isti kao lokalni
   (GitHub kešira do 5 min), a `python tools\ota_send.py --send` pošalje komandu
   (QoS 1, **bez retain-a**) na `<base_topic>/<uid>/cmd` i prati odgovore:
   `accepted` → `downloading` → `rebooting` → posle boot-a `confirmed` (~50 s ukupno).
   Moguće i: `up_to_date`, `rejected` (busy / trial_pending / no_manifest_url), `failed` + razlog
   (`manifest_*`, `image_version_mismatch`, `size_mismatch`, `sha256_mismatch`, ...), a posle
   neuspelog probnog boot-a (pad, ili 10 min bez potvrde) `rolled_back` sa odbijenom
   verzijom u `detail` (šalje ga stara verzija, ako je `2026-12-14_05` ili novija; boot
   `diag` tada ima i `ota_last_invalid`).

Provere pre aktivacije: tip uređaja, čip, format verzije, verzija novija od trenutne,
HTTPS, verzija upisana u samoj slici = verzija iz manifesta, tačna veličina, SHA-256.

**Test povratka (pre važnih promena):** privremena slika bez `send_boot_diag` (povratak
posle 600 s) ili sa `abort()` na početku `app_main` (povratak odmah); postupak je u
[UPUTSTVO_OTA.md, odeljak 8](docs/UPUTSTVO_OTA.md#8-test-povratka-rollback). Oba scenarija
su provereni na Ricu 2026-12-14.

## MQTT

| Topic | Smer | Sadržaj |
| --- | --- | --- |
| `<base>/<uid>/minute` | izlaz | `{"device","ts","data":{...}}` |
| `<base>/<uid>/agg` | izlaz | `{"device","ts","minutes","count","data":{...}}` |
| `<base>/<uid>/diag` | izlaz | `kind`: `boot`, `periodic`, `ping`, `sps30_diag` (izveštaj u `sensor_diagnostics.Sps30Sensor`) |
| `<base>/<uid>/ota_status` | izlaz | `status` (`accepted`, `downloading`, `rebooting`, `confirmed`, `rolled_back`, `up_to_date`, `rejected`, `failed`), `request_id`, `detail`, `fw` |
| `<base>/<uid>/status` | izlaz | `online` / `offline` (retained, LWT) |
| `<base>/<uid>/cmd/...` | ulaz | `{"op":"ota"|"reboot"|"ping", "token", "request_id"}`; `{"op":"sps30_diag","token","action","test_id","seq"}` |

Boot `diag` ima i `reset_cause` sa istim brojevima kao MicroPython (1 uključenje/brownout,
3 watchdog, 5 softver/pad), da stari upiti nad bazom rade; precizan razlog je u `reset_reason`.

## Testovi

```powershell
.\tools\run_tests_qemu.ps1
```

Gradi `test/` i pokreće ga u QEMU emulatoru ESP32 (bez ploče). QEMU se instalira jednom:
`python $env:IDF_PATH\tools\idf_tools.py install qemu-xtensa`. Ista test aplikacija može
i na ploču: `cd test; idf.py -p COMx flash monitor`.

## Dnevnik provera

| Datum | Šta je provereno | Rezultat |
| --- | --- | --- |
| 2026-11-26 | Build `esp32s3` (16 MB) i `esp32` (4 MB), ESP-IDF 5.5.6 | Prolazi bez upozorenja; app 1 075 024 B / 1 055 792 B (1,03 / 1,01 MiB), slotovi 4 MiB / 1,81 MiB |
| 2026-11-26 | `sdkconfig` posle build-a | Rollback, core dump ELF, task WDT panic 60 s, octal PSRAM (S3), prave particije |
| 2026-11-26 | Unity testovi u QEMU emulatoru ESP32 (`tools/run_tests_qemu.ps1`) | **27/27 prolazi**: PM pravilo, trim, proseci, verzije, AQI, config u starom MicroPython formatu, komande/token, tačan JSON `minute`/`agg` |
| 2026-11-26 | Pravi firmware u QEMU-u bez configa | Uredan start, `CONFIG ERROR` režim bez pada |
| 2026-11-26 | Pravi firmware u QEMU-u sa primer configom | SPIFFS image ulazi u flash (`storage.bin`); dalji tok nije ocenjiv jer je računar tada bio preopterećen, a QEMU ionako ne emulira Wi-Fi |
| 2026-11-26 | `tools/make_release.py` na S3 build-u | Čip i verzija pročitani iz slike, manifest ispravan |
| 2026-11-26 | Komentari prevedeni na engleski, zagrade na svim `if`/`for`/`while` telima | Kod se token po token poklapa sa prethodnim, osim dodatih zagrada (mehanička provera); promenjena samo jedna log poruka. Ponovni build obe ploče bez upozorenja, iste veličine slika; 27/27 testova u QEMU-u |
| 2026-12-09 | `build.ps1` sa novim `-Erase`/`-Baud`/`-AppOnly` (erase-otadata), `ports.ps1`, `*.cmd` omotači | Build obe ploče preko `.ps1` i `.cmd` prolazi; provere parametara (`-Erase` bez `-Flash`, bez `-Port`) rade. **Upis na ploču ovim skriptama nije proban** (ploča nije bila priključena) |
| 2026-12-14 | PM < 1 pravilo (`2026-12-14_01`) u `MinuteWindow::add()`; 4 nova Unity testa, test nula sada ima PM10 = 1 | ESP-IDF v5.5.6 (EIM): `tools/build.ps1 -Target esp32s3` prolazi, `pengy_c.bin` 1 075 120 B (74 % app particije slobodno), `minute_window.cpp` bez upozorenja; **31/31 testova u QEMU-u**. Upis na ploču nije rađen |
| 2026-12-14 | `sps30_diag` (`2026-12-14_02`): `main/sps30_probe.*`, SPS30 komande u drajveru, red ka `sampler`-u, `seq` u NVS-u, slanje izveštaja sa potvrdom brokera; 6 novih Unity testova (lažni senzor) | Build `esp32s3` (1 084 784 B, 74 % slobodno) i `esp32` (44 % slobodno) bez upozorenja; **37/37 testova u QEMU-u**. I2C komande (verzija, serijski broj, status, stop, reset, start, čišćenje) **nisu probane na pravom SPS30** |
| 2026-12-14 | **Prva prava ploča**: Rico (`pengy-wifi-rico-3e42`, ESP32-S3 N16R8, 16 MB flash / 8 MB PSRAM, CH343 na COM11), USB upis `2026-12-14_02` posle `erase-flash`; config iz MicroPython bekapa (`c3_mini/deploy/backup_COM11_rico_config_2026-12-14/`) uz novi Wi-Fi i `ota.manifest_url`. Napajanje sa USB-a računara, ploča na stolu | ~85 min (60 + 23 min, između dva namerna restarta): **0 padova, 0 brownout-a, 0 Wi-Fi/MQTT prekida**; minuti 81/81 na brokeru bez rupa (osim 2 minuta namernih restarta), `agg` 8/8, Sensor.Community 33/33 HTTP 201; interni heap stabilan (177 935 B na 5 uzastopnih periodičnih `diag`), SPS30 ~1600 čitanja / 0 grešaka; boot `diag` (`reset_reason`, `ota_0`, `valid`) i periodični `diag` stižu u `RawMqttMessages`; posle restarta MQTT za ~21 s, na brokeru LWT `offline` pa retained `online` |
| 2026-12-14 | Rico: komande preko brokera | `ping` → `diag kind=ping` za ~1 s. `sps30_diag observe` **na pravom SPS30**: firmware senzora 2.2, serijski broj, `status_before/after` raw 0, 10/10 okvira, 0 CRC grešaka; minut tokom probe poslat sa 10 umesto 20 uzoraka (kako je predviđeno). `restart`/`reset`/`clean` nisu probani |
| 2026-12-14 | Rico: BME280 na SDA 4 / SCL 5 | `bme280 begin: no response` na 0x76 i (privremenim configom) na 0x77, a SPS30 na istoj magistrali radi → **kvar hardvera** (modul/lem/kontakt); u bazi temperatura nestaje 14–15.11 još pod MicroPython-om. Firmware ponavlja `begin` na 30 s bez posledica; minuti idu samo sa PM-om |
| 2026-12-14 | Rico: zapažanja | S3 i reset preko EN pina prijavljuje kao `power_on` (`power_on` ≠ obavezno nestanak struje; brownout je poseban razlog). Backend upisuje i `cmd` poruke (sa tokenom) u `RawMqttMessages` i odbacuje ponovljene iste `status` poruke. Logovi: `c3_mini/deploy/rico-cpp-test-2026-12-14/` (nije u Git-u) |
| 2026-12-14 | Rico: OTA sa privatnog repozitorijuma (`ddaniel88/pengy` je tada bio privatan) | `accepted` → `failed` `manifest_http_404` za < 1 s; ploča nastavlja rad bez restarta. Uređaj preuzima manifest bez prijave, pa **repozitorijum sa izdanjima mora biti javan** (isto važi i za MicroPython `ota.latest_manifest_url`) |
| 2026-12-14 | Rico: **OTA `2026-12-14_02` → `_03`** (isti kod, nova verzija; `releases/esp32s3/` na `develop`, repozitorijum javan) | `accepted` → `downloading` (upis u `ota_1`) → `rebooting` za ~8 s; boot `_03` kao probni (`trial boot`), `reset_reason: software`, SPS30 `begin: ok`, MQTT posle ~21 s, `confirmed` posle 30 s; boot `diag`: `partition ota_1`, `ota_state valid`; minuti odmah nastavljaju |
| 2026-12-14 | Rico: **test povratka**: `_04` napravljen sa zakomentarisanim `send_boot_diag(now)` (izmena nije commit-ovana; slika privremeno objavljena u cbc32fd i povučena u e47174a) | OTA `_03` → `_04` u `ota_0`; probni boot radi normalno (minuti stižu), ali bez boot `diag`-a nema potvrde; posle 601 s `trial not confirmed in time, rolling back` → bootloader pokreće `_03` iz `ota_1`, boot `diag` `fw _03`, `ota_1`, `valid`. **Zapažanje:** povratak se ne prijavljuje posebnom `ota_status` porukom; vidi se samo po tome što posle `rebooting` stiže boot `diag` sa starom verzijom (rešeno u `2026-12-14_05`: `rolled_back`, red ispod) |
| 2026-12-14 | Rico: OTA kad je manifest jednak trenutnoj verziji | `accepted` → `up_to_date`, bez preuzimanja i restarta. Logovi OTA testa: `c3_mini/deploy/rico-cpp-test-2026-12-14/ota_*` |
| 2026-12-14 | Rico: `sps30_diag` **sve akcije na pravom SPS30** (`2026-12-14_03`), jedna sesija `observe` → `restart` → `reset` → `clean`, pa nova sesija `observe` + `cancel` | Sve četiri faze `complete` (izveštaj posle 28 / 64 / 64 / 72 s), svaka 10/10 okvira, 0 CRC grešaka, status registar 0 pre i posle; `stop_sent`, `reset_sent`, `cleaning_command_sent` + 40 s smirivanja; `cancel` → `observe` `cancelled`. Dok faza traje SPS30 izostaje iz minuta: na Ricu (bez BME280) minut sa < 3 uzorka se ne šalje (jedan minut kod `restart`), što je predviđeno |
| 2026-12-14 | `ota_status: rolled_back` + `ota_last_invalid` u boot diag-u (`2026-12-14_05`, ab83571): `request_id` i nova verzija u NVS tek pred restart u novu sliku; boot koji nije probni, a nađe zapis → `rolled_back` posle isporučenog boot diag-a, ponavljanje na 30 s, brisanje zapisa tek posle PUBACK-a | Build `esp32s3` i `esp32` bez upozorenja. Rico: OTA `_03` → `_05` → `confirmed` (prelaz sa starog NVS zapisa radi). Test povratka sa `_06` (bez boot diag-a, objavljen u 9a4bb7b, povučen u fd3cec9): posle 601 s povratak na `_05`, boot diag `ota_last_invalid: 2026-12-14_06`, 1 s kasnije `rolled_back` sa tačnim `request_id` i `detail`; posle `reboot` komande se **ne** ponavlja (zapis obrisan). Logovi: `c3_mini/deploy/rico-cpp-test-2026-12-14/sps30diag_rollback_*` |
| 2026-12-14 | Rico: **povratak posle pada pri startu** (scenario 2 iz A4): `_07` = `_05` sa `abort()` kao prvom naredbom u `app_main` (izmena nije commit-ovana; slika objavljena u 4a71098, povučena u 9408cca) | OTA `_05` → `_07` u `ota_1`; `_07` pada posle ~1 s, core dump upisan, **bootloader odmah pokreće `_05`** iz `ota_0` (jedan restart, bez petlje). `_05`: boot diag sa `ota_last_invalid: 2026-12-14_07` i `crash` (task `main`, backtrace), core dump obrisan posle prijave, pa `rolled_back` (`detail` `_07`, tačan `request_id`); minuti nastavljaju. Backtrace dekodiran `.elf`-om `_07` → `app_main` (`main.cpp`), a `.elf`-om `_05` daje pogrešno mesto: **dekodirati `.elf`-om verzije iz `ota_last_invalid`**. `reset_reason` je bio `software`, a ne `panic`: test slika ima 203 KB jer je kompajler posle `abort()` izbacio skoro sav kod, uključujući ESP-IDF kod za razlog reseta, pa je ostao razlog prethodnog (OTA) restarta; prava verzija koja padne ima taj kod. Logovi: `c3_mini/deploy/rico-cpp-test-2026-12-14/crash_*` |
| 2026-12-14 | `tools/ota_send.py` (samo standardna biblioteka) i [docs/UPUTSTVO_OTA.md](docs/UPUTSTVO_OTA.md) | Rico: provera bez slanja (javni manifest i `.bin` = lokalni), `--send` → `accepted` → `up_to_date` (izlaz 0), `--watch 70` prikazuje `minute`/`diag`/`status`, `--chip esp32` → 404 i ništa nije poslato (izlaz 1); token se ne ispisuje |
| 2026-12-15 | **Kowalski** (`pengy-wifi-kowalski-a9a4`, ESP32-S3 N16R8, CH343 na COM12): `erase-flash` i USB upis `2026-12-14_05` (`.bin` bajt po bajt isti kao objavljeni); config iz korisnikovog bekapa uz `ota.manifest_url` | Na stolu ~9 min: Wi-Fi, MQTT, minuti sa temperaturom (BME280 radi), redovi u `SensorReadings`, SC `X-Pin 1` i `X-Pin 11` HTTP 201 |
| 2026-12-15 | Kowalski na terasi: isti Xiaomi adapter (5 V / 2 A) i ručno pravljen kabl ~2,5 m kao pod MicroPython-om, kondenzator na ploči | 3 restarta za 8 min, svi `reset_reason: brownout` (10:27, 10:32, 10:34 lokalno), posle toga stabilno. MicroPython je na istom napajanju imao ~1 restart u nekoliko dana sa `reset_cause` 1 i rupom od ~1 min; MicroPython brownout prijavljuje isto kao paljenje, pa su to verovatno bili isti padovi napona, samo neprimećeni. **Zaključak: napajanje na granici**; preporuka adapter 12 V + buck modul (5 V) pored senzora |
| 2026-12-15 | Kowalski: od 10:39 do 11:05 (lokalno) bez Wi-Fi-ja, LED treptao crveno, **bez restarta**, dok ga korisnik nije ručno restartovao | Nije brownout (on uvek restartuje čip, a nijedan boot diag nije stigao). C++ nije imao gašenje i paljenje interfejsa kao MicroPython, a jedina zaštita bio je restart posle 30 min bez MQTT potvrde. Ispravljeno u `2026-12-15_08` |
| 2026-12-15 | `2026-12-15_08` (4a02077): čuvar Wi-Fi-ja (`logic/wifi_watchdog.*`), odbijen `esp_wifi_connect` više ne gubi sledeći pokušaj, `restart_by` u boot diag-u, `wifi_failed`/`wifi_iface_restarts`/`wifi_last_reason` u periodičnom | Build `esp32s3` (1 087 040 B) i `esp32` bez upozorenja; **43/43 testova u QEMU-u** (6 novih) |
| 2026-12-15 | Kowalski: **OTA `_05` → `_08`** (`tools/ota_send.py`, na terasi) | `accepted` → `downloading` → `rebooting` za 12 s, boot `_08` iz `ota_1`, `confirmed` posle ~35 s. Prvih 21 min: 0 Wi-Fi i MQTT prekida, SPS30 400/400, BME280 399/400, SC 16/16, heap stabilan. **Izgubljena 2 minuta** (11:24 i 11:25 lokalno), iako ih je ploča predala MQTT-u (`agg` `count: 7` za 7 mogućih minuta, `mqtt_dropped: 0`): zastoj mreže duži od 30 s, posle kog esp-mqtt briše nepotvrđene poruke (videti ograničenja). Poređenja radi, MicroPython je na istom mestu 7–14.12. isporučivao 97,9–99,9 % minuta dnevno |
| 2026-12-17 | Kowalski posle 48,5 h na `_08` (analiza baze) | 0 restarta, 0 Wi-Fi prekida, 2 MQTT prekida (oba oko 20:15 UTC), SPS30 58 200 / 0 grešaka, SC 2408/2408. Minuti u bazi: 15.12. 96,7 %, 16.12. 96,0 %, 17.12. (do 11 h) 99,2 %; svi `agg` imaju `count: 10`. U rupama backend više puta prima poruku sa `IsRetained`, dakle ponovo se pretplatio na broker. Na 16.12. su i dve rupe od 13–14 min bez MQTT prekida na uređaju, pa se **deo minuta gubi između brokera i servera**, ne na ploči. To verovatno važi i za 2 minuta od 15.12. iz reda iznad (retained poruka u 11:27 lokalno) |
| 2026-12-17 | `2026-12-17_09`: `mqtt_enqueued`, `mqtt_acked`, `mqtt_expired` u periodičnom `diag`-u (`CONFIG_MQTT_REPORT_DELETED_MESSAGES=y`) | Build `esp32s3` (1 087 424 B) i `esp32` bez upozorenja; `sdkconfig` se od `_08` razlikuje samo u toj opciji; **43/43 testova u QEMU-u**. Na ploči još nije proban |
| 2026-12-17 | Kowalski: **OTA `_08` → `_09`** (`tools/ota_send.py`, na terasi) | `accepted` → `downloading` → `rebooting` za 22 s, boot `_09` iz `ota_0`, `confirmed` 58 s od slanja. Prvi periodični `diag`: `mqtt_enqueued` 13 = `mqtt_acked` 13, `mqtt_expired` 0 (1 `status` + boot `diag` + 9 minuta + 1 `agg` + `ota_status`); 0 prekida, SPS30 200/200, SC 8/8. Minut 12:22 lokalno izostao zbog restarta, kako je i očekivano |
| — | OTA za `esp32` (devkit), dugo posmatranje (24–48 h; Kowalski na terasi od 2026-12-15) | **Nije provereno** |

Ovaj fajl je mesto za dalje beleške o C++ verziji; `../c3_mini` se ne menja.

## Poznata ograničenja i otvorena pitanja

- Provereno na dve S3 ploče: Rico (sto, USB računara) i Kowalski (terasa, terensko
  napajanje, od 2026-12-15). Dugo posmatranje tek počinje. ESP32 devkit nije proban.
- **Nepotvrđene MQTT poruke žive 30 s.** esp-mqtt briše poruku iz outbox-a ako je broker
  ne potvrdi za 30 s (`OUTBOX_EXPIRED_TIMEOUT_MS`, podrazumevano, nismo ga menjali). Zastoj
  mreže duži od toga, bez prekida veze, gubi te minute. `mqtt_dropped` ih ne broji, ali ih
  od `2026-12-17_09` broji `mqtt_expired` (uz `mqtt_enqueued` i `mqtt_acked`, da se vidi da
  li se poruka izgubila na uređaju ili između brokera i servera). Rok bi mogao da se produži
  na ~5 min preko `sdkconfig` (`CONFIG_MQTT_USE_CUSTOM_CONFIG` +
  `CONFIG_MQTT_OUTBOX_EXPIRED_TIMEOUT_MS`, 16 KB outbox-a je dovoljno). Nije hitno:
  MicroPython je gubio slično, a podaci 15–17.12. pokazuju da se deo minuta gubi na strani
  servera (videti LISTA_ZADATAKA, B8).
- Jedinica pritiska za SC (hPa kao do sada ili Pa) nije potvrđena.
- Config se menja samo preko USB-a (kao i do sada); nema daljinske izmene.
- Ako uređaj nema ispravan config, LED brzo trepće crveno i ništa se ne šalje.
- `retain: true` iz starih configa i dalje važi za `minute`/`agg` dok se ne promeni.
