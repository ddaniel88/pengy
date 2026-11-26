# Pengy — pregled projekta

Naknadno 2026-11-13: korisnik je vratio Kowalskog u rad i prijavio netačnih
200+. Novi MQTT minut PM2.5 285.1003 potvrđen na `.04`; OTA idle bez greške.
Jednokratni clean je dao privremeno poboljšanje, problem merenja ostaje otvoren.
Vrednosti ispod 1000 postojeći filter propušta; fizička tačnost nije dokazana.

Stvarno 2026-11-13: [Kowalski .04 na COM14](KOWALSKI_COMBINED_DEPLOYMENT_2026-11-13.md),
config sačuvan, novi boot/trial/minute/agg/raw potvrđeni. Veliki brojevi uhvaćeni
u punom CRC-ispravnom SPS30 odgovoru i nezavisno dekodirani. Jedno odobreno
čišćenje posle snimka vratilo PM u mali opseg; trajnost nije potvrđena.
Ovo zamenjuje starije opise „čeka USB/.03“. Fizički uzrok ostaje otvoren.

Odvojeno 2026-11-13: OTA razvoj je na lokalnoj grani `codex/ota-stability`,
izvor `deploy/ota-stability-2026-11-13/source/`, verzija `.04`. 125 testova i
lab OTA serija prolaze; COM12 sada `.04`, config isti. Develop i spremni
Kowalski `.01` paket ostaju očuvani. Nema produkcione isporuke nove grane.

Spremno 2026-11-13: [USB upgrade](KOWALSKI_USB_UPGRADE_2026-11-13.md) i
[pregled PM2.5/PM10](SPS30_PM25_PM10_REVIEW_2026-11-13.md). Nema izmene
firmware-a `.01`; 109 testova i stvarna USB proba na rezervnoj S3 prolaze.
Čeka se samo USB pravog Kowalskog. Nije nađena greška mešanja PM kanala.

Naknadno 2026-11-13: [Kowalski OTA pokušaj](KOWALSKI_OTA_ATTEMPT_2026-11-13.md).
Paket objavljen i javno proveren, nova verzija na Kowalskom nije potvrđena.
Poslednji fw `.03`; 15 novih minuta/2 agregata, PM se vratio 725 → 384 µg/m³.
Nema raw dokaza; USB nije dostupan, zajednički latest vraćen.

Aktuelna priprema 2026-11-13: [Kowalski raw SPS30 capture](KOWALSKI_SPS30_CAPTURE_2026-11-13.md),
lokalni `2026-11-13_01`. 98 host testova, stvarni bootstrap OTA sa `.03` na
rezervnoj S3 i nezavisni PC decode simuliranih paketa. Kowalski nije menjan;
njegov config/filter/PM obračun ostaju. Paket još nije objavljen.

Aktuelno posle čišćenja 2026-11-12: Rico i lokalni izvor su na `.07`.
[Jedan cleaning ciklus](RICO_SPS30_CLEANING_2026-11-12.md) nije vidljivo promenio
niski PM; normalno slanje se nastavilo. Donji `.06` opisi ostaju ranija faza.

Aktuelna dopuna 2026-11-12: [Rico SPS30 dijagnostika i ciljane OTA zaštite](RICO_SPS30_DIAGNOSTICS_2026-11-12.md).
Lokalni firmware je `2026-11-12_06`; prethodni datirani opisi ispod ostaju
istorijski nalazi. Posle izričitog odobrenja izvršen je i
[Rico OTA na `.06` i početni SPS30 observe](RICO_OTA_DEPLOYMENT_2026-11-12.md).

Poslednje ažuriranje: 2026-11-10. Izvori i granice pokrivenosti:
[istorija i razgovori](HISTORY_AND_DECISIONS.md).

## Svrha i status

Pengy je sistem za merenje čestica i meteoroloških veličina, lokalni prikaz stanja,
slanje rezultata i rad bez stalnog nadzora. Ovaj folder sadrži MicroPython firmware.
Pouzdanost pri dužem radu ima prednost nad velikim arhitektonskim promenama.

