# Pengy — analiza projekta i predlog refaktora (Claude)

Autor: Claude (Opus 5.5), 2026-11-26. Ovo je **samo analiza**: firmware, konfiguracija,
uređaji i Codex dokumenti nisu menjani. Codex dokumenti (`AGENTS.md`, `docs/*.md`)
pročitani su kao izvor istorije; ovaj fajl je odvojen i može se dopunjavati kasnije.

Pregledano stanje: grana `develop`, commit `d9b56cf`, `FIRMWARE_VERSION = 2026-11-13_01`.
Pogledana je i razlika prema lokalnoj grani `codex/ota-stability` (`2026-11-13_04`, radi na
Kowalskom). Brojevi linija u referencama važe za `develop` u tom commitu.

Oznake pouzdanosti:

| Oznaka | Značenje |
| --- | --- |
| **[KOD]** | Potvrđeno čitanjem koda u ovom repozitorijumu |
| **[IZVOR]** | Potvrđeno spoljnim izvorom (MicroPython izvor, Sensirion dokumentacija) |
| **[TEREN]** | Potvrđeno terenskim zapisom u Codex dokumentima |
| **[PROCENA]** | Zaključak iz koda, nije mereno na uređaju — treba proveriti |
| **[PREDLOG]** | Moj predlog, ne postojeće stanje |

---

## 0. Sažetak

1. **Glavni problem nije veličina `main.py`, nego model izvršavanja.** Sve radi u jednoj
   petlji koja blokira: minutno merenje drži petlju **~41 s od svakih 60 s** (SPS30 pa
   BME280, svaki 10 × `sleep(2)`), a mrežni pozivi (DNS, TCP, TLS, HTTP) imaju samo
   delimične rokove. Svaka nova zaštita od WDT-a dodala je sloj koda (stage markeri,
   TCP probe, retry, cooldown, buffer), pa je kod narastao na ~6400 linija firmware-a,
   od čega `main.py` 1454, a sama funkcija `main()` ~580 linija sa ~30 lokalnih stanja.
2. **Našao sam nekoliko konkretnih grešaka koje mogu da izazovu zastoj ili WDT reset**,
   nezavisno od refaktora (detalji u odeljku 3):
   - lokalni HTTP server (port 8080) može da zaglavi celu petlju do WDT reseta, i
     `/config` svakome na lokalnoj mreži vraća Wi-Fi lozinku, HiveMQ nalog i OTA token;
   - posle svakog **power-on/brownout** starta, SC raspored posle NTP skoka vrti petlju
     od ~5,9 miliona iteracija (procena: desetine sekundi blokade);
   - prvi `ts` posle power-on-a je iz 2000. godine, a NTP se posle toga nikad ponovo ne radi;
   - fajl buffer je zajednički za oba brokera i pravi duplikate `agg`/`diag` na primarnom.
3. **Šta je dobro i vredi zadržati:** OTA transakcija sa boot recovery-jem i probnim
   (trial) bootom, centralna PM politika (`pm_validation.py`), apstrakcija senzora,
   board profili, konfiguracija kroz JSON, 109 host testova i disciplina dokumentovanja.
4. **Preporuka:** preći na **C++ sa ESP-IDF-om** (ne Arduino core), sa jednom TLS vezom
   ka HiveMQ-u, bez sekundarnog brokera, sa OTA-om cele slike (A/B particije + automatski
   rollback u bootloaderu). Najjači razlog je OTA: jednom kad uređaji postanu nedostupni,
   OTA je jedina veza, a ESP-IDF rollback pokriva i pad, i zastoj, i lošu verziju runtime-a.
   **Vreme je bitno:** prelazak traži jedan USB upis po uređaju (nova particiona tabela),
   a pristup uređajima imaš sada, u ranoj fazi — kasnije će biti teže.
5. Ako ostaneš na MicroPython-u, refaktor je izvodljiv (plan u odeljku 7B), ali realno
   samo za **ESP32-S3 N16R8** (PSRAM). C3 je već pokazao da HiveMQ TLS ne staje u memoriju
   [TEREN]; klasični ESP32 bez PSRAM-a je rizičan iz istog razloga [PROCENA].

---

## 1. Šta sam pregledao

- Ceo izvršni firmware: `main.py`, `boot.py`, `ota_recovery.py`, `maintenance_handler.py`,
  `offline_buffer.py`, `pengy_diag.py`, `led_status.py`, `aqi_utils.py`, `setup.py`,
  `net/`, `umqtt/`, `ota/`, `sensors/` (svi drajveri i SPS30 dijagnostika), `uploader/`,
  `boards/`, maskiranu strukturu `config.json` (vrednosti lozinki/tokena nisu prepisivane).
- Codex dokumente: `AGENTS.md`, `PENGY_CONTEXT.md`, `ISSUES_AND_NEXT_STEPS.md`,
  `HISTORY_AND_DECISIONS.md`, `OTA_REVIEW.md`, `OTA_STABILITY_BRANCH_2026-11-13.md`,
  `RICO_OBSERVE_FAILURE_2026-11-14.md`, deo `IZVESTAJ_KOWALSKI_SKIPPER_2026-11-13.md`.
- Razliku `develop` ↔ `codex/ota-stability` za `main.py`.
- Host testove: `python -B -m unittest discover -s tests` → **109/109 prolazi** (2026-11-26).
- Spolja: MicroPython v1.27.0 `ports/esp32/modsocket.c` (ponašanje `accept()` i
  `setdefaulttimeout`) i Sensirion SEN5x ponašanje VOC algoritma posle Stop/Start.

Veličina izvršnog koda (bez testova/alata/deploy-a), u linijama:

