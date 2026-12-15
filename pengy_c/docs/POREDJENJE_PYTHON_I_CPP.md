# Poređenje: MicroPython (`c3_mini`) i C++ (`pengy_c`)

Datum: 2026-11-26. Poređeno je:
- MicroPython iz `develop`-a (`2026-11-13_01`), prema
  [`../../c3_mini/docs/TEHNICKA_DOKUMENTACIJA.md`](../../c3_mini/docs/TEHNICKA_DOKUMENTACIJA.md);
- C++ `2026-11-26_01`, prema [TEHNICKA_DOKUMENTACIJA.md](TEHNICKA_DOKUMENTACIJA.md).

Lista konkretnih zadataka koji proizlaze iz ovog poređenja: [LISTA_ZADATAKA.md](LISTA_ZADATAKA.md).

## Zaključak

| Pitanje | Odgovor |
| --- | --- |
| Koja verzija je bolje urađena? | **C++.** Skoro sve probleme nađene u Python verziji rešava sama arhitektura, a ne dodatne zakrpe. |
| Koja je danas pouzdanija? | **Python**, jer jedina radi na terenu. C++ od 2026-12-14 radi samo na jednoj test ploči (Rico, na stolu): ~85 min bez greške, OTA i povratak provereni ([README, Dnevnik provera](../README.md#dnevnik-provera)). |
| Šta koristiti? | **C++ kao cilj.** Terenske uređaje prebaciti tek posle lab provere ([LISTA_ZADATAKA.md](LISTA_ZADATAKA.md), deo A). Do tada Python ostaje na terenu bez refaktora. |
| Zašto ne čekati dugo? | Prelazak traži **jedan USB upis po uređaju**, a fizički pristup uređajima postoji samo sada, u ranoj fazi. |

## Zašto je C++ bolji u dizajnu

| Tema | MicroPython | C++ |
| --- | --- | --- |
| OTA | Menja `.py` fajlove. `boot.py`, `ota_recovery.py` i sam MicroPython ne mogu da se menjaju OTA-om, pa greška u njima traži USB. | Menja celu sliku firmware-a. Bootloader vraća staru verziju ako nova padne, zaglavi se ili ne pošalje boot diag. To pokriva svaku grešku, i pri pokretanju. |
| Izvršavanje | Jedna petlja; merenje je blokira oko 40 s svakog minuta | Taskovi; merenje ne čeka mrežu, a mreža ne čeka merenje |
| Mrežni pozivi | Delimični rokovi, retry slojevi, cooldown-i | Svaki poziv ima rok i radi u svom tasku |
| Oporavak | Mnogo slojeva: safe mode, cooldown, ponavljanje istog pada, buffer | Tri pravila: task watchdog, restart ako broker 30 min ništa ne potvrdi, OTA rollback |
| Memorija | TLS je rizičan bez PSRAM-a (ESP32 devkit); C3 nije uspeo | TLS radi i na ESP32 devkitu bez PSRAM-a |
| Veličina koda | oko 6 400 linija; `main.py` ima 1454, a `main()` oko 580 | oko 3 300 linija u 46 malih fajlova |
| Dijagnostika pada | RTC oznaka faze | Tačan razlog reseta (brownout ≠ uključenje) i core dump sa backtrace-om |

## Šta je bolje u Python verziji

- **Dokazana je na terenu**, posle više nedelja rada i sa poznatim ponašanjem.
- **Ima SPS30 dijagnostiku i daljinsko čišćenje** (`sps30_diag`). Kod Kowalskog je jedno
  čišćenje vratilo PM2.5 sa hiljada na oko 3,5 µg/m³. *(Dopuna 2026-12-14: C++ od
  `2026-12-14_02` ima istu komandu; nije proverena na pravom SPS30. Snimanje sirovih okvira
  `/sps30_raw` i dalje postoji samo u Python verziji.)*
- **Ima buffer** neposlatih poruka, iako sa duplikatima.
- Ima setup AP i lokalni HTTP server. Ovo je istovremeno i rizik.
- Ima 109 host testova, uključujući OTA recovery i SPS30 dijagnostiku. C++ ima 27 testova
  logike.

## Da li C++ ispravlja probleme nađene u Python verziji

Spisak problema je iz odeljka 21 MicroPython dokumentacije.

Oznake: ✅ ispravljeno · ⚠️ delimično · ❌ nije · ➖ ne postoji u C++ verziji.

### Bezbednost

| Problem u Python verziji | C++ | Kako |
| --- | --- | --- |
| `/config` na portu 8080 vraća lozinke i token | ✅ | nema HTTP servera |
| `reboot` bez tokena; retained komande se izvršavaju | ✅ | `reboot` traži token; retained poruke se ignorišu za sve komande |
| Prazan `ota_token` znači OTA bez tokena | ✅ | prazan token odbija `ota` i `reboot` |
| TLS bez provere sertifikata | ✅ | CA paket za MQTT, OTA manifest, OTA sliku i SC |
| Setup AP sa fiksnom lozinkom, preskakanje PIN-a | ➖ | setup AP ne postoji; config se upisuje preko USB-a |
| `config.json` sa tajnama u Git-u | ✅ za `pengy_c` | `config/device/` je u `.gitignore`. Istorija `c3_mini` ostaje ([LISTA_ZADATAKA.md](LISTA_ZADATAKA.md), D1). |

### Tajming i zastoji

| Problem | C++ | Kako |
| --- | --- | --- |
| Merenje blokira oko 40 s bez hranjenja WDT-a | ✅ | task `sampler`, jedan kratak uzorak na 3 s |
| HTTP klijent bez timeout-a | ➖ | nema HTTP servera |
| SC „nadoknađivanje“ posle NTP skoka (milioni iteracija) | ✅ | raspored po uptime-u, bez nadoknađivanja |
| NTP se ne ponavlja; `ts` iz 2000. godine | ✅ | SNTP na 1 h; bez sata nema minuta |
| DNS bez roka | ✅ | mrežni pozivi su u posebnim taskovima i ne zaustavljaju glavnu petlju |
| Posle setup timeout-a ploča stoji bez WDT-a | ✅ | režim greške konfiguracije: LED, WDT radi, a u probnom boot-u sledi rollback |

### MQTT i podaci

| Problem | C++ | Kako |
| --- | --- | --- |
| Zajednički buffer pravi duplikate | ✅ | jedan broker, bez buffera (namerno) |
| Keepalive 0, bez LWT-a, QoS 0 | ✅ | keepalive 60 s, LWT `status=offline`, QoS 1 |
| Pretplata na komande može da zastari | ✅ | pretplata posle svakog povezivanja |
| Agregat po broju minuta | ✅ | prozor poravnat po satu, novo polje `count` |
| Safe mode ne šalje i ne pamti podatke | ➖ | nema safe mode-a |
| SC izbacuje 0 °C / 0 % (`or`) | ✅ | proverava se da li polje postoji |
| Jedinica pritiska za SC | ❌ | i dalje otvoreno; podesivo preko `pressure_unit` |

### Senzori

| Problem | C++ | Kako |
| --- | --- | --- |
| Senzori se ponovo prave kad nema PM-a (PM > 1000 ili uređaj bez PM senzora) | ✅ | restart samo posle 10 grešaka na I2C-u ili CRC-u; PM pravilo ne utiče |
| SEN55 šalje staro merenje kao novo | ✅ | nema `fallback_to_last` |
| SEN55 Stop/Start svakog minuta; 0x7FFF se ne filtrira | ✅ | neprekidno merenje; filtrira se 0x7FFF |
| SPS30 čita bez Data-Ready | ✅ | čeka Data-Ready |
| SDS011 čita najstariji okvir | ✅ | čita najnoviji |
| Autodetect dodaje i SEN55 i SPS30; kasniji ključ pregazi raniji | ✅ | nema autodetect-a; važi redosled iz config-a |

### OTA

| Problem | C++ | Kako |
| --- | --- | --- |
| UPDATE_MAP van transakcije | ➖ | ne postoji |
| Nema `ota_status` | ✅ | `ota_status` sa `request_id` |
| `watchdog.enabled=false` za vreme probe | ✅ | WDT je uvek uključen |
| **Trag rollback-a se gubi** | ⚠️ | posle povratka niko ne javlja „rolled_back“; vidi se samo stara `fw` u boot diag-u ([LISTA_ZADATAKA.md](LISTA_ZADATAKA.md), A5) |
| Bez OTA broker-a probni boot ne može da se potvrdi | isto, namerno | config se ne menja OTA-om, pa postojeći ispravan config ostaje |

### Ostalo

| Problem | C++ |
| --- | --- |
| OTA greška ostaje na LED-u | ✅ |
| LED pin 48 fiksan | ✅ profil ploče + `device.led_pin` |
| `wifi_fail_count` je uvek 0 | ✅ `wifi_disconnects` broji prekide od boot-a; od `2026-12-15_08` i `wifi_failed`, `wifi_iface_restarts`, `wifi_last_reason` |
| Gašenje i paljenje Wi-Fi interfejsa posle 5 neuspeha (MicroPython to ima) | ✅ od `2026-12-15_08` (čuvar Wi-Fi-ja), uz restart posle 10 min bez Wi-Fi-ja; pre toga C++ je samo ponavljao pokušaje (Kowalski 2026-12-15: 26 min bez veze) |
| Isti pad 3 puta znači odmah reset | ➖ nema tog pravila; pad → core dump → restart |

## Šta C++ verzija nema ili još nije dokazala

| Stavka | Zašto je važno | Zadatak |
| --- | --- | --- |
| Ništa nije provereno na hardveru | drajveri, tajming, TLS i OTA su provereni samo čitanjem i testovima logike | A1–A4, A7 |
| Nema SPS30 dijagnostike ni daljinskog čišćenja | kod Kowalskog je čišćenje bilo presudno | A6 |
| Rollback se ne prijavljuje | ne vidi se zašto je uređaj ostao na staroj verziji | A5 |
| Nema buffera | poruke iz vremena prekida se gube (svesna odluka) | — |
| Odbijene komande nemaju odgovor na MQTT-u | teže je otkriti pogrešan token | B1 |
| Config se menja samo preko USB-a | isto kao u praksi i do sada | — |
| Prelazak traži USB upis | OTA ne može da pređe sa MicroPython-a na C++ | A9 |

## Preporuka

1. Lab S3: prvi upis, 24–48 h rada, OTA i namerni rollback (A1–A4).
2. Dodati prijavu rollback-a i SPS30 čišćenje i status (A5, A6).
3. Pustiti ploču sa pravim SPS30 + BME280 pored jednog Python uređaja i uporediti vrednosti
   u bazi (A7).
4. Prebaciti terenske uređaje jedan po jedan, dok postoji fizički pristup (A9).
5. Python verziju u međuvremenu ne refaktorisati. Ispravljati samo ono što zaista počne da
   pravi problem na terenu (deo D liste).