Postojanje funkcije u kodu ne znači da je potvrđena stabilnost na svim pločama.
Trenutna prijava iz 2026-10-28 potvrđuje ponavljane restarte uređaja sa firmware
oznakom `2026-09-28_01`. Korisnik je 2026-10-29 potvrdio da je prethodnog dana
instalirao novi firmware. Tačan sadržaj fajlova/runtime nije nezavisno očitan.
Prijavljene su zatim trajne PM nule, potvrđene jednom MQTT porukom, i raniji
skokovi preko 10000. Uzrok nije utvrđen; pronađena je stara greška koja validne
nule pogrešno broji kao neuspešna merenja. U lokalnoj verziji `2026-10-29_01`
ta greška je ispravljena i dodata je zabrana slanja neispravnih PM vrednosti.
Ta verzija još nije postavljena na uređaj u ovoj sesiji. Detalji su u evidenciji problema.

U lokalnoj verziji `2026-11-06_01` dodat je podesiv UTC raspored
prigušenja LED-a. Podrazumevano je 17:00–06:00 UTC na 10% postojećih RGB
vrednosti. Konfiguracija i testovi su u evidenciji problema; u tom koraku prenos
nije izvršen.

Naknadno, pri čistoj USB instalaciji na Rico S3, oznaka je podignuta na
`2026-11-06_02`: MQTT vraća timeout preko osnovnog TCP socket-a jer MicroPython
TLS omotač nema `settimeout()`. Paket je prenet i hash vrednosti proverene;
TLS veza i pretplata na komandni topic potvrđene su na uređaju. MicroPython je
ponovo instaliran kao `1.27.0`, `ESP32_GENERIC_S3-SPIRAM_OCT`. Pri instalaciji je
lokalno postavljen Rico config; SPS30 nije priključen/napajan tokom te provere. Detalji
instalacije i preostala ograničenja su u evidenciji problema.
Potvrđen je i meteo POST na Sensor.Community sa HTTP `201`; sekundarni javni
MQTT broker nije uspostavio vezu. Ovo je kratka provera, bez potvrde dugoročne
stabilnosti ili PM merenja.

Lokalno je zatim pripremljena verzija `2026-11-06_03`: minutni RAM buffer čuva
oznaku odredišnog brokera i ne ponavlja neuspelu sekundarnu isporuku na primarni
broker. Uzrok je reprodukovan na računaru, a ista MQTT poruka uživo primljena je
dvaput u razmaku 8,395 s. Prolaze 43 host testa. Posle ponovnog priključivanja
na USB prenet je samo `main.py`, uz proveru identiteta pločice, hash-a i Python
sintakse pre restarta. Status pasivnog posmatranja posle prenosa je u evidenciji
problema: tri nove MQTT minutne poruke stigle su svaka jednom, bez ponovljenog
payload-a, dok sekundarni broker i dalje nije radio. SC meteo HTTP `201` je
potvrđen i u toj proveri.

Dana 2026-11-07 `config.json` je pripremljen za Git: postojeće vrednosti lokacije
i identiteta vraćene su na prethodnu Git verziju, a Wi-Fi/MQTT pristupni podaci,
admin PIN i OTA token maskirani zvezdicama. Nove recovery i LED opcije ostaju.
Radni Rico config sačuvan je u ignorisanom `deploy/rico-2026-11-06/backup/`.
Ovaj maskirani fajl je primer za repozitorijum; pre sledećeg USB prenosa treba
koristiti odgovarajuću radnu konfiguraciju. Config na pločici nije menjan.

Lokalno je pripremljen `2026-11-09_01` sa opcionom SPS30 dijagnostikom za kasniji
test na Kowalskom. Uključenje je `device.sps30_diagnostics: true`; bez njega je
isključena. Nema dodatnog senzorskog I/O-a ili rasporeda slanja. Postojeći
periodični `diag` može da ponese brojače, min/max, najviše 16 sirovih PM uzoraka
i rezultat poslednjeg ciklusa. Prolazi 55 host testova; prenos nije izvršen.