| Deo | Linije |
| --- | --- |
| `main.py` | 1454 |
| OTA (`ota/`, `ota_recovery.py`, deo `boot.py`) | ~715 |
| Senzori (drajveri) | ~1000 |
| SPS30 istraživački kod (`sps30_diag/probe/capture/service`) | ~475 |
| MQTT (`net/`, `umqtt/`) | ~570 |
| SC + ostali uploaderi | ~470 |
| Setup AP, LED, dijagnostika, buffer | ~1070 |
| **Ukupno** | **~6400** |

---

## 2. Kako sistem danas radi

### 2.1 Tok

`boot.py` → `ota_recovery.boot_check()` (rollback ako trial nije potvrđen) → stari
`UPDATE_MAP` mehanizam → `main.py`: konfiguracija, WDT (120 s), Wi-Fi, senzori, MQTT slotovi
(primarni HiveMQ TLS + sekundarni test.mosquitto), SC uploader, HTTP server na 8080, pa
jedna `while True` petlja sa ~10 ručno pisanih tajmera.

### 2.2 Vremenska slika jednog minuta (S3 + SPS30 + BME280, `samples_per_min=10`) [KOD]

| Vreme od početka minuta | Šta se dešava | Petlja slobodna? |
| --- | --- | --- |
| 0 – 20 s | SPS30: 10 × (čitanje 60 B + `time.sleep(2)`) — `sensors/sps30.py:230` | ne |
| 20 – 40 s | BME280: 10 × (čitanje + `time.sleep(2)`) — `sensors/bme280.py:152` | ne |
| ~40 s | sanitizacija PM, LED, (prvi put: NTP) | ne |
| ~40,5 s | `sleep_ms(500)`, publish primarni pa sekundarni; svaki 10. minut i `agg` | ne |
| ostatak (~19 s) | petlja na ~0,4 s: Wi-Fi, LED, HTTP, diag, OTA `check_msg`, SC (kad dospe), flush | da |

`SensorManager.measure_minute_all()` (`sensors/manager.py:34`) poziva senzore **redom**, a
svaki ima svoj `sleep`. Sa SEN55 umesto SPS30 dolazi još 5 s zagrevanja i Stop na kraju.
Minut traje `max(60 s, trajanje svega)`; svaki mrežni zastoj pomera sledeće merenje.

### 2.3 Tokovi podataka

- MQTT `minute` (svaki minut), `agg` (proseci 10 minuta, broji se po merenjima, ne po satu),
  `diag` (boot + periodično 600 s), `sps30_raw` (samo Kowalski/lab), komande na `cmd/#`.
- SC: sopstveni prosek iz minutnih rezultata, prozor 145 s, dva POST-a (PM `X-Pin 1`,
  meteo `X-Pin 11`), unutrašnji retry 1× + spoljni `retry_max=2`.
- Fallback: RAM red minuta (30 stavki, po brokeru) + fajl `offline_buffer.jsonl` za ne-minutne.

---

## 3. Nalazi — konkretni problemi

Ozbiljnost je moja procena uticaja na **stabilnost udaljenog uređaja**.

### N1 — HTTP status server: blokira petlju i otkriva tajne (Visok) [KOD][IZVOR]

- `main.py:307-312`: posle `accept()` sledi `client.recv(512)` bez roka. U MicroPython
  v1.27.0 `accept()` novom socket-u postavlja `_socket_settimeout(sock, UINT64_MAX)`, tj.
  **beskonačno čekanje** [IZVOR]. Bilo koji uređaj na kućnoj mreži koji otvori TCP vezu na
  8080 i ništa ne pošalje (port skener, „pametni“ uređaj, polu-otvorena veza) zaustavlja
  celu petlju dok WDT ne resetuje ploču posle 120 s. Stage bi bio `STATUS_SERVER_HANDLE`.
- `main.py:327-329`: `GET /config` vraća ceo `config.json` — Wi-Fi lozinku, HiveMQ
  korisnika/lozinku, OTA token — bez ikakve provere. Uređaji stoje u tuđim kućnim mrežama.
- Usput: `accept` sa `settimeout(0.1)` dodaje do 100 ms svakoj iteraciji petlje.
- **Provera na lab ploči:** `nc <ip> 8080` (ili PowerShell `Test-NetConnection` uz držanje
  veze) bez slanja podataka → očekujem WDT reset posle ~120 s.
- **Predlog:** ukloniti server (ili bar `/config`); ako treba lokalni status, tek uz
  `settimeout` na prihvaćenom socket-u. Proveriti da li ga iko koristi.

### N2 — Minutno merenje blokira ~41 s (Visok, arhitekturni) [KOD]

Opisano u 2.2. Posledice: petlja je „gluva“ 2/3 vremena, LED treptanje i HTTP stoje, SC
i flush se guraju u preostalih ~19 s, a svaka mrežna sporost pomera minut. Nije greška u
užem smislu, ali je **koren** većine kasnijih zaštita.
**Predlog:** uzorkovati neblokirajuće — u svakoj iteraciji, ako je prošlo 2–3 s, pročitati
po jedan uzorak sa svakog senzora (I²C čitanje traje milisekunde), a na granici minuta
izračunati prosek. Nijedan `sleep` duži od ~100–300 ms u petlji.

### N3 — SC „catch-up“ petlja posle NTP skoka (Visok) [KOD][PROCENA]

- `main.py:1244-1245` postavlja `last_sc_ts = now_raw` ~20 s posle boota. Posle power-on-a
  (i brownout-a) RTC sat počinje od 2000-01-01, pa je `last_sc_ts` ≈ 20.
