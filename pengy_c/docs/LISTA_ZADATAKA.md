# Pengy: lista zadataka

Nastala 2026-11-26 iz [poređenja Python i C++ verzije](POREDJENJE_PYTHON_I_CPP.md) i
tehničke dokumentacije obe verzije. Ovde je sve što je dobro uraditi i što nedostaje.

**Kako se koristi:**
- štikliraj stavku u pregledu kad je gotova;
- u tabeli na dnu upiši datum i šta je provereno;
- detalji svake stavke su ispod pregleda.

Oznake:
- 🔒 treba tvoje odobrenje (uređaj, brisanje, push, slanje komandi);
- 🧭 treba tvoja odluka;
- 🔧 izmena koda.

## Pregled

### A. Pre prelaska terenskih uređaja na C++ (ovim redom)

- [x] **A1** 🔒 Prvi upis C++ firmware-a na lab S3 (COM12)
  (2026-12-14 urađeno na Ricu, COM11, umesto na lab ploči)
- [ ] **A2** Posmatranje lab ploče 24–48 h, uz test prekida Wi-Fi-ja i brokera
  (2026-12-14: Rico ~85 min bez greške; od 2026-12-15 Kowalski na terasi, terensko
  napajanje; dugo posmatranje i testovi prekida otvoreni)
- [x] **A3** 🧭🔒 Odluka gde se objavljuju OTA izdanja, pa normalan OTA na lab ploči
  (2026-12-14: `pengy_c/releases/` na `develop`, repozitorijum javan; OTA na Ricu `confirmed`)
- [x] **A4** 🔒 Namerni rollback na lab ploči (dva scenarija)
  (2026-12-14 na Ricu: scenario 1 dva puta, scenario 2 sa `_07`; oba uspešna)
- [x] **A5** 🔧 Prijava rollback-a (`ota_status: rolled_back`)
  (2026-12-14, `2026-12-14_05`; provereno na Ricu)
- [ ] **A6** 🔧 SPS30: daljinsko čišćenje, status u boot diag-u, test dekodiranja
  (delimično 2026-12-14: `sps30_diag` sa čišćenjem i statusom na zahtev, sve akcije
  provereno na pravom SPS30 na Ricu; status u boot diag-u i test dekodiranja otvoreni)
- [ ] **A7** 🧭 Ploča sa pravim SPS30 + BME280, paralelno sa Python uređajem
- [ ] **A8** Potvrditi jedinicu pritiska za Sensor.Community (hPa ili Pa)
- [ ] **A9** 🔧 Postupak prelaska terenskog uređaja i povratka na MicroPython
- [x] **A10** 🧭🔒 Commit `pengy_c` (urađeno 2026-11-26, direktno na `develop`)

### B. Poboljšanja C++ verzije (nisu blokirajuća)

- [ ] **B1** 🔧 Odgovor na MQTT-u za odbijene komande
- [ ] **B2** Test na ESP32 devkitu (4 MB, bez PSRAM-a)
- [ ] **B3** Proveriti X-Pin za meteo podatke koji nisu sa BME280
- [ ] **B4** SEN55 i SDS011 na hardveru, samo ako će se koristiti
- [ ] **B5** Posmatrati restart „30 min bez potvrde“ tokom dužeg ispada brokera
- [ ] **B6** 🔧 Sitnice iz pregleda koda (2026-11-26): `diag.cpp` poziva core dump funkcije
  bez `#if` (build bi pao samo ako se core dump isključi u `sdkconfig`); u `sds011.cpp` jedna
  `if` provera nikad ne može biti tačna (bezopasno, može da se ukloni)
- [x] **B7** 🔧 Čuvar Wi-Fi-ja (`2026-12-15_08`, 4a02077; OTA na Kowalskog potvrđen
  2026-12-15)
- [ ] **B8** Opciono: duži rok za nepotvrđene MQTT poruke (sada 30 s) i njihovo brojanje
  (brojanje urađeno u `2026-12-17_09`, rok nije menjan)

### C. Alati, server i proces

- [x] **C1** 🔧 Alat za slanje OTA komande sa proverom javnog manifesta
  (2026-12-14: `tools/ota_send.py`, proveren na Ricu)