Poređenje sa stvarnim Rico bekapom otkrilo je stroži izbor CRC-ispravnih uzoraka
kao mogući uzrok razlike proseka pri greškama, uz identično računanje za valjane
ulaze. Rico je van fizičkog domašaja korisnika; pasivni MQTT 2026-11-09 potvrđuje
produkcioni `2026-11-06_03`, niske vrednosti i četiri uzastopna PM minuta.
Uzrok na Ricu nije potvrđen. [Detaljan pregled i plan](SPS30_UPGRADE_REVIEW.md).

## Različiti delovi šireg projekta

Dana 2026-11-10 Kowalski na COM3 dobio je isti produkcioni `2026-11-06_03`
kao Rico, uz potpuno očitanu/proverenu flash sliku i bekap svih 41 fajlova pre
upisa. Sačuvan je njegov stvarni config i postojeći MicroPython `1.27.0`;
dodati su nedostajući recovery parametri i LED 17–06 UTC na 10%.
Svih 38 prenetih fajlova je hash/sintaksno provereno na uređaju, a 43 host testa
prolaze na pripremljenom paketu. Potvrđeni su MQTT i SC meteo HTTP `201`.
SPS30 je bez napajanja, pa PM još nije proveren. Lokalni `.09` nije prenet.
[Detalji i lokacija bekapa](KOWALSKI_DEPLOYMENT_2026-11-10.md).

| Deo | Poznato stanje | Granica ovog pregleda |
| --- | --- | --- |
| MicroPython senzorski firmware | Lokalni izvor dostupan i pregledan | Glavni predmet ove dokumentacije |
| ESP-IDF/C eksperiment sa MQTT i PostgreSQL | Opisan u chatu „Pengy Backend Recall“ | Izvor nije pronađen u ovom folderu; uspešna DB autentifikacija/upis nisu potvrđeni |
| Backend, uređaji i lokacije | Pominjani sopstveni API i evidencija uređaja | Nema pregledane serverske implementacije ili potvrđene šeme baze |
| Ekrani | Raniji pregled navodi mali OLED; diskutovan zaseban MQTT ekran i veći TFT | OLED/TFT aplikacija nije pronađena u ovom folderu |

## Hardver

| Profil / senzor | Podrška u lokalnom kodu | Napomena |
| --- | --- | --- |
| ESP32-C3 Lolin | `boards/board_config_c3_lolin.py` | Podrazumevani fallback profila |
| ESP32-S3 N16R8 | `boards/board_config_esp32s3_n16r8.py` | Izabran u lokalnoj konfiguraciji 2026-10-28 |
| ESP32D | `boards/board_config_esp32d.py` | Prisustvo profila nije potvrda testa svake kombinacije |
| SEN55 | `sensors/sen55.py` | Raniji pregled navodi korišćenje i stabilan C3 + SEN55 |
| SPS30 | `sensors/sps30.py` | Aktivan lokalno; istorijski problem hladnog starta |
| BME280 | `sensors/bme280.py` | Aktivan lokalno uz SPS30 |
| SDS011 | `sensors/sds011.py` | UART, warmup i logika ostajanja budnim; dugotrajan test nepotvrđen |

Sva tri postojeća board profila definišu I²C SDA 4, SCL 5 i 100 kHz. C3 profil
definiše SDS011 UART1, TX 21, RX 20, 9600 baud. Proveriti fizičko ožičenje pre
korišćenja tih vrednosti na drugoj ploči. `led_status.py` trenutno neposredno
bira NeoPixel GPIO 48, a ne vrednost iz board profila.

`sensors/factory.py` daje prednost eksplicitnoj listi `device.sensors`. Bez nje
pokušava I²C autodetekciju. SEN55 i SPS30 dele adresu `0x69`, pa samo scan nije
dovoljan za pouzdano razlikovanje. BME280 podržava izbor adrese.

## Tok izvršavanja

1. `boot.py` primenjuje ograničenu mapu postojećih `update_*.py` fajlova.
2. `main.py` čita prethodnu RTC oznaku i reset razlog, učitava konfiguraciju,
   pokreće watchdog i Wi-Fi, zatim senzore, MQTT slotove i uploadere.