- Prvi NTP se radi tek u prvom minutnom merenju (`main.py:624`); sat skače na ~8,5·10⁸ s.
- Sledeći SC ciklus posle uspeha/odustajanja radi
  `while (now_raw - last_sc_ts) >= sc_interval_s: last_sc_ts += sc_interval_s`
  (`main.py:1292-1293` i `1303-1304`) → **~5,9 miliona iteracija** bez WDT feed-a.
- Procena trajanja na 240 MHz: desetine sekundi (nije mereno). Ispod 120 s WDT-a je
  verovatno, ali je u svakom slučaju velika blokada odmah posle svakog nestanka struje.
  Posle WDT/soft reseta RTC sat ostaje tačan, pa se ne ponavlja.
- **Provera:** u bazi tražiti `boot diag` sa `reset_cause=3` i `last_stage="IDLE"` nekoliko
  minuta posle boota sa `reset_cause=1`; na lab ploči izmeriti trajanje posle hladnog starta.
- **Predlog:** raspored praviti na monotonom satu (`time.ticks_ms()`), a ne na `time.time()`.

### N4 — Vreme i NTP (Srednji) [KOD][TEREN]

- Nema NTP-a na bootu; prvi put u `perform_minute_sampling()` (`main.py:624`), a payload
  koristi `now` uzet pre toga (`main.py:1052`, `626-629`). Posle power-on-a boot `diag` i
  prvi `minute` imaju `ts` iz 2000. godine. Codex je isto opazio na Ricu: „prvi MQTT ts
  nastao je pre NTP sinhronizacije“ [TEREN].
- `ensure_time_synced()` (`main.py:191-214`): kad je sat jednom postavljen, grana na
  `203-206` samo upiše `last_ntp_sync_ts` i vrati `True` — **NTP se više nikad ne poziva**.
  Posle WDT/OTA reseta (RTC sačuvan) NTP se ne poziva ni jednom. Drift je verovatno
  sekunde dnevno, ali raste do sledećeg nestanka struje.
- Svi tajmeri (Wi-Fi, diag, SC, minut, flush) računaju se iz `time.time()`, pa se svi
  „aktiviraju“ odjednom pri NTP skoku.
- `socket.setdefaulttimeout()` **ne postoji** u MicroPython ESP32 [IZVOR]; pozivi u
  `main.py:178`, `1265` i `net/mqtt_client.py:117`, `242` su tihi no-op (zbunjujuće).
- **Predlog:** NTP odmah posle Wi-Fi-ja, pre prvog slanja; ne slati merenja dok sat nije
  postavljen (ili slati bez `ts`); NTP ponoviti na ~6–12 h; raspored na `ticks_ms`.

### N5 — Mrežni pozivi bez gornje granice (Visok, istorijski uzrok WDT-a) [KOD][PROCENA]

- `net/mqtt_client.publish()` ima petlju `for _ in range(2)` (`:220`), a `connect_mqtt()`
  do `connect_retries` pokušaja (u configu **5**, `:139`), svaki sa DNS-om (bez roka),
  TCP connect-om (5 s), TLS handshake-om i čekanjem CONNACK-a (5 s po čitanju) + 400 ms.
  Najgori slučaj jednog publish-a je reda **jednog do dva minuta**, blizu WDT-a od 120 s.
- DNS (`getaddrinfo`) u MicroPython-u nema podesiv rok i poziva se na više mesta
  (`_tcp_probe`, `MQTTClient.connect`, `wait_for_network_ready` pre svakog SC slanja).
- TCP probe otvara dodatnu vezu pre svake prave konekcije (dupli DNS + TCP).
- **Predlog:** jedan pokušaj konekcije po prolazu petlje, eksponencijalni backoff u
  rasporedu (npr. 15 s → 5 min), nikakve unutrašnje petlje ponavljanja.

### N6 — Fajl buffer je zajednički za oba brokera (Srednji) [KOD]

- `net/mqtt_client.py:296-300`: svaki neuspeh ne-minutne poruke (npr. `agg` ili `diag` na
  sekundarnom) upisuje se u **jedan** fajl bez oznake brokera.
- `main.py:757-776`: flush ide redom kroz brokere; primarni prvi isprazni fajl i
  **ponovo pošalje** `agg`/`diag` koji je već uspešno primio. Ista greška je ranije
  ispravljena samo za RAM red minuta (Codex `2026-11-06_03`), ne i za fajl.
- Flush fajla ne poštuje cooldown brokera (`main.py:770` vs `780`) → pri ugašenom brokeru
  pokušaj konekcije na svakih 30 s.
- Uz nove prioritete (gubitak 1–2 poruke je prihvatljiv) preporuka je ukloniti oba
  buffera; ako ostane nešto, samo mali RAM red za `agg`.

### N7 — Sekundarni broker test.mosquitto.org (Srednji) [KOD][TEREN]

- U Codex zapisima sekundarni broker više puta „nije uspostavio vezu“ (`IndexError` pre
  CONNACK-a) [TEREN]. Svaki takav pokušaj troši vreme u istoj petlji.
- Javni broker: svako može da čita i **da objavljuje** na iste topic-e (lažni podaci ako
  ih neki potrošač uzima odatle). Komande su trenutno samo na primarnom, ali ako se
  primarni isključi, sekundarni postaje OTA slot (`allow_ota_commands: true`) i token bi
  putovao otvoreno.
- Ti si rekao da ti nije bitan. **Predlog:** ukloniti ga potpuno — nestaje „dual broker“
  logika, RAM red po brokeru, dva puta za konekciju OTA slota.

### N8 — Nema „poslednje linije odbrane“ za mrežu (Srednji) [KOD]

- Izuzeci koji nisu `OSError` (npr. `MemoryError` u TLS handshake-u — viđeno na C3
  [TEREN]) hvataju se u `connect_mqtt` i vraćaju `None`; uređaj tako može **neograničeno
  dugo** biti bez veze, a da WDT nikad ne okine (petlja radi).