- [ ] **C2** 🧭 Proveriti da ESP32-C3 server i baza prihvataju nove poruke i polja
- [x] **C3** 🧭 Postupak objavljivanja izdanja (zavisi od A3)
  (2026-12-14: [UPUTSTVO_OTA.md](UPUTSTVO_OTA.md))
- [ ] **C4** 🧭 Backend čuva `cmd` poruke sa tokenom u bazi
- [ ] **C5** 🧭 Backend ne upisuje ponovljeni isti `status`

### D. Python verzija (`c3_mini`) i repozitorijum

- [ ] **D1** 🔒 Rotirati tajne i izbaciti `c3_mini/config.json` iz Git-a
- [ ] **D2** 🧭 Samo ako prelazak kasni: zakrpe za `/config` i `reboot`
- [ ] **D3** Javiti neusklađenosti Codex dokumenata sa kodom
- [ ] **D4** 🧭 Link ka novoj dokumentaciji u `c3_mini/AGENTS.md`

## Odluke koje čekaju tebe

| Stavka | Pitanje |
| --- | --- |
| A7 | Postoji li slobodan SPS30 + BME280, ili koji uređaj sme privremeno da posluži? |
| C2 | Gde je izvorni kod ESP32-C3 servera i baze? |
| C4 | Da li backend uopšte treba da čuva `cmd` poruke? |
| D1 | Da li su tajne već rotirane posle nalaza od 2026-10-16? Repozitorijum je ponovo javan od 2026-12-14. |
| D2 | Da li se Python verzija uopšte dalje menja? |
| D4 | Da li da se `AGENTS.md` (Codex fajl) dopuni linkom? |

---

## Detalji

### A1. Prvi upis na lab S3 (COM12) 🔒

