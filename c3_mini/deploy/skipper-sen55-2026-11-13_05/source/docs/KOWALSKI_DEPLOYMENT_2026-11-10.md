# Kowalski — USB instalacija 2026-11-10

Na zahtev korisnika, Kowalski na COM3 dobio je isti produkcioni Pengy paket
`2026-11-06_03` kao Rico. Lokalna opciona SPS30 dijagnostika iz `2026-11-09_01`
nije deo ove instalacije. Time se najpre poredi ponašanje iste aplikacije na
dva uređaja, bez novih izmena senzorskog koda.

## Identitet i prethodno stanje

- Fizički UID/MAC: `9c139eaba9a4`; config UID: `pengy-wifi-kowalski-a9a4`.
- ESP32-S3, flash 16 MB, Octal PSRAM 8 MB; profil `esp32s3_n16r8`.
- Prethodna aplikacija očitana sa uređaja: `2026-09-28_01`.
- MicroPython `1.27.0`, `v1.27.0 on 2025-12-09`, build
  `ESP32_GENERIC_S3-SPIRAM_OCT`; isti runtime kao na Ricu, nije reinstaliran.
- Eksplicitno uključeni `sps30` i `bme280`; sampling 10, trim uključen,
  agregacioni prozor 10. Korisnik potvrđuje da SPS30 tokom USB rada nema napajanje.

## Bekap pre upisa

Sve je sačuvano u `D:\Daniel\mikrokontroleri\pengy\kowalski_20261110`.
Folder ima `.gitignore` koji isključuje njegov sadržaj, uključujući pristupne
podatke. U dokumentaciji se ne prepisuju lozinke i tokeni.

1. Pre pristupa MicroPython fajlovima očitana je cela flash memorija:
   `flash-before.bin`, tačno 16.777.216 bajtova. Esptool `verify-flash` potvrdio
   je podudaranje sa uređajem. SHA-256:
   `795a038e7c9bfe39e0775c306e29200d947c6930b33021b2762e44a2950be74c`.
   Slika sadrži runtime, particije i podatke, uključujući filesystem i NVS.
2. Svih 41 fajlova je zasebno preuzeto u `device/`, uključujući radni config,
   OTA stanje/manifest, privremeni `.ota` fajl i prazan offline buffer.
   Veličina i SHA-256 svakog fajla provereni su prema inventaru sa uređaja;
   ponovljeni inventar potvrdio je da se fajlovi nisu promenili tokom bekapa.
3. Dokazi: `flash-verified.json`, `flash-verification.log`, `audit-before.json`
   i `backup-verified.json` u istom folderu.

## Preneti paket i config

Izvor je sačuvani `deploy/rico-2026-11-06/package/`, sa `main.py` iz
`deploy/rico-2026-11-06/fix-03/`. Preneto je 38 fajlova. Identitet ploče,
hash svakog prenetog fajla, završni inventar i kompilacija svih Python izvora
provereni su na uređaju pre namernog restarta. Nije rađen erase flash-a.

Config polazi od stvarnog Kowalski bekapa. **Sve postojeće vrednosti ostaju
iste**, uključujući identitet, lokaciju, Wi-Fi, MQTT, Sensor.Community,
sampling, watchdog i pristupne podatke. Dodati su samo:

- `recovery.periodic_diag_s: 600`
- `recovery.safe_mode_after_wdt_s: 300`
- `recovery.flush_max_per_cycle: 5`
- `recovery.flush_time_budget_ms: 2000`
- `led`: noćno prigušenje uključeno, početak 17 UTC, kraj 6 UTC, intenzitet 10%.

To je zimi 18:00–07:00 u Srbiji; ostaje fiksni UTC tokom cele godine.
LED koristi postojeću petlju, bez novih tajmera, čekanja ili mrežnih poziva.
10% je množenje postojećih RGB kanala sa 0,1 uz celobrojno zaokruživanje naniže.

OTA nije korišćen za isporuku. Stari runtime OTA manifest i stanje nisu ručno
prepisivani radi promene verzije; redovan boot aplikacije može ažurirati stanje.
Ostali postojeći fajlovi ostaju na uređaju. Nije pronađen aktivan root
`update_*.py` iz boot mape koji bi prepisao preneti kod.

## Provera i granice

Na tačnom pripremljenom `.03` paketu prolaze **43/43 host testa** za PM
validaciju, LED granice, mrežne timeout-e i MQTT RAM replay po brokeru.
Fizički boot potvrđuje Wi-Fi, primarni MQTT TLS sa komandnom pretplatom i
sekundarni MQTT. Stara greška `SSLSocket.settimeout` nije se ponovila.
BME280 je vidljiv na `0x76`; Sensor.Community meteo POST vraća HTTP `201`.
SPS30 očekivano prijavljuje `ENODEV`; minutne MQTT poruke nose meteo polja,
bez izmišljenih PM nula. PM politika ostaje inkluzivnih 0..1000 za valjane
brojeve, uz izostavljanje cele PM grupe kada je vrednost neispravna.

Pasivni serijski zapis je `verified-boot.log`, a zasebni MQTT posmatrač sa
jedinstvenim client ID-jem beleži `mqtt-observation.jsonl`. Posmatrači ne šalju
komande niti restartuju uređaj. Serijsko posmatranje trajalo je 210 s bez
uočenog dodatnog restarta; posle tri očekivana neuspeha SPS30 postojeća recovery
logika ponovo inicijalizuje senzore, a ne celu pločicu. MQTT provera od 155 s
beleži tri nove minutne poruke, razmaci timestampova 60/60 s, bez ponovljenog
payload-a; početna retained poruka nije ubrojana u tri nova prijema.
Kratka provera ne potvrđuje dugoročnu stabilnost,
PM tačnost ili stvarno noćno prebacivanje LED-a na terenu; za LED su provereni
preneti kod/config i host testovi granica rasporeda.

Sledeće je napajanje SPS30 i praćenje stvarnih PM minuta na Kowalskom.
Rezultat će pomoći poređenju sa Ricom; sam ovaj meteo test ne utvrđuje da li
Rico ima hardverski problem. Ako problem ostane, opciona dijagnostika `.09`
ostaje naredna odvojena mogućnost, a ne već instalirana funkcionalnost.