- **Predlog:** jedno jednostavno pravilo: ako nema nijednog uspešnog MQTT publish-a
  N minuta (npr. 30), restart. Zamenjuje više složenih zaštita.

### N9 — MQTT keepalive = 0, bez LWT-a, retain na svemu (Nizak/Srednji) [KOD]

- `connect_mqtt()` ne prosleđuje `keepalive` (`net/mqtt_client.py:140-148`) → 0. Broker
  ne zna kad je uređaj nestao; poluotvorena veza se otkriva tek kad TCP odustane, a QoS 0
  publish do tada „uspeva“ u lokalni buffer.
- Primarni ima `retain: true` → svaki `minute`/`agg`/`diag` je retained. Potrošač koji se
  ponovo pretplati dobija poslednju poruku svakog topic-a još jednom (proveriti da li DB
  piše duplikate).
- **Predlog:** keepalive ~60–120 s, Last Will `…/status = offline` (retained) i
  `online` posle konekcije — besplatna detekcija ko je živ; retain isključiti za merenja.

### N10 — Bezbednost (Srednji) [KOD]

- `reboot` komanda ne traži token (`maintenance_handler.py:75-76`, `170-173`).
- TLS bez provere sertifikata: `umqtt/simple.py:75-79` + `ssl_params` samo sa
  `server_hostname` (`net/mqtt_client.py:147`); OTA manifest preko `urequests` takođe.
  Integritet OTA-a se oslanja na SHA-256 iz manifesta, a manifest stiže preko TLS-a koji
  ne proverava server → napadač sa MITM pozicijom mogao bi da podmetne kod. Mala
  verovatnoća, veliki uticaj.
- `/config` (N1), `admin_pin` podrazumevano jednostavan, setup AP sa fiksnom lozinkom.
- Repo je javan; prema ranijoj beleški (2026-10-16) u istoriji su bile prave tajne —
  proveriti da li su lozinke/token rotirani.
- **Predlog:** token i za `reboot`; u ESP-IDF-u uključiti proveru sertifikata (ugrađeni
  CA bundle) i za MQTT i za OTA; opciono potpisane OTA slike.

### N11 — Otpornost boota (Srednji) [KOD]

- WDT se uključuje tek u `main()` posle čitanja configa (`main.py:914`); izvan OTA trial-a
  `boot.py` ga ne uključuje. Greška pri importu u `main.py` (top-level importi nisu u
  `try`) ostavlja ploču u REPL-u **zauvek**.
- Ako `config.json` nedostaje ili je neispravan → setup AP 180 s → `run_setup_mode()` se
  vrati (`setup.py:436`) → `main()` se završi → ploča stoji bez reseta.
- `boot.py:8-47`: stari `UPDATE_MAP` mehanizam (kopira `update_*.py` preko modula) radi
  pri svakom bootu, van OTA transakcije (Codex grana `.04` ga blokira).
- **Predlog:** WDT uvek uključiti u `boot.py`; posle setup timeout-a `machine.reset()`.

### N12 — LED pin 48 je hardkodiran (Srednji za ESP32/C3) [KOD][PROCENA]

`led_status.py:5,11` pravi `NeoPixel(Pin(48))` pri importu. Klasični ESP32 (GPIO 0–39) i
C3 (GPIO 0–21) nemaju GPIO 48 → `ValueError` pri `import led_status` → `main.py` se ne
pokreće (vidi N11). Na `develop` kodu, dakle, samo S3 realno radi. Pin pripada board profilu.

### N13 — Dijagnostika stage markerima je skupa (Nizak) [KOD]

`pengy_diag.set_stage()` (`pengy_diag.py:89-96`) na svaki poziv čita RTC memoriju, radi
`ujson.loads`, menja dict i radi `ujson.dumps` + upis. U kodu ima **126** takvih poziva;
jedna iteracija petlje ih ima desetine, publish još desetak. To je stalno alociranje i
fragmentacija heap-a zbog alata za istragu. RTC nije flash, pa nema habanja.
**Predlog:** jedan kratak marker (bajt/kratki string) na granicama modula; u ESP-IDF-u
`RTC_NOINIT` promenljiva + `esp_reset_reason()` + core dump.

### N14 — Senzorski drajveri (Srednji) [KOD][IZVOR]

- **SEN55** se zaustavlja posle svakog minuta (`sensors/sen55.py:220`) i ponovo pokreće
  sa 5 s zagrevanja. Sensirion: VOC algoritam se pri svakom Start-u vraća na početne
  vrednosti, pa VOC indeks nikad ne stigne da se stabilizuje [IZVOR]. Isto važi za NOx.
  SEN55 treba da meri neprekidno.
- SEN55 `fallback_to_last` (`:226`) vraća **staro** merenje kao novo kad ciklus ne uspe —
  suprotno pravilu „ne izmišljati podatke“; tako se maskira kvar.
- **Nazivi polja nisu isti među senzorima**: SPS30 `pm1/pm2_5/pm4/pm10`, SEN55
  `pm1_0/pm2_5/pm4_0/pm10`, SDS011 `pm25/pm10`. Zato postoje liste aliasa po celom kodu
  (`pm_validation.py`, `main.py:_sc_pick`). Ako dva senzora daju isto polje (SEN55 i BME280
  temperatura), `result.update()` (`sensors/manager.py:48`) tiho uzima poslednji po redu.
- SC meteo: `data.get("temperature") or data.get("temp")` (`uploader/sensor_community.py:216`)
  odbacuje tačno 0.0 °C / 0 % (sitno, ali isti tip greške kao ranije PM nule).