**Urađeno 2026-12-14 na Ricu (COM11) umesto na lab ploči**; lab ploča COM12 ostaje na
MicroPython-u. Rezultat je u [README, Dnevnik provera](../README.md#dnevnik-provera).

- **Zašto:** C++ verzija tada nije bila pokrenuta ni na jednoj pravoj ploči.
- **Kako:**
  1. Bekap svih fajlova i config-a sa ploče (`..\c3_mini\tools\mp_backup.ps1 -Port COM12`) u privatni folder. Config ide u
     `pengy_c/config/device/config.json`, koji je u `.gitignore`.
  2. U config dodaj `ota.manifest_url`. Ostavi lab UID `pengy-lab-sps30-00f8`; nikad ne
     koristi UID terenskog uređaja.
  3. `.\tools\build.ps1 -Target esp32s3 -Port COM12 -Erase -Flash -Monitor`
     (detaljno: [UPUTSTVO_BUILD_I_UPIS.md](UPUTSTVO_BUILD_I_UPIS.md)).
- **Gotovo kad:**
  - u logu se vide `wifi: connected`, `mqtt: connected` i `time synchronized`;
  - na brokeru postoje `status=online` i boot `diag` sa ispravnim `reset_reason`;
  - prvi `minute` stiže posle oko 2 min.
- **Napomena:** SPS30 nije priključen na ovu ploču. Ako je priključen BME280, proveriće se
  meteo; ako nije, minuti neće imati podatke i neće se slati, što je očekivano ponašanje.

### A2. Posmatranje 24–48 h

- **Proveriti:**
  - minut stiže svakog minuta i `ts` je poravnat;
  - `agg` stiže na :00, :10…;
  - `heap_min_free` se ne smanjuje iz dana u dan;
  - `mqtt_dropped` i prekidi su mali;
  - nema neočekivanih reseta.
- **Testovi prekida:**
  - ruter isključen 2 min i 40 min. Posle 30 min bez potvrde očekuje se restart;
  - pogrešna MQTT lozinka (privremeno, na lab ploči);
  - nestanak struje.
- **Gotovo kad:** svi slučajevi su zapisani u tabelu na dnu, uz broj reseta i razloge.

### A3. OTA hosting i normalan OTA 🧭🔒

- **Odluka:** HTTPS adresa za `releases/<chip>/manifest.json` i `.bin`. Mora imati važeći
  sertifikat, jer uređaj proverava CA.
- **Kako:**
  1. Povećaj `PROJECT_VER`, build, pa `tools/make_release.py ... --base-url https://...`.
  2. Objavi, pa pošalji `{"op":"ota","token":…,"request_id":…}` bez retain-a.
- **Gotovo kad:** stigne `accepted → downloading → rebooting → confirmed`, a boot diag
  pokazuje novu `fw`, drugi `partition` i `ota_state: valid`.

### A4. Namerni rollback 🔒

- **Scenario 1:** verzija koja ne šalje boot diag (privremeno isključen `send_boot_diag`).
  Očekivanje: posle oko 600 s ploča se vraća na prethodnu verziju.
- **Scenario 2:** verzija koja pada odmah pri startu (npr. `abort()` u `app_main`).
  Očekivanje: bootloader vraća staru verziju pri sledećem boot-u.
- **Gotovo kad:** u oba slučaja boot diag pokazuje staru `fw` i slot. Posle A5 stiže i
  `rolled_back`.

### A5. Prijava rollback-a 🔧

- **Zašto:** danas se posle povratka ne vidi da je OTA propao. Vidi se samo stara verzija.
- **Kako:**
  1. U `ota_init()` pozvati `esp_ota_get_last_invalid_partition()`. Ako postoji, pročitati
     verziju sa `esp_ota_get_partition_description()`.
  2. Ako u NVS-u postoji `ota_req`, a ovo nije probni boot, zapamtiti da treba poslati
     `ota_status: rolled_back` sa `request_id` i odbijenom verzijom.
  3. Poslati kad se MQTT poveže, a `ota_req` obrisati tek posle potvrde brokera.
  4. U boot diag dodati `ota_last_invalid` (verzija odbijene slike).
  5. Nova `PROJECT_VER`, test u QEMU-u ako je moguće, a zatim provera kroz A4.
- **Fajlovi:** `main/ota_update.*`, `main/diag.cpp`, `main/main.cpp`.
- **Urađeno 2026-12-14 (`2026-12-14_05`, ab83571):** kao gore, uz jednu razliku: zapis u
  NVS-u (`ota_req` + nova verzija `ota_ver`) upisuje se tek neposredno pre restarta u novu
  sliku, ne pre preuzimanja, da reset tokom preuzimanja ne bi izgledao kao povratak.
  Verzija u `detail` je iz NVS-a; `esp_ota_get_last_invalid_partition()` daje
  `ota_last_invalid` u boot diag-u i verziju kad je zapis napravio stariji firmware.

### A6. SPS30: čišćenje, status i test dekodiranja 🔧

> **Stanje 2026-12-14 (`2026-12-14_02`):** umesto zasebne `sps30_clean` komande prenesena je
> MicroPython komanda `sps30_diag` (`observe`, `restart`, `reset`, `clean`, `cancel`), sa
> istom porukom i istim izveštajem, da isti alat i isti postupak rade za obe verzije.
> Čišćenje (0x5607 jednom), 40 s pauze PM-a, I2C samo u `sampler`-u, status registar,
> serijski broj, verzija i interval (samo čitanje) su urađeni i pokriveni Unity testovima
> sa lažnim senzorom ([OTA_KOMANDE.md, odeljak 6](OTA_KOMANDE.md#6-komanda-sps30_diag)).
> **Otvoreno:** status u boot diag-u (sada samo na zahtev, `observe`), test dekodiranja na
> fixture-u i okviru sa Kowalskog, i provera I2C komandi na pravom SPS30 (A7).

- **Zašto:** kod Kowalskog je jedno daljinsko čišćenje vratilo PM2.5 sa hiljada na oko
  3,5 µg/m³. C++ verzija to još ne može.
- **Komanda:** `{"op":"sps30_clean","token":…,"request_id":…}`.
  - Traži token, ne sme biti retained i može da radi samo jedna u isto vreme.
  - Komanda 0x5607 se šalje jednom, bez ponavljanja.
  - SPS30 PM se ne koristi 40 s, kao u Python verziji: oko 10 s čišćenja plus smirivanje.
  - Odgovor ide na MQTT: `accepted`, zatim `done` ili `failed`, sa statusom pre i posle.
- **Važno:** I2C pristup mora ostati u tasku `sampler`. Komanda se prosleđuje sampleru kroz
  red, a glavna petlja nikad ne komunicira direktno sa senzorom.
- **Boot diag:** SPS30 serijski broj, verzija firmware-a senzora, status registar (ventilator,
  laser) i interval automatskog čišćenja. Interval se samo čita, nikad ne menja.
- **Test:**
  1. Izdvojiti dekodiranje okvira u `main/logic/` (CRC + float).
  2. Napraviti Unity test na poznatim okvirima: fixture `sps30_distinct_channels.json` iz
     `c3_mini/tests/fixtures` (samo čitanje, ne menjati) i okvir snimljen sa Kowalskog.
- **Ne raditi:** nema RESET-a pri boot-u, nema automatskog čišćenja iz firmware-a i nema
  izmene intervala.
- **Fajlovi:** `main/sensors/sps30.*`, `main/sampler.*`, `main/commands.*`, `main/diag.cpp`,
  `main/logic/`, `test/main/`.

### A7. Prava ploča sa SPS30 + BME280 🧭

- **Zašto:** drajveri su provereni samo čitanjem koda. Ovo je jedini način da se potvrde na
  pravom senzoru.
- **Kako:** C++ ploča radi pored jednog Python uređaja na istom mestu, bar 24 h. Uporedi
  minute u bazi (PM2.5, PM10, T, RH, P).
- **Očekivane razlike:**
  - C++ `ts` je početak minuta;
  - C++ zaokružuje na 2 decimale;
  - C++ minut ima oko 20 uzoraka, a Python 10.
- **Gotovo kad:** vrednosti se slažu u okviru razlike između dva senzora, a C++ minut nema
  rupa.

### A8. Jedinica pritiska za SC

- **Zašto:** obe verzije šalju hPa, a nije potvrđeno šta SC očekuje za BME280.
- **Kako:** proveriti izvorni kod airrohr firmware-a, SC API dokumentaciju ili kako se
  postojeći senzor prikazuje na SC mapi. Zatim postaviti `pressure_unit`.

### A9. Postupak prelaska i povratka 🔧

- **Prelazak** (po uređaju, uz fizički pristup):
  1. Pun bekap MicroPython fajlova.
  2. Provera UID-a.
  3. Config u `config/device/`, uz dodat `manifest_url`.
  4. `erase-flash` i upis.
  5. Provera kao u A1.
- **Povratak na MicroPython**, ako C++ ne radi na tom uređaju:
  1. `erase-flash`.
  2. MicroPython `.bin`. Za Rico postoji `deploy/rico-2026-11-06/`.
  3. Upload fajlova iz bekapa.
- **Kako:** napisati `tools/migrate_from_micropython.ps1`. Bez parametra samo prikazuje plan;
  sa `-Apply` radi. Opisati u README-u.
- **Gotovo kad:** isprobano na lab ploči u oba smera.

### A10. Commit 🧭🔒

- **Urađeno 2026-11-26:** po tvojoj odluci isti repozitorijum, direktno na `develop`, uz push.
  Commit-ovi `1531966` (`pengy_c`) i `23edc1e` (MicroPython dokumentacija u `c3_mini/docs`).
- Predlog: posebna grana, npr. `pengy-c`. Push samo uz tvoje odobrenje, jer je repozitorijum
  javan.
- Proveriti da `config/device/` i build folderi nisu dodati.

### B1. Odgovor na odbijene komande 🔧

- Danas se pogrešan token, nepoznat `op` ili neispravan JSON vide samo u serijskom logu.
- Predlog: `<base>/<uid>/cmd_status` sa `{op, request_id, status:"rejected", reason}`. Token
  se nikad ne vraća.

### B2. ESP32 devkit

- Upis na klasični devkit (4 MB, bez PSRAM-a). Posmatrati `heap_min_free` i
  `heap_internal_largest` dok TLS radi.

### B3. X-Pin za meteo

- C++ i Python šalju meteo uvek kao X-Pin 11 (BME280). Ako se koriste BMP280 ili SEN55,
  proveriti koji X-Pin SC očekuje.

### B4. SEN55 i SDS011 na hardveru

- Samo ako će se koristiti na S3 ili ESP32 devkitu. Drajveri postoje, ali nisu probani.

### B5. Restart „30 min bez potvrde“

- Ako HiveMQ ne radi duže vreme, uređaji se restartuju na 30 min. To je bezopasno, ali
  pravi šum u dijagnostici.
- Ne menjati bez stvarnog problema, samo posmatrati.

### B7. Čuvar Wi-Fi-ja 🔧

- Povod: 2026-12-15 Kowalski (C++ `_05`, terasa) je od 10:39 do 11:05 (lokalno) bio bez
  Wi-Fi-ja, LED je treptao crveno, restarta nije bilo; tek ručni restart ga je vratio.
  MicroPython posle 5 neuspelih pokušaja gasi i pali interfejs, C++ to nije radio, a jedina
  zaštita bio je restart posle 30 min bez MQTT potvrde.
- `2026-12-15_08`: odbijen `esp_wifi_connect` više ne gubi sledeći pokušaj; čuvar
  (`logic/wifi_watchdog.*`): 90 s bez pokušaja → novi pokušaj, 5 neuspeha → gašenje i
  paljenje interfejsa, 10 min bez Wi-Fi-ja → restart. Boot diag dobija `restart_by`,
  periodični diag `wifi_failed`, `wifi_iface_restarts`, `wifi_last_reason`. 6 novih QEMU testova.
- 2026-12-15 11:23 (lokalno): OTA `_05` → `_08` na Kowalskom potvrđen (`ota_1`).
- Dalje samo pratiti `wifi_iface_restarts`, `wifi_last_reason` i `restart_by` u diag-u.
  Brownout restarti od istog dana su odvojen problem (napajanje: dug ručno pravljen kabl).

### B8. Rok za nepotvrđene MQTT poruke (opciono)

- esp-mqtt briše poruku koju broker ne potvrdi za 30 s (`OUTBOX_EXPIRED_TIMEOUT_MS`,
  podrazumevano) i ne prijavljuje to, pa je `mqtt_dropped` ne broji. Na Kowalskom
  2026-12-15 tako su nestala 2 minuta (11:24 i 11:25 lokalno) pri zastoju mreže bez prekida
  veze; `agg` je imao `count: 7`, dakle ploča ih je izmerila i predala.
- Moguće: `CONFIG_MQTT_USE_CUSTOM_CONFIG=y` + `CONFIG_MQTT_OUTBOX_EXPIRED_TIMEOUT_MS` na
  ~300000 (16 KB outbox-a staje ~80 minutnih poruka), i `CONFIG_MQTT_REPORT_DELETED_MESSAGES`
  da se brisanja broje u diag-u.
- Korisnik (2026-12-15): ne izgleda kao nešto što mora da se uradi. MicroPython je na istom
  mestu gubio 0,1–2 % minuta dnevno. Uraditi samo ako C++ bude gubio primetno više.
- 2026-12-17: analiza baze za 15–17.12. pokazuje da se deo minuta gubi između brokera i
  servera. Backend se ponovo pretplaćuje, što se vidi po porukama sa `IsRetained` u rupama, a
  16.12. ima rupe od 13–14 min bez MQTT prekida na uređaju. Za gornja 2 minuta od 15.12. to je
  verovatnije objašnjenje od isteka u outbox-u. Zato je prvo urađeno **brojanje**
  (`2026-12-17_09`): `mqtt_enqueued`, `mqtt_acked`, `mqtt_expired` u periodičnom `diag`-u.
  Rok ostaje 30 s dok `mqtt_expired` ne pokaže da gubici nastaju na uređaju.

### C1. Alat za slanje OTA komande 🔧

**Urađeno 2026-12-14:** `tools/ota_send.py`, samo standardna Python biblioteka. Upotreba je u
[UPUTSTVO_OTA.md](UPUTSTVO_OTA.md).
- Bez `--send` ništa ne šalje: preuzme javni manifest i javni `.bin` i proveri da su
  verzija, veličina, SHA-256 i URL isti kao u lokalnom `releases/<chip>/`.
- Sa `--send`: pošalje komandu (QoS 1, bez retain-a) i prati `ota_status`, boot `diag` i
  `status` do `confirmed`/`up_to_date` (izlaz 0) ili `failed`/`rejected`/`rolled_back`/isteka
  vremena (izlaz 1).
- `--watch SEKUNDI` samo prati poruke uređaja; `--log fajl.jsonl` čuva primljene poruke.
- Token se nikad ne ispisuje, a komanda se nikad ne loguje.
- Provereno na Ricu: provera bez slanja, slanje (`up_to_date`), praćenje i 404 za
  `--chip esp32` (ništa nije poslato).

### C2. Server i baza 🧭

- Proveriti da ESP32-C3 server prihvata i čuva:
  - topic-e `status` (retained `online`/`offline`) i `ota_status`;
  - `diag` sa `kind: "ping"` i poljem `reset_reason`;
  - `agg` sa poljem `count`.
- Prilagoditi upite novom značenju `minute.ts` (početak minuta).

### C3. Objavljivanje izdanja 🧭

**Urađeno 2026-12-14:** ručni postupak je opisan u [UPUTSTVO_OTA.md](UPUTSTVO_OTA.md)
(`make_release.py`, commit manifesta i `.bin`-a sa `git add -f`, push na `develop`, provera
javnog URL-a sa `ota_send.py`). Posebna skripta za commit nije pravljena.

### C4. Backend čuva komande sa tokenom 🧭

- Nađeno 2026-12-14 (samo čitanje produkcione baze): backend se pretplaćuje i na `cmd`, pa u
  `RawMqttMessages` upisuje i komande, zajedno sa `ota_token` (17 redova od 12.11).
- Predlog: ne pretplaćivati se na `.../cmd`, ili bar ne čuvati polje `token`; postojeće redove
  obrisati tek posle rotacije tokena (D1).
- 2026-12-14: preskakanje komandi (topic sa nivoom `cmd`) dodato u oba pisca u bazu:
  `pengy-mini-backend` (`6c845fc`, testovi 68/68 u QEMU-u) i `pengy-backend` (`26e490e`,
  `dotnet test` 184/184). **Još ne važi u produkciji**: produkciju puni C3 mini backend, koji
  treba ponovo upisati (build + flash). Do tada se komande i dalje čuvaju.
- Ostaje: flash C3 pločice; posle promene tokena (D1) obrisati stare `cmd` redove ručnim SQL-om.

### C5. Ponovljeni `status` 🧭

- Backend ne upisuje `status` ako je isti kao prethodni. Zato se u bazi ne vidi svaki
  `offline` → `online` restart (npr. posle OTA). Restartovi se ipak vide u boot `diag`-u.
- Samo zabeleženo; menjati ako bude trebalo brojati restartove iz `status`-a.

### D1. Tajne i `config.json` 🔒

- Pravi config sa lozinkama je praćen u `c3_mini`, a repozitorijum je javan. Tajne su nađene
  u istoriji 2026-10-16. Repozitorijum je neko vreme bio privatan i ponovo je javan od
  2026-12-14 (potrebno za OTA), pa je istorija sa tajnama opet svima dostupna.
- **Rotirati:** HiveMQ lozinku, OTA token, a po mogućstvu i Wi-Fi lozinku. Zatim upisati nove
  vrednosti na uređaje.
- **Izbaciti iz praćenja:** `git rm --cached c3_mini/config.json` i dodati ga u `.gitignore`.
  To je izmena u `c3_mini`, pa samo uz tvoje odobrenje i dogovor sa Codex tokom rada.
- Prepisivanje Git istorije nije obavezno: rotacija je ono što štiti.

### D2. Python zakrpe, samo ako prelazak kasni 🧭

- Ukloniti `/config` sa porta 8080.
- `reboot` da traži token, uz odbijanje retained komandi (`.04` to već radi za OTA).
- Prema `AGENTS.md`: nova `FIRMWARE_VERSION`, manifest i postojeći OTA ili USB postupak.

### D3. Codex dokumenti

Codex dokumente ne menjam. Neusklađenosti sa kodom (spisak je u
`c3_mini/docs/TEHNICKA_DOKUMENTACIJA.md`, odeljak 21) treba javiti Codex-u ili ih ispraviti
uz tvoje odobrenje:
- `PENGY_CONTEXT.md` ne pominje `ota_recovery` u `boot.py`, `sps30_diag` ni `sps30_raw`;
- `RICO_SPS30_DIAGNOSTICS_2026-11-12.md` kaže da nema čišćenja, a kod ima `clean`;
- dokumenti kažu da grana `codex/ota-stability` nije poslata, a na `origin`-u postoji.

### D4. Link u `AGENTS.md` 🧭

- Jedan red sa linkom ka `docs/TEHNICKA_DOKUMENTACIJA.md`, da ga Codex i ljudi lakše nađu.

---

## Dnevnik

| Datum | Stavka | Šta je urađeno ili provereno | Rezultat |
| --- | --- | --- | --- |
| 2026-11-26 | — | Lista napravljena | — |
| 2026-11-26 | — | C++ komentari prevedeni na engleski, zagrade na svim telima `if`/`for`/`while`; build obe ploče i 27/27 testova | OK |
| 2026-11-26 | A10 | Commit i push na `develop` (`1531966`, `23edc1e`); bez `config.json` i lokalnih arhiva | OK |
| 2026-12-09 | — | Uputstva za build/upis: `docs/UPUTSTVO_BUILD_I_UPIS.md` (C++) i `c3_mini/docs/UPUTSTVO_PRENOS_MICROPYTHON.md`; `build.ps1` dobio `-Erase`, `-Baud`, `-AppOnly` sa `erase-otadata`; nove skripte `ports.ps1`, `*.cmd`, `c3_mini/tools/mp_*.ps1` | build obe ploče preko `.ps1` i `.cmd` OK; upis i mpremote skripte **nisu probane na ploči** (provereni suvim prolazom) |
| 2026-12-14 | A1, A2 | Rico (S3 N16R8, COM11): bekap configa, `erase-flash`, USB upis `2026-12-14_02`, ~85 min rada | 0 padova/brownout-a/prekida, minuti i `agg` bez rupa, SC 33/33; BME280 ne odgovara (hardver) |
| 2026-12-14 | A3 | OTA preko `pengy_c/releases/` na `develop`: dok je repozitorijum bio privatan `manifest_http_404`; posle `_02` → `_03` | `confirmed`; ponovni zahtev `up_to_date` |
| 2026-12-14 | A4 (scenario 1) | `_04`, pa `_06` bez boot diag-a | oba puta povratak posle 601 s |
| 2026-12-14 | A4 (scenario 2) | `_07` sa `abort()` na početku `app_main` | pad za ~1 s, bootloader odmah vraća `_05` (bez petlje); boot diag sa `crash` i `ota_last_invalid`, pa `rolled_back` |
| 2026-12-14 | A5 | `rolled_back` + `ota_last_invalid` (`_05`) | stiže 1 s posle boot diag-a, ne ponavlja se posle restarta |
| 2026-12-14 | A6 | `sps30_diag` `observe`/`restart`/`reset`/`clean`/`cancel` na pravom SPS30 | sve `complete` (odnosno `cancelled`), 0 CRC grešaka, status 0 |
| 2026-12-14 | C1, C3 | `tools/ota_send.py` i [UPUTSTVO_OTA.md](UPUTSTVO_OTA.md) | alat proveren na Ricu (provera, slanje, praćenje, 404) |
| 2026-12-14 | C4, C5 | Čitanje produkcione baze | `cmd` sa tokenom se čuva; isti `status` se ne upisuje ponovo |
| 2026-12-14 | C4 | Preskakanje `cmd` poruka u `pengy-mini-backend` i `pengy-backend` | testovi prolaze (68/68 QEMU, 184/184); C3 pločica **nije** ponovo upisana |
| 2026-12-15 | A2 | Kowalski: USB upis `2026-12-14_05`, terasa | radi; 3 brownout restarta (napajanje), 26 min bez Wi-Fi-ja bez restarta |
| 2026-12-15 | B7 | Čuvar Wi-Fi-ja, `restart_by`, nova Wi-Fi polja (`2026-12-15_08`), OTA na Kowalskog | 43/43 QEMU; OTA `confirmed`; prvih 21 min bez prekida, 2 minuta izgubljena u mreži (B8) |
| 2026-12-17 | B8 | Brojači `mqtt_enqueued`/`mqtt_acked`/`mqtt_expired` (`2026-12-17_09`) | build oba čipa bez upozorenja, 43/43 QEMU; OTA na Kowalskog `confirmed` za 58 s, prvi `diag`: 13/13 potvrđeno, 0 isteklo |