3. Glavna petlja obrađuje reconnect, LED, lokalni HTTP pregled, dijagnostiku,
   OTA komande, Sensor.Community raspored, minutna merenja i buffer.
4. SensorManager serijski meri senzore; posao nije odvojen u paralelne taskove.
5. Minutni rezultati se šalju MQTT-om i prikupljaju u agregacioni prozor.
6. Sensor.Community ima poseban interval i prosek koji pravi `main.py`.

Merenje, mrežni pozivi i ostala obrada dele glavni tok. Naziv „minute“ označava
raspored i tip rezultata; nije garancija da svaka operacija traje tačno 60 sekundi.

## Mapa odgovornosti

| Fajl / direktorijum | Uloga |
| --- | --- |
| `main.py` | Raspoređivanje, konfiguracija, Wi-Fi/NTP, MQTT slotovi, SC proseci, oporavak, dijagnostika, HTTP server |
| `sensors/base.py`, `factory.py`, `manager.py` | Interfejs senzora, izbor/pravljenje instanci i spajanje rezultata |
| `sensors/pm_validation.py` | Zajednička PM politika za merenja, MQTT/SC i naknadno slanje iz buffera |
| `sensors/sps30_diag.py` | Opciono beleženje postojećih uzoraka; nema hardverskih poziva |
| `net/mqtt_client.py` | TCP probe, connect/publish, timeout, cleanup i mrežne greške |
| `umqtt/simple.py` | Lokalna MQTT biblioteka, uključujući timeout argument za connect |
| `offline_buffer.py` | Fajl `offline_buffer.jsonl`, ograničavanje veličine i kontrolisan flush |
| `uploader/sensor_community.py` | PM/meteo POST, oznake faza, TCP probe i kratki retry |
| `uploader/external_manager.py` | Ostali uploaderi; `main.py` ga pravi sa `include_sc=False` |
| `uploader/pengy_api.py` | Kostur sopstvenog API uploadera; ispisuje šta bi slao, bez stvarnog HTTP zahteva |
| `urequests.py` | Kompatibilni omotač koji pristupa modulu `requests`; nije puna HTTP implementacija |
| `maintenance_handler.py` | MQTT komande `ota`, `reboot`, `ping` |
| `ota/` | Manifest, preuzimanje, aktivacija fajlova i stanje ažuriranja |
| `pengy_diag.py` | RTC JSON sa stage/crash/net podacima |
| `led_status.py`, `aqi_utils.py` | LED stanje i klasifikacija kvaliteta vazduha |
| `setup.py`, `admin_setup.html` | Početna AP konfiguracija i forma |
| `tools/upload.ps1`, `.vscode/tasks.json` | Prenos fajlova, reset i REPL preko mpremote |
| `tests/test_network_timeouts.py` | Host regresioni testovi za HTTP/MQTT timeout |
| `tests/test_mqtt_buffer_routing.py` | Host testovi minutnog replay-a samo neuspešnom brokeru, cooldown-a i limita |
| `tests/test_pm_validation.py` | Host testovi odbacivanja neispravnog PM-a, nula, proseka i oba izlaza |
| `tests/test_led_dimming.py` | UTC granice, konfiguracija, LED režimi i ponašanje pri greškama sata/diode |
| `tests/test_sps30_diagnostics.py` | Dijagnostika bez promene rezultata/I/O-a, CRC efekti, ograničen trace i greške |

## Podaci i izlazi

MQTT podržava odvojene `mqtt_primary` i `mqtt_secondary` konfiguracije. Topic se
gradi kao `<base_topic>/<uid>/<tip>`. Trenutni osnovni tipovi su `minute`, `agg`
i `diag`; komande se prate na `<base_topic>/<uid>/cmd/#` za odabrani OTA slot.

Minutna poruka ima oblik:

```json
{"device":"<uid>","ts":0,"data":{"pm2_5":12.3,"temperature":21.5}}
```

Ovo je primer oblika; `data` zavisi od senzora i prijavljenih podržanih polja.
Agregat dodaje `minutes`. Proseci koriste dostupne numeričke vrednosti po polju.
Firmware dodaje `946684800` na vreme pri građenju Unix timestampova, računajući
na MicroPython epoch 2000. To proveriti pri promeni runtime-a.