### N15 — Struktura i višak koda (Srednji za čitljivost) [KOD]

- `main()` ~580 linija, ~30 lokalnih stanja, ~10 ručnih tajmera, dva odvojena puta za
  konekciju OTA slota (probe u petlji i connect-on-demand u publish-u), poziv privatne
  metode senzora iz `main.py` (`sensor._capture_call(...)`, `main.py:1333`).
- Dupliran kod: `_tcp_probe`, `_wifi_kick`, `_errno`, `_is_network_not_ready` u
  `net/mqtt_client.py` i `uploader/sensor_community.py`; prosek sa trimovanjem u svakom drajveru.
- Mrtav ili zaostao kod: `PengyApiUploader` (samo ispisuje ceo payload), `ExternalManager`,
  `ota_manager._activate_all_files`, `start_update_from_manifest`,
  `_total_size_from_manifest`, LED `set_boot/set_ok/set_measuring/set_uploading`,
  `uploader/pengy_api.py.ota`, runtime fajlovi `ota_state.json`/`ota_manifest.json` u izvoru,
  `wifi_login.html` (74 KB, nigde se ne koristi, a `upload.ps1` ga kopira na ploču).
- Kod vezan za konkretne uređaje: `sensors/sps30_capture.py` ima hardkodirane UID-ove
  Kowalskog i lab ploče. Istraživački SPS30 kod (~475 linija + komande) je opravdan za
  istragu, ali ne pripada jezgru firmware-a.
- **Raspršene verzije:** `develop` `.01`, Kowalski `.04` sa grane `codex/ota-stability`,
  Rico `.07`, Skipper probni `.05–.08`; u Git je dodato 576 fajlova, od čega veliki deo
  kopije celog izvora u `deploy/*/source/` (iako je `deploy/` u `.gitignore`). Teško je
  reći „šta je stvarno na uređaju X“. Novi kod treba da ima **jednu granu i jednu verziju**,
  a razlike među uređajima samo kroz config.

### N16 — Sitnice [KOD]

- `ota_state.mark_successful()` piše flash pri svakom bootu (`main.py:990-991`).
- `agg` prozor broji merenja, ne vreme; posle zastoja `agg` pokriva više od 10 minuta.
- Safe mode posle WDT-a ne blokira sve mrežne pozive (Codex je to već zabeležio).

---

## 4. Zašto je kod narastao

Svaki terenski incident (WDT u SC POST-u, MQTT zastoj, `-202`, duplikati, PM nule/skokovi)
rešavan je **malom lokalnom zaštitom** u istoj blokirajućoj petlji: TCP probe, kraći retry,
cooldown, stage marker, buffer, sanitizacija na više mesta. Svaka izmena je bila razumna,
ali zajedno daju kod koji se ne može čitati bez agenta. Uz stari prioritet „ne izgubiti
poruku“ dodati su i redovi za ponovno slanje, sa svojim greškama (N6).

Novi prioriteti (stabilnost > svaka poruka, jednostavnost, OTA) dozvoljavaju da se većina
tih slojeva **ukloni**, ali samo ako se promeni model izvršavanja (ništa ne blokira dugo,
raspored na monotonom satu, jedan broker, jedno pravilo za oporavak).

---

## 5. Ciljna arhitektura (važi i za MicroPython i za C++) [PREDLOG]

### 5.1 Principi

1. **Monotoni sat za raspored** (`ticks_ms` / `esp_timer`), realni sat samo za `ts` u
   poruci. NTP odmah posle Wi-Fi-ja i ponovo na ~6–12 h.
2. **Ništa ne blokira duže od nekoliko sekundi.** Senzori se uzorkuju po jedan uzorak na
   2–3 s; minut se zatvara na granici minuta (poravnato po satu: `12:34:00`).
3. **Jedan broker** (HiveMQ, TLS), jedna trajna veza, keepalive, LWT `status`
   online/offline. Bez sekundarnog brokera.
4. **Best effort:** jedan pokušaj slanja; ako nema veze, poruka se odbacuje (najviše mali
   RAM red za `agg`). Nema fajl buffera.
5. **Jedno pravilo oporavka:** hardverski/task WDT za zastoj + „nema uspešnog publish-a
   30 min → restart“ za mrežu. Bez TCP probe-a, bez unutrašnjih retry petlji.
6. **OTA je najvažnija funkcija** i gradi se prva: probni boot, potvrda tek posle uspešne
   MQTT veze i publish-a, automatski povratak inače.
7. **Dijagnostika jednostavna i jeftina:** boot poruka sa razlogom reseta, verzijom,
   poslednjim markerom i (u C++) sažetkom core dump-a; periodično heap/RSSI/uptime.
8. **Razlike među uređajima samo kroz config**, ne kroz UID u kodu. Istraživački alati
   (SPS30 raw/probe) kao opcioni modul koji se uključuje komandom ili configom.
9. **Spoljni format MQTT poruka ostaje isti** (ili se namerno verzioniše), jer ga čita
   tvoj C3 server i baza. Unutra jedan kanonski skup naziva polja; preslikavanje na
   postojeće nazive na izlazu.

### 5.2 Raspored (sve konfigurabilno)

| Posao | Period | Napomena |
| --- | --- | --- |
| Uzorak sa svakog senzora | 2–3 s | jedan I²C/UART read, bez `sleep` |
| `minute` | 60 s, poravnato po satu | prosek uzoraka (trim kao sad), PM politika 0..1000 ista |
| `agg` | 10 min, poravnato (`:00`, `:10`…) | iz minutnih rezultata |
| Sensor.Community | 145 s | prosek uzoraka u prozoru; jedan pokušaj, bez spoljnog retry-a |
| `diag` periodični | 10 min | heap, RSSI, uptime, broj neuspeha |
| NTP | boot + 6–12 h | ne blokira duže od par sekundi |
| MQTT reconnect | backoff 15 s → 5 min | jedan pokušaj po prolazu |
| Restart zbog mreže | 30 min bez uspešnog publish-a | jedno pravilo |

### 5.3 Skica glavne petlje (MicroPython varijanta, samo ilustracija dizajna)

```text
while True:
    wdt.feed()
    now = ticks_ms()
    net.tick(now)            # Wi-Fi/MQTT stanje: jedan korak, nikad petlja pokušaja
    sampler.tick(now)        # ako je prošlo 2 s: po jedan uzorak sa svakog senzora
    if minute_due(now):  publish_minute(sampler.close_minute())
    if agg_due(now):     publish_agg()
    if sc_due(now):      sc.send_once(sampler.window_avg())
    if diag_due(now):    publish_diag()
    commands.tick()          # check_msg; OTA/reboot/config zahtev
    health.tick(now)         # 30 min bez publish-a -> reset; OTA trial potvrda
    led.tick(now)
    sleep_ms(100)
```

Svaka linija je jedna funkcija u svom modulu; u `main.py` ostaje ~100–150 linija.

### 5.4 Šta zadržati iz postojećeg koda

- Ideju OTA transakcije (`ota_recovery.py`): journal, trial boot, potvrda posle MQTT-a,
  rollback posle 2 neuspešna boota, zaštićeni fajlovi. U C++ ovo radi ESP-IDF bootloader.
- `pm_validation.py` pravilo (cela PM grupa van 0..1000 se izostavlja, bez klampovanja).
- SPS30 parser sa CRC-om, BME280 kompenzacija, SDS011 parser okvira (kao referenca za port).
- Board profile, `config.json` strukturu (uz čišćenje), SC format (P0/P1/P2/P4, X-Pin 1/11).
- Host testove kao specifikaciju ponašanja (PM politika, OTA scenariji).

### 5.5 Šta izbaciti

Sekundarni broker, RAM i fajl buffer, TCP probe, `_wifi_kick`, unutrašnje retry petlje,
SC dvostruki retry, većinu stage markera, HTTP status server (ili bar `/config`),
`PengyApi`/`ExternalManager` dok API ne postoji, `boot.py` `UPDATE_MAP`, setup AP-a sa
74 KB HTML-om (zameniti jednostavnijim ili provisioning-om preko USB/BLE), UID-ove u kodu.

---

## 6. MicroPython ili C/C++

### 6.1 Poređenje

| Kriterijum | MicroPython (refaktor) | C++ / ESP-IDF |
| --- | --- | --- |
| OTA | Samo `.py` fajlovi; runtime (MicroPython, ESP-IDF, TLS biblioteka) se ne može ažurirati daljinski; recovery je naš kod u `boot.py` | Cela slika, A/B particije, **bootloader rollback** ako nova verzija ne potvrdi da je zdrava; pokriva i pad, i zastoj, i loš runtime |
| Razlog reseta | `machine.reset_cause()` spaja power-on i **brownout** u kod 1 | `esp_reset_reason()` razlikuje brownout, power-on, task WDT, panic… |
| Dijagnostika pada | RTC JSON markeri | Core dump u flash particiju sa backtrace-om, slanje posle boota |
| Memorija / TLS | Na C3 HiveMQ TLS pada (MemoryError, ~23 KB slobodno u IDF heap-u) [TEREN]; ESP32 bez PSRAM-a rizičan | esp-mqtt + TLS radi na C3 i klasičnom ESP32; memorija predvidiva |
| MQTT | `umqtt.simple`, blokirajuće, ručno oporavljanje | esp-mqtt u svom tasku: reconnect, keepalive, LWT, QoS1 ugrađeni |
| Rokovi (DNS/TLS/HTTP) | DNS bez roka; delimično kontrolisano | Svi pozivi imaju rokove; blokirajući posao ide u poseban task |
| Provera sertifikata | Ručno, retko se radi | Ugrađeni CA bundle, jedna opcija |
| Brzina razvoja | REPL, upload fajla, brz ciklus | Kompajliranje i flash (~30–60 s), bez REPL-a |
| Čitljivost | Python je kraći | Duži kod, ali jasni moduli/klase; C++ je blizak C#-u |
| Postojeća investicija | 6400 linija, testovi, proveren OTA put na terenu | Prepisivanje; Sensirion ima zvanične C drajvere (SPS30, SEN5x), Bosch za BME280 |
| Prelazak terenskih uređaja | Ide preko postojećeg OTA-a | **Jednom USB po uređaju** (nova particiona tabela); posle toga sve preko OTA-a |

Napomena iz Codex istorije: „isti blokirajući tok može ostati problem i u drugom jeziku“ —
tačno. Promena jezika sama ne pomaže; pomaže model iz odeljka 5 koji ESP-IDF prirodno
podržava (taskovi, događaji, ugrađeni MQTT/OTA).

### 6.2 Preporuka

**C++ na ESP-IDF-u** (preko PlatformIO `framework = espidf` ili zvanične ESP-IDF VS Code
ekstenzije), ne Arduino core: Arduino dolazi sa unapred prevedenim podešavanjima, a nama
trebaju kontrolisane opcije (rollback u bootloaderu, core dump, CA bundle, task WDT).
C++ (klase kao interfejsi, bez izuzetaka i šablonske magije) ti je bliži zbog C#-a.

Razlozi po tvojim prioritetima:

1. **OTA i nedostupni uređaji** — rollback koji ne zavisi od našeg Python koda i koji može
   da ažurira i sam runtime. Ovo je odlučujuće.