Sensor.Community odvojeno šalje PM (`X-Pin: 1`) i meteo (`X-Pin: 11`). Mapiranje
čestica je P0=PM1, P2=PM2.5, P1=PM10, uz P4 kada postoji. Uploader prima gotov
prosek i ima svoj jedan retry, pored spoljnog retry rasporeda u `main.py`.

Minutni fallback je RAM buffer, ograničen na ukupno 30 stavki i nestaje pri
resetu. Od lokalne verzije `2026-11-06_03` svaka stavka pamti odredišni broker;
replay ide samo tom brokeru, poštuje postojeći cooldown i posle prve mrežne
greške čuva ostatak reda za kasniji ciklus. Za neuspešna ne-minutna MQTT slanja
postoji fajl buffer. On nema potvrdu
isporuke zasebno za svaki broker; to ne predstavljati kao pouzdan red sa
garantovanom isporukom svim izlazima. Flush budžet proverava vreme između poziva,
pa sam po sebi ne može prekinuti jedan blokiran mrežni poziv.

Lokalni HTTP server na portu 8080 izlaže `/status`, `/info` i `/config`.
`/config` vraća konfiguraciju; dokumentacija ne sadrži stvarne lozinke i tokene.

## Konfiguracija zabeležena 2026-10-28

Ovo su odabrane lokalne vrednosti, a ne potvrda konfiguracije na uređaju:

| Podešavanje | Lokalna vrednost |
| --- | --- |
| Board i senzori | `esp32s3_n16r8`, `sps30`, `bme280` |
| Samples / trim / agregacioni prozor | 10 / uključeno / 10 |
| MQTT izlazi | Primarni TLS i sekundarni bez TLS-a; oba uključena |
| MQTT retain | Primarni uključen, sekundarni isključen |
| MQTT retries / backoff / socket timeout | 2 / 400 ms / 5 s |
| Sensor.Community | Uključen; interval 145 s; socket timeout 5 s |
| SC spoljašnji retry interval / retry_max | 20 s / 2 |
| Pengy API | Isključen; lokalna implementacija je kostur |
| Watchdog | Uključen, 120000 ms |
| Boot quiet | 20 s |
| Safe mode posle WDT-a | 300 s; nije potpuna zabrana mrežnih poziva |
| Periodična dijagnostika | 600 s |
| Flush max / budžet | 5 uspešnih slanja po ciklusu / 2000 ms |
| Prag neuspešnih senzorskih ciklusa | 3 |

## OTA granice

Postoji izbor kanala `latest`/`beta` ili direktnog URL-a manifesta. Preuzimanje
pravi `.ota` fajlove; veličina i SHA-256 se proveravaju kada su zadati u manifestu.
Aktivacija koristi `.bak` i rename, a `ota_state.json` prati faze i verziju.
Oporavak pojedinačnog fajla pri grešci aktivacije nije isto što i automatski
rollback cele aplikacije nakon lošeg boota.

Pristup OTA komandi zavisi od MQTT izbora, `security.ota_enabled`, opcionog
tokena i `require_secure_ota`. Ne pretpostavljati da hash provera znači potpisan
firmware ili da sve maintenance komande imaju istu proveru tokena.

Lokalni `ota_manifest.json` još navodi staru verziju `2025-11-21_01` i razvojne
URL-ove, dok `main.py` navodi `2026-11-09_01`. Ne koristiti taj manifest kao
dokaz sadržaja ili verzije trenutnog uređaja.

[OTA pregled 2026-11-09](OTA_REVIEW.md) donosi 21 lokalnu proveru sadašnjeg
ponašanja: zamena i dodavanje rade, config se zamenjuje u celosti, brisanje nije
implementirano, a višefajlna aktivacija i loš boot nemaju oporavak cele aplikacije.
Postoje i konkretni nedostaci evidencije verzije, direktorijuma i WDT/timeout
obrade. Firmware nije menjan niti je uređaj korišćen. COM7 pripada aktivnom
pengy-mini-backend testu i ne koristi se za ove provere.