2. **Stabilnost** — mreža u svom tasku; merenje i SC ne mogu međusobno da se blokiraju;
   brownout se vidi kao brownout.
3. **Ploče** — S3 N16R8 i klasični ESP32 devkit (pa i C3) rade TLS bez borbe za memoriju.
4. **Jednostavnost** — veliki deo današnjeg koda (probe, retry, buffer, markeri) jednostavno
   ne mora da postoji jer ga pokrivaju esp-mqtt, esp_https_ota i task WDT.

Kada **ne** bih prelazio: ako nemaš vremena za ~nekoliko vikenda učenja ESP-IDF-a i
nekoliko nedelja lab testiranja, ili ako planiraš samo S3 i ne želiš USB obilazak uređaja.
Tada je MicroPython refaktor (7B) razuman put.

### 6.3 Particije [PREDLOG]

- S3 N16R8 (16 MB): `nvs`, `otadata`, `phy_init`, `ota_0` 4 MB, `ota_1` 4 MB, `coredump`
  64 KB, `storage` (LittleFS za config) ostatak.
- ESP32 devkit (najčešće 4 MB): `ota_0`/`ota_1` po ~1,8 MB, `coredump`, mali `storage`.
  C++ firmware sa TLS/MQTT/HTTP realno je ~1–1,3 MB, staje.

### 6.4 Grubi raspored taskova (C++) [PREDLOG]

| Task | Posao |
| --- | --- |
| `app_main` | config, Wi-Fi, SNTP, start ostalih; posle boota proveri zdravlje i označi OTA sliku validnom |
| `sensor_task` | uzorak na 2 s sa svih senzora, zatvaranje minuta, rezultat u red (queue) |
| `main/publisher` | čita red, `minute`/`agg`/`diag` preko esp-mqtt (neblokirajuće), SC prozor |
| `sc_task` | na 145 s jedan HTTP POST par sa rokom 5 s; može da blokira bez uticaja na ostale |
| `ota_task` | pokreće se na komandu; esp_https_ota, status na `ota_status` |
| esp-mqtt (ugrađen) | konekcija, keepalive, LWT, komande → red komandi |

### 6.5 Ploče u C++: S3 N16R8 i ESP32 devkit (dopuna 2026-11-26)

Obe ploče su ESP-IDF podržane. Isti izvorni kod se kompajlira dva puta (`esp32s3` i
`esp32`), dobijaju se **dva binarna fajla**. OTA manifest mora imati poseban URL po čipu;
ESP-IDF pri OTA upisu proverava ID čipa u zaglavlju slike i odbija pogrešnu sliku [PROCENA:
proveriti na lab ploči testom sa pogrešnim binarom].

| | ESP32-S3 N16R8 | ESP32 devkit (najčešće WROOM-32, 4 MB, bez PSRAM-a) |
| --- | --- | --- |
| Flash / OTA | 16 MB, dva OTA slota po 4 MB, puno mesta | 4 MB: **sopstvena particiona tabela** sa dva slota po ~1,8 MB; podrazumevani IDF slotovi od 1 MB su pretesni |
| RAM | 512 KB + 8 MB PSRAM; PSRAM uključiti u konfiguraciji (octal režim) | 520 KB SRAM; posle Wi-Fi-ja ostaje dovoljno za MQTT TLS i SC/OTA HTTPS (~40 KB po TLS vezi) |
| Pinovi koje ne koristiti | GPIO 35–37 (zauzima octal PSRAM) | GPIO 6–11 (flash), 34–39 samo ulaz; SDA 4 / SCL 5 su u redu |
| RGB LED | NeoPixel na ploči (GPIO 48; na nekim revizijama 38) | obično samo plava LED na GPIO 2; RGB samo kao spoljni WS2812 |
| Pre prelaska proveriti | — | stvarnu veličinu flash-a i da li ima PSRAM (`esptool flash_id` na lab pločici) |

---

## 7. Plan rada [PREDLOG]

### 7A. Ako se ide na C++ / ESP-IDF (preporuka)

0. **Odmah, pre bilo kog koda:** odgovoriti na pitanja iz odeljka 9; izvući podatke iz
   baze (odeljak 8) da imamo osnovicu za poređenje stabilnosti pre/posle.
1. **Kostur + OTA prvo** (lab S3, COM12): Wi-Fi, SNTP, esp-mqtt ka HiveMQ (TLS sa proverom
   sertifikata), LWT, boot `diag` sa `esp_reset_reason()`, OTA sa rollback-om i potvrdom
   posle MQTT publish-a. Testirati: dobra verzija, verzija koja pada pri bootu, verzija koja
   se zaglavi, verzija bez mreže, prekid struje tokom preuzimanja.
2. **Senzori:** SPS30 (neprekidno merenje), BME280, zatim SEN55 (neprekidno, bez Stop-a) i
   SDS011. Isti spoljni MQTT format kao danas; PM politika ista.
3. **`minute`/`agg`/SC** po rasporedu iz 5.2.
4. **Dijagnostika:** core dump sažetak, heap minimumi po tasku, brojači neuspeha.
5. **Soak test** na lab ploči 1–2 nedelje (uključujući isključivanje rutera i struje).
6. **Pilot:** jedan terenski uređaj pri sledećem fizičkom pristupu (USB upis, bekap starog
   stanja kao do sada), zatim ostali. Stari MicroPython uređaji rade dok ne dođe red na njih.

Gruba procena: faze 1–4 nekoliko vikenda, plus vreme soak testa. Procena je nesigurna
dok ne vidimo koliko ti ESP-IDF ide.

### 7B. Ako se ostaje na MicroPython-u (samo S3 N16R8)

Redosled po koristi; svaki korak je mala, zasebno testirana i OTA-isporučiva verzija:

1. Ispravke bez promene arhitekture: N1 (server/`/config`), N3 i N4 (raspored na
   `ticks_ms`, NTP na bootu i periodično), N11 (WDT u `boot.py`), token za `reboot`.
2. Ukloniti sekundarni broker, RAM/fajl buffer, TCP probe i unutrašnje retry petlje;
   uvesti keepalive, LWT i pravilo „30 min bez publish-a → restart“.
3. Neblokirajuće uzorkovanje (`sampler.tick`), minut poravnat po satu.
4. Razbiti `main.py` na module: `app.py` (petlja), `net.py`, `publisher.py`, `sampler.py`,
   `sc.py`, `commands.py`, `health.py`, `led.py`; drajveri samo čitaju jedan uzorak.
5. Izbaciti mrtav kod i UID-ove iz koda; SPS30 istraživanje kao opcioni modul.
6. Jedna grana, jedna verzija, manifest iz stvarnih fajlova.

Ograničenja koja ostaju: OTA samo za `.py`, nema razlike brownout/power-on, DNS bez roka,
C3 i ESP32 bez PSRAM-a nisu realne mete za HiveMQ TLS.

---

## 8. Podaci iz baze koji bi pomogli

Tvoj C3 server upisuje MQTT poruke ~10 dana. Ovi upiti bi dali osnovicu (po uređaju):

1. **Restarti:** sve `diag` sa `kind="boot"` — `ts`, `fw`, `reset_cause`, `last_stage`,
   `last_stage_ms`, `prev_crash`. Broj po danu, po kodu i po fazi.
2. **Hipoteza N3:** boot sa `reset_cause=3` i `last_stage="IDLE"` u roku od ~5 min posle
   boota sa `reset_cause=1`.
3. **Hipoteza N1:** bilo koji WDT boot sa `last_stage="STATUS_SERVER_HANDLE"`.
4. **Razmaci minuta:** razlika susednih `minute.ts`; raspodela (60 s očekivano, > 90 s
   znači zastoj ili preskočen minut).
5. **Vreme pre NTP-a:** broj poruka sa `ts < 1000000000` (2001. godina).
6. **Duplikati:** isti (`device`, `topic`, `ts`) više puta — posebno `agg`/`diag` (N6) i
   posle ponovnog subscribe-a servera (retain, N9).
7. **Memorija:** `mem_free`/`mem_alloc` iz periodičnog `diag` tokom jednog dugog rada (trend
   pada = curenje/fragmentacija).
8. **Mreža:** `wifi_fail_count`, `rssi`, `net_op`/`net_errno` raspodela.
9. **Odakle server čita:** samo HiveMQ ili i test.mosquitto? Ako samo HiveMQ, sekundarni
   broker je čist trošak.

Dovoljan je CSV/JSON izvoz; ne treba slati lozinke ni config.

---

## 9. Otvorena pitanja

1. Koliko uređaja je na terenu i sa kojim pločama/senzorima? (Poznato: Rico S3+SPS30+BME280,
   Kowalski S3+SPS30+BME280, Skipper C3+SEN55 — pauziran.) Planiraš li još neke?
2. Da li format MQTT poruka (nazivi polja, topic-i) mora ostati isti zbog baze/servera?
3. Da li iko koristi lokalnu stranicu na portu 8080?
4. Da li je OTA token isti za sve uređaje? Da li su ranije procurele lozinke rotirane?
5. Da li ti treba daljinska promena konfiguracije? Danas je `config.json` zaštićen od OTA-a
   i nema komande za njega — promena traži USB. (Ako da: samo bezbedna polja, sa automatskim
   vraćanjem ako uređaj ne ostvari MQTT vezu.)
6. Odluka: C++/ESP-IDF sada (dok imaš pristup uređajima) ili MicroPython refaktor?
7. Da li SC prihvata običan HTTP (bez TLS-a)? Smanjio bi trošak dva TLS handshake-a na
   145 s; nisam našao zvaničnu potvrdu, proveriti jednim probnim POST-om.
8. Ekran (OLED/TFT) i sopstveni API — da li ulaze u prvu verziju? Preporuka: ne.

---

## 10. Izvori

- MicroPython v1.27.0 `ports/esp32/modsocket.c` — `socket_accept()` postavlja
  `_socket_settimeout(sock, UINT64_MAX)`; modul nema `setdefaulttimeout`:
  <https://github.com/micropython/micropython/blob/v1.27.0/ports/esp32/modsocket.c>
- Sensirion SEN5x — VOC algoritam se resetuje pri svakom Start-u; postoji čuvanje stanja:
  <https://docs.nanoframework.net/devices/Iot.Device.Sen5x.Sen5xSensor.html>,
  datasheet: <https://cdn.sparkfun.com/assets/b/0/3/c/0/Sensirion_Datasheet_Environmental_Node_SEN5x.pdf>
- Sensor.Community API (endpoint, bez sopstvenog timestamp-a):
  <https://worker-github.shheric.workers.dev/opendata-stuttgart/meta/wiki/EN-APIs>
- MicroPython reset kodovi (power-on i brownout = 1): videti referencu u
  `docs/ISSUES_AND_NEXT_STEPS.md`.

---

## Dnevnik ovog dokumenta

| Datum | Šta | Provereno |
| --- | --- | --- |
| 2026-11-26 | Prva analiza celog projekta i predlog refaktora | Čitanje koda `develop@d9b56cf`, 109/109 host testova, spoljni izvori iz odeljka 10; ništa nije pokretano na uređaju |
| 2026-11-26 | Dopuna 6.5: S3 N16R8 i ESP32 devkit u C++ (particije, RAM, pinovi) | Iz poznavanja ESP-IDF-a; ništa nije pokretano na uređaju |
