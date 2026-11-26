# Pengy — otvoreni problemi i nastavak rada

## Rico `.07`: observe seq4 staje na I²C START write-u — 2026-11-14

Rico dostupan samo udaljeno. Dostavljeni report ima metadata OSError-e i
start_error; command_failed nastaje na writeto0x69 pre READY/uzoraka.
`.07` odbacuje repr/args/errno i nema scan MQTT komandu. Pinovi iz profila
su SDA4/SCL5, I2C0 100kHz; uživo nisu očitani. BME ACK nije potvrđen:
poslednje merne poruke već nemaju meteo; diag/uptime nastavljaju bez novog
minuta u dostavljenom izvodu. Samo pasivni watch80s, bez novih komandi,
OTA-a, config promene ili resetovanja. [Nalaz i granice](RICO_OBSERVE_FAILURE_2026-11-14.md).

## Skipper C3: rad zaustavljen na zahtev korisnika — 2026-11-13

COM15, LOLIN C3 Mini + samo SEN55. Bekap22 je netaknut u `c3_mini_mamut`.
Probni paketi `.05`–`.08` očitavaju SEN55, ali nisu runtime-potvrđeni:
normalni HiveMQ TLS pada na memorijskim alokacijama. Odvojene REPL veze i
136 host testova nisu potvrda završenog deploy-a. Poslednji pokušaj `.08`
ima recovery; njegovo konačno stanje posle pauze nije ponovo očitano.
Ne nastavljati C3 pokušaje bez novog zahteva. Moguć S3 nastavak nije još izvršen.
[Celovit izveštaj i evidencija pokušaja](IZVESTAJ_KOWALSKI_SKIPPER_2026-11-13.md).

## Kowalski: simptom se vratio na terenu — 2026-11-13

Firmware `.04` je potvrđen i OTA idle bez greške. Posle privremenog poboljšanja
nakon jednog clean-a korisnik prijavljuje netačnih 200+; novi MQTT minut
potvrđuje PM2.5 285.1003. Filter 0..1000 ovo propušta po postojećoj politici.
Čišćenje nije trajna popravka. Nova provera je pasivna, bez resetovanja ili
ponavljanja clean-a. [Zapis i dokazi](KOWALSKI_COMBINED_DEPLOYMENT_2026-11-13.md).
Nova tri puna CRC-ispravna odgovora već sadrže PM2.5 298..299; nezavisni PC
decode i obračun istog minuta 297.58336 se poklapaju. Fizički uzrok ostaje otvoren.

## Kowalski .04 isporučen; digitalni izvor visokog PM potvrđen — 2026-11-13

COM14 USB nadogradnja je završena, config sačuvan; minute/agg/raw i trial rade.
Velike vrednosti već postoje u SPS30 raw-u sa ispravnim CRC i PC decode-om.
Jedan odobren clean posle snimaka vratio je PM nisko; ne ponavljati reset/clean
bez razloga i ne uvoditi faktore. Pratiti eventualni povratak anomalije kroz
ograničeni raw capture. [Stvarni zapis](KOWALSKI_COMBINED_DEPLOYMENT_2026-11-13.md).

## Odvojena OTA grana — 2026-11-13

`codex/ota-stability`, izvor u `deploy/ota-stability-2026-11-13/source`, `.04`:
125 testova i prava OTA proba na rezervnoj S3 prolaze. Novi status/ID i pinned
override daju vidljivost isporuke bez menjanja configa/shared latest. Nije
produkcioni release. Originalni plan Kowalski USB `.01` čeka njegov pravi COM
port; ne mešati ga sa ovim razvojem. COM12 lab sada `.04`.

## Sledeći konkretan korak: USB Kowalskog — pripremljeno 2026-11-13

Pripremljen `tools/upgrade_kowalski_usb.py`, isti `.01` paket i portable ZIP;
109 host testova i prava USB proba na rezervnoj S3 prolaze. Pri povezivanju
pravog uređaja ostaje izbor porta i pokretanje namenskog prenosa, zatim boot/
minute/agg/raw potvrda. Bez config promene, brisanja flash-a, SPS30 reset/clean.
Pregled skoro jednakih PM kanala nije našao grešku parsera/mapiranja.
[Postupak i granice](KOWALSKI_USB_UPGRADE_2026-11-13.md).

## Kowalski isporuka nije potvrđena — 2026-11-13

Paket objavljen; tri OTA zahteva i jedna odobrena MQTT obnova bez novog
boota/firmware potvrde/raw report-a. Poslednji potvrđeni `.03`; PM se vratio
tokom rada. Latest vraćen na prethodni sadržaj. USB sada nije dostupan;
sledeće je stvarni serijski OTA nalaz, bez SPS30 resetovanja/čišćenja.
[Detaljan zapis](KOWALSKI_OTA_ATTEMPT_2026-11-13.md).

## Kowalski sirovi SPS30 odgovor — priprema 2026-11-13

Lokalni `2026-11-13_01` hvata pune odgovore sa CRC pre parsera, odluku,
READY i svih 10 kanala, bez promene PM računanja/filtera/configa. 98 host
testova i stvarni `.03` bootstrap na rezervnoj COM12 S3 prolaze; nezavisni PC
decoder poklapa četiri MicroPython simulacije. Paket nije objavljen niti poslat
Kowalskom. Nedostaje stvarni raw iz anomalije za razdvajanje senzora/parsera/
obrade. [Postupak, OTA komanda i granice](KOWALSKI_SPS30_CAPTURE_2026-11-13.md).

## Rico jednokratno čišćenje — 2026-11-12

Korisnik je potvrdio zajednički prekid napajanja ESP32/SPS30 bez promene PM-a;
preskočeni su novi stop/start/reset pokušaji. Odobreno čišćenje sprovedeno je
posle testirane `.07` OTA dopune: 88 host testova i lokalni S3 OTA/native
simulirani cleaning test. Na Ricu automatski interval 7 dana, status 0,
10/10 CRC-ispravnih uzoraka pre/posle; PM2.5 3.56 → 3.45 µg/m³. Normalno
slanje se nastavilo. Nema vidljive promene simptoma i čišćenje nije ponavljano.
[Dokazi i detalji](RICO_SPS30_CLEANING_2026-11-12.md). Sledeći seq >3.

## Rico SPS30 dijagnostika — 2026-11-12

Naknadno odobrena i izvršena [Rico OTA isporuka](RICO_OTA_DEPLOYMENT_2026-11-12.md):
potvrđen `.06`, nastavak PM/meteo minuta i prvi SPS30 observe. Senzor 2.2,
status 0, deset novih CRC-ispravnih uzoraka, raw PM2.5 3.56–5.45 i prosek 4.68.
Nije bilo reset/cleaning intervencije. Donji pasus je stanje pre odobrenja.

Pripremljen `2026-11-12_06`: ograničena on-demand SPS30 dijagnostika sa
identitetom, podržanim statusom, DATA READY, sirovim vrednostima i prosekom
iste grupe; odvojeni stop/start i reset. Dodat OTA dnevnik i boot recovery
za sledeće nadogradnje. Prva aktivacija starim updaterom ostaje poseban rizik.
Rico nije menjan. Prolaze 84 host testa; lokalni S3 OTA testovi i sva ograničenja
su u [zasebnom zapisu](RICO_SPS30_DIAGNOSTICS_2026-11-12.md).

Ažurirano: 2026-11-10. Ovaj dokument prati stanje, a ne automatsku listu zahteva
za implementaciju. Prioritet je proveriti stvaran problem i izbeći nepotrebne izmene.

## Aktuelna prijava restarta

Prijavljen uređaj: UID sa završetkom `kowalski-a9a4`, firmware u porukama
`2026-09-28_01`. U logovima postoje reset kodovi `1` i `3`.

| Podatak | Tumačenje i ograničenje |
| --- | --- |
| `reset_cause: 1` | Standardni MicroPython ESP32 port tako označava power-on i brownout; ne razlikuje ih ovim poljem |
| `reset_cause: 3` | Watchdog reset; može obuhvatiti različite ESP32 watchdog izvore |
| `last_stage_ms` oko 122000–124000 | Starost prethodne oznake na početku novog boota; uklapa se u WDT od 120 s, ali nije tačno trajanje poslednjeg poziva |
| `SLEEP_MS_CN` | Početno čekanje Wi-Fi veze, po jednu sekundu, uz osvežavanje WDT-a; samo po sebi nije greška |
| `SC_POST_CALL_BEGIN_1` | Poslednja sačuvana oznaka pred HTTP POST za PM podatke; važan trag kod WDT-a |
| `SC_POST_FINALLY_CLOSE_OK_11` | Oznaka posle close meteo odgovora; nije dokaz da se close blokirao |
| `MQTT_CONN_TCP_PROBE_OK` | Probe je uspeo; ne dokazuje da je sledeći pravi MQTT/TLS poziv uspeo |
| `mem_free`, `mem_alloc`, Wi-Fi, RSSI, `uptime_ms` | Metrike novog boota u boot poruci, ne snimak neposredno pre prethodnog restarta |
| `net_errno: null` | Nema sačuvane greške; zastoj/reset može sprečiti izvršavanje exception handlera |
| `kind: periodic`, `reset_cause_last: 3` | Periodična poruka sa razlogom prethodnog restarta, ne novi restart |
| Tri potpuno identične boot poruke | Isti payload nije dokaz tri boota; proveriti dual broker putanju, retain i potrošača |

Mapiranje reset kodova provereno je u
[MicroPython ESP32 v1.26.0 implementaciji](https://github.com/micropython/micropython/blob/v1.26.0/ports/esp32/modmachine.c#L178-L197).
Tačna verzija i eventualne izmene runtime-a na uređaju nisu očitane.

**Radne hipoteze:** kodovi `1`, posebno uz Wi-Fi povezivanje, opravdavaju proveru
napajanja, kabla i spojeva. Kodovi `3` i stare oznake ukazuju na zastoj bez
pravovremenog WDT feed-a. Nije dokazano da svi restarti imaju isti uzrok.

## Lokalno pripremljeno 2026-10-28

| Izmena | Zašto | Provera / status |
| --- | --- | --- |
| `uploader/sensor_community.py` prosleđuje `timeout=timeout_s` u `requests.post()` | Raniji globalni default nije garantovao timeout stvarnog HTTP socket-a; TCP probe koristi zaseban socket | Host testovi prolaze; runtime `requests` na uređaju nije pregledan |
| Isti fajl normalizuje neispravan/nepozitivan timeout na 5 s | Sprečava neispravno ili neblokirajuće podešavanje iz tih vrednosti | Host testovi za `None`, 0, -1 i neispravan string |
| `umqtt/simple.py` čuva connection timeout i vraća ga u `wait_msg()` / `check_msg()` | `setblocking(True)` je poništavao timeout; ostatak delimične poruke mogao je neograničeno čekati | Host testovi za prazan poll, grešku prvog čitanja, delimičan i potpun paket |

Testovi: `tests/test_network_timeouts.py`, ukupno 7; komanda:

```powershell
python -B -m unittest discover -s tests -v
```

Rezultat zabeležen u ovom radu: **7/7 prolazi**, `git diff --check` prolazi.
Testovi koriste stubove i ne proveravaju stvarni ESP32 Wi-Fi/lwIP/TLS.
Socket timeout nije ukupni deadline za DNS, TLS i kompletan zahtev, niti dokaz
da niži mrežni sloj nikada ne može zaglaviti. Ako stari `requests` ne podržava
argument `timeout`, poziv će prijaviti grešku; verziju proveriti pri testu uređaja.

Pri završnoj proveri ove izmene i testovi nalaze se u commitu `1ace251`.
Agent tokom ove sesije nije pokretao commit niti prenos na uređaj; deploy nije
potvrđen. Oznaka `FIRMWARE_VERSION` nije promenjena, pa sama oznaka
`2026-09-28_01` ne razlikuje stari kod od ovih izmena. Naslov commita „Fix
watchdog error 1“ nije dokaz da je rešen reset kod `1`: taj kod u pregledanom
MicroPython portu ne označava watchdog.

## SPS30: sve PM nule i istorijski skokovi — prijava 2026-10-29

Korisnik potvrđuje instalaciju novog firmware-a 2026-10-28. Posle početnih nula
restart je privremeno vratio merenje, ali su se nule ponovile. Dostavljena MQTT
poruka (`ts: 1793261700`) sadrži `0.0` za sva četiri PM polja uz prisutne
temperaturu, vlažnost i pritisak. Dakle, problem nije ograničen na prikaz.
Raniji skokovi preko 10000 prijavljeni su i pre instalacije; nije poznato da li
su se javili i posle nje. Vrsta restarta (MCU reset ili prekid napajanja celog
uređaja) nije precizirana.

**Nalazi dijagnostičkog pregleda, pre lokalne verzije `2026-10-29_01`:**

- `main.py:perform_minute_sampling()` bira PM vrednosti lancem `or`. Za SPS30
  `pm2_5=0.0` i `pm10=0.0` tako postaju `None` u povratnim vrednostima za
  proveru zdravlja, dok se stvarne nule sačuvaju u MQTT payload-u. Posle tri
  takva ciklusa glavna petlja nepotrebno ponovo pravi senzore.
- Novo pravljenje SPS30 Python objekta ne radi STOP ili reset fizičkog senzora,
  već ponovo šalje START. Ako fizički senzor već meri, softversko i stvarno
  stanje se ne usklađuju eksplicitno. Ovo je mogući problem oporavka, ne dokaz
  uzroka dostavljenih nula.
- SPS30 drajver proverava CRC i pravilno bira prva četiri float polja, ali nema
  proveru konačnosti ili opsega. Simulirani CRC-ispravan okvir sa 12000 prolazi
  u rezultat; to dokazuje prihvatanje takvog podatka, ne da ga kod sam stvara.
- Simulirani CRC-ispravni nulti okvir daje nule; okvir od 60 nultih bajtova bez
  ispravnog CRC-a daje `None`. Greške čitanja se ne zamenjuju nulama u drajveru.
- Izuzeci pojedinačnih čitanja se prećutkuju; status senzora, laser i ventilator
  se ne očitavaju. Zbog toga nedostaje dokaz koji razdvaja kvar merenja,
  napajanja i komunikacije od oporavka u softveru.
- Drajver čeka samo jednu sekundu posle START. Nema čekanja na prvi spreman
  rezultat. To može uticati na početak rada, ali samo po sebi ne objašnjava
  dugotrajne nule. Data-ready polling nije obavezan za normalno asinhrono
  čitanje poslednje vrednosti prema proizvođaču.
- Commit `1ace251` menja HTTP/MQTT timeout-e i njihove testove, bez izmena
  `main.py` ili SPS30 drajvera. Direktna regresija PM parsiranja tim commitom
  nije pronađena; indirektan efekat tajminga nije isključen.

Razlikovanje `0` i `None` je naknadno ispravljeno u lokalnoj verziji opisanoj
ispod. Preostaje proveriti stvarno ponašanje recovery putanje i dodati
ograničenu SPS30 dijagnostiku: status
`0xD206` ako ga verzija senzora podržava, data-ready, CRC/I²C greške i sva
sirova PM polja. Nule ne proglašavati automatski kvarom niti ih zamenjivati
izmišljenim merenjima. Za hardver proveriti napon direktno na SPS30 i ponašanje
ventilatora; BME280 podaci nisu dokaz ispravnog napajanja SPS30.

Referenca: [Sensirion SPS30 datasheet](https://sensirion.com/resource/datasheet/sps30),
odeljci 1.1, 2.1, 4.4 i 6.3. Opseg mase je specifikovan do 1000 µg/m³; napajanje
je 4.5–5.5 V. Status ima zasebne indikatore brzine ventilatora, kvara ventilatora
i lasera. To su dijagnostički podaci, ne osnova za zaključak da je postojeći
senzor sigurno neispravan.

## Lokalno pripremljena verzija `2026-10-29_01`

Po zahtevu korisnika PM podaci koji nisu konačni brojevi u opsegu 0..1000 µg/m³
ne smeju da se šalju kao merenja. Provera je zajednička za sve prepoznate PM
aliase i odbacuje celu PM grupu ako je makar jedno polje neispravno. Podatak se
ne ograničava na 1000, ne zamenjuje nulom i ne šalje kao `null` PM merenje.

- `sensors/sps30.py`: ako makar jedan sirovi uzorak ima PM van opsega, NaN ili
  beskonačnost, ceo minutni PM rezultat se odbacuje pre trimovanja/prosečenja.
  CRC-neispravni uzorci se ne koriste niti zamenjuju nulama. U konzoli se jednom
  po odbačenom ciklusu ispisuje razlog; nova MQTT diag poruka nije dodata.
- `main.py`: pre normalizacije, sopstvenog API poziva i proseka uklanja neispravnu
  PM grupu. Validne nule više ne postaju `None` u proveri zdravlja senzora i
  uključuju se u SC prosek. Prazna minutna merenja se ne šalju.
- `net/mqtt_client.py`: završna provera važi za `minute`, `agg` i `aggregate`,
  uključujući RAM replay. Ako ostane meteo, šalje ga bez PM polja. Ako ne ostane
  nijedno polje, ne otvara vezu i ne objavljuje merenje.
- `uploader/sensor_community.py`: završna provera sprečava PM POST kod neispravne
  PM grupe, dok meteo POST ostaje moguć. Validne nule i tačno 1000 su dozvoljeni.
- `offline_buffer.py`: stari neispravni PM se uklanjaju pre replay-a. Ako postoji
  meteo, očišćena poruka može da se pošalje ili ostane u redu za retry. Poruka
  samo sa neispravnim PM se uklanja iz reda.
- `AGENTS.md`: trajno pravilo obaveznog povećanja firmware verzije za izmene
  izvršnog koda; ova grupa izmena ima oznaku `2026-10-29_01`.

Provera: **22/22 host testa prolaze**, uključujući prethodnih 7 mrežnih testova,
oba izlaza, stare buffer poruke, validne granice, sve PM aliase, neispravne
brojeve, sirove SPS30 uzorke i prosek. Prenos i rad na ESP32 nisu provereni.
Ovo sprečava publikovanje neispravnog PM-a; ne otklanja potvrđeno uzrok svih nula.

Pri prenosu je obavezan i novi modul `sensors/pm_validation.py`, zajedno sa
izmenjenim `main.py`, `sensors/sps30.py`, `net/mqtt_client.py`,
`uploader/sensor_community.py` i `offline_buffer.py`. OTA manifest nije generisan
u ovoj izmeni i još ne opisuje ovaj paket.

## LED prigušenje — lokalna verzija `2026-11-06_01`

Podešavanje u `config.json` (samo LED odeljak):

```json
"led": {
    "night_dim_enabled": true,
    "night_start_hour_utc": 17,
    "night_end_hour_utc": 6,
    "night_brightness_percent": 10
}
```

Početni sat je uključen, završni isključen: od 17:00 UTC je prigušeno, od 06:00
ponovo puni postojeći intenzitet. To odgovara 18:00–07:00 po sadašnjem zimskom
vremenu u Beogradu ([UTC+1](https://www.timeanddate.com/time/zone/serbia/belgrade)).
UTC ostaje fiksan; nema automatskog pomeranja pri promeni lokalnog vremena.

Sati su celi brojevi 0–23, procenat ceo broj 0–100. Jednak početni i završni sat
znači stalno prigušenje. `night_dim_enabled: false` isključuje prigušenje.
Izostavljena ili neispravna podešavanja koriste vrednosti iz gornjeg primera;
ona postoje i u setup podrazumevanoj konfiguraciji. Promena konfiguracije važi
posle ponovnog pokretanja. Web forma nije proširena novim poljima.

Procenat se primenjuje na izlazne RGB kanale, a logička boja se čuva originalna.
Time ponovni `restore()` ne prigušuje istu boju više puta i procenat 0 ne izaziva
lažno otkrivanje ugašene diode u glavnoj petlji. Važi za startup, AQI, Wi-Fi i
OTA režime, uz postojeći prioritet OTA treptanja.

Uticaj na izvršavanje: konfiguracija se proverava jednom pri pokretanju. Sat se
proverava na 30 sekundi iz postojeće petlje; dodatni NeoPixel upis se radi samo
pri promeni intenziteta. Prelaz može da sačeka narednu proveru/povratak iz
postojećeg blokirajućeg posla. Nema novih mrežnih poziva, sinhronizacije vremena,
sleep poziva, tajmera, thread-ova ili upisa fajlova. Ako sat nije postavljen
(godina pre 2024) ili njegovo čitanje ne uspe, koristi se noćni intenzitet.

Provera: **34/34 host testa prolaze**. Novi testovi pokrivaju UTC granice i ponoć,
drugačiji raspored, stalno/isključeno prigušenje, neispravnu konfiguraciju,
nepostavljen i nedostupan sat, broj čitanja/upisa, `restore()`, nulti intenzitet,
Wi-Fi/OTA prioritete, grešku diode i wrap ticks brojača. Postojeći PM i mrežni
testovi takođe prolaze. Ovo je lokalna provera, ne potvrda terenske stabilnosti.

Za ovaj dodatak preneti `led_status.py`, `main.py` i po potrebi `config.json` i
`setup.py`. Stara konfiguracija bez `led` odeljka koristi podrazumevani raspored.
Pun paket uključuje i prethodne PM izmene i `sensors/pm_validation.py`.
Prenos na uređaj i generisanje OTA manifesta nisu obavljeni u ovoj sesiji.

## Čista instalacija Rico S3, 2026-11-06

- Potvrđeno pre brisanja: COM8, ESP32-S3 sa 8 MB Octal PSRAM-a, MicroPython
  `1.27.0`, Pengy `2025-11-21_02`. Očitani config je identičan dostavljenom fajlu.
- Bekap svih 40 fajlova i prethodnog lokalnog configa nalazi se u lokalnom,
  Git-ignorisanom `deploy/rico-2026-11-06/backup/`; sadržaj sa pločice proveren je
  SHA-256 vrednostima. Bekap sadrži pristupne podatke i nije deo dokumentacije.
- Spojeni config čuva svaku postojeću vrednost i dodaje nedostajuće SC retry/
  timeout, recovery/flush i LED opcije. Postavljen je i kao lokalni `config.json`.
- Obrisana je cela flash memorija i ponovo upisan zvanični MicroPython
  `ESP32_GENERIC_S3-SPIRAM_OCT-20251209-v1.27.0.bin`; esptool je proverio upis.
  Novi paket sadrži 38 fajlova. Stari OTA manifest, OTA stanje i `.ota` ostaci
  nisu vraćeni; ovo je USB instalacija, bez generisanja OTA manifesta.
- Pri prvom pokretanju potvrđena je greška: TLS `SSLSocket` nema `settimeout()`.
  `umqtt/simple.py` sada zadržava osnovni TCP socket i preko njega vraća timeout
  posle prvog bajta/poll-a. Eksplicitni `connect(timeout=sock_timeout)` ostaje.
  Nema novih retry pokušaja, čekanja, tajmera ili promene PM/buffer/OTA politike.
  Oznaka je `2026-11-06_02`; svih 37 host testova prolazi.
- Posle ispravke provereni su hash vrednosti celog paketa, Python sintaksa na
  pločici i epoch 2000. Wi-Fi i TLS MQTT pretplata na komandni topic rade.
  Prva minutna meteo poruka prošla je primarni MQTT publish bez prijavljene
  greške (nema nezavisne potvrde prijema kod potrošača). Sensor.Community je
  za meteo POST vratio HTTP `201`, uz `SC METEO OK` i `[SC] sent`. TLS
  `settimeout` greška se u ovoj kratkoj proveri nije ponovila.
- I2C vidi BME280 na `0x76`. Korisnik potvrđuje da SPS30 nije priključen/napajan;
  PM merenje nije moguće potvrditi. Sekundarni `test.mosquitto.org:1883` tokom
  prve provere zatvara vezu pre CONNACK-a (`IndexError`); uzrok nije utvrđen i
  njegova konfiguracija nije promenjena.


## MQTT duplikati — lokalna verzija `2026-11-06_03`

Prijava: parovi minutnih MQTT tačaka na oko pet sekundi, uz screenshot.
Pasivni prijem na primarnom brokeru potvrdio je dve identične žive poruke na
istom `/minute` topic-u, sa `ts=1794004652`, bez RETAIN/DUP oznaka, u razmaku
**8,395 s**. Prvi retained snimak pri subscribe-u nije brojan kao duplikat.
Poruke sadrže PM i meteo polja, pa SPS30 sada daje podatke. Ovo nije provera
njegove dugoročne stabilnosti. Sažet prijem bez pristupnih podataka sačuvan je
lokalno u ignorisanom `deploy/rico-2026-11-06/mqtt-observation.jsonl`.

**Potvrđena greška u kodu:** RAM minute buffer ne pamti broker. Kada primarni
publish uspe, a sekundarni zakaže, njegova poruka završi u globalnom redu.
`flush_all_buffers()` najpre isprazni taj red kroz primarni broker i time
ponovo pošalje uspešno isporučeno merenje. Simulacija stvarnih funkcija iz
`main.py` reprodukovala je taj sled. U ovoj konfiguraciji oba brokera koriste
istu topic putanju, pa poređenje topic-a ne može da ih razdvoji.

**Lokalna ispravka:** svaka RAM stavka sada sadrži i ime odredišnog brokera;
pražnjenje preskače tuđe poruke. Ukupan limit ostaje 30 stavki. Poštuje se
postojeći cooldown i posle prvog neuspelog mrežnog replay-a ostatak tog reda
ostaje za sledeći ciklus, umesto ponavljanja konekcije za svaku zaostalu stavku.
Nema novih mrežnih poziva, tajmera, čekanja, retry slojeva ili promene senzorskog
rasporeda. Promena se odnosi na RAM minute replay, bez promene fajl buffera.
Watchdog i OTA putanja ostaju isti; reset pri prenosu prazni dotadašnji RAM red.

SC ne koristi MQTT RAM buffer. Njegov interval ostaje 145 s i lokalni patch
ga ne menja. Normalno šalje odvojene PM/meteo POST-ove. Postojeći retry može
ponoviti zahteve pri neuspehu, pa sama provera MQTT-a ne potvrđuje da na SC
nikada nema ponovljenog POST-a. Novo posmatranje SC prijema nije obavljeno.

Provera: **43/43 host testa prolazi**, od toga šest novih testova za delimičan
uspeh dva brokera, odvojeno zadržavanje poruka, oporavak, prekid replay-a pri
grešci, cooldown i ukupan RAM limit. Firmware oznaka je `2026-11-06_03`.
Korisnik je posle početne pripreme ponovo povezao pločicu na COM8. Potvrđeni
su fizički UID, Rico config/board i hash dotadašnje verzije. Prethodni `main.py`
sačuvan je u lokalnom `deploy/rico-2026-11-06/fix-03/main-before-03.py`.
**Preneto:** samo novi `main.py`, sa proverenim hash-om i Python sintaksom na
uređaju; urađen je restart. Flash nije ponovo brisan i config nije menjan.
Pokrenuto je odvojeno pasivno MQTT posmatranje radi provere uzastopnih minutnih
`ts` posle instalacije, uz serijski ispis za SC i senzore.

**Provereno posle prenosa:** tokom oko četiri minuta pasivni MQTT prijem je
zabeležio **tri nove minutne poruke i nula ponovljenih payload-a**. Svaki od
tri `ts` primljen je jednom; stari retained snimak pri subscribe-u isključen je
iz brojanja. Sekundarni broker i dalje nije uspostavio vezu, pa je proveren
upravo slučaj koji je ranije proizvodio duplikate. Serijski log potvrđuje dva
meteo SC ciklusa sa HTTP `201`. Pri USB proveri SPS30 opet nema napajanje/odgovor
na I2C-u, pa je provera posle prenosa sa meteo podacima; PM je bio prisutan u
pasivnom prijemu pre prenosa. Sažeci su u lokalnom `fix-03/mqtt-after-update.jsonl`
i `fix-03/boot.log`. Kratka provera nije dokaz dugoročne stabilnosti.

Odvojeno opažanje USB startup-a: prvi MQTT `ts` nastao je pre NTP sinhronizacije,
a kasniji log sadrži veliki skok minutnog timera posle podešavanja sata. To nisu
identični ponovljeni payload-i. Raspored/NTP putanja u ovoj ispravci nisu menjani.

## Niske PM vrednosti uz primećen dim — 2026-11-07

Korisnik prijavljuje celodnevno merenje oko 5 µg/m³, iako se sa brda vidi dim i
oseća miris dima. Potvrđuje da je SPS30 napolju, da su otvori na senzoru slobodni
kao ranije i da vrednost vidi u MQTT `minute` poruci. Nisu dostavljeni sirovi
pojedinačni uzorci niti nezavisno referentno merenje. To još nije potvrda
potcenjivanja koncentracije ili hardverskog kvara.

Pregled aktuelnog izvora (`FIRMWARE_VERSION = 2026-11-06_03`) pokazuje:

- SPS30 šalje float koncentracije u µg/m³; drajver ih parsira bez deljenja ili
  kalibracionog faktora. LED procenat se primenjuje samo na RGB izlaz.
- Pri lokalnom `samples_per_min=10`, `interval_seconds=2`, `trim=true` čita se
  deset SPS30 uzoraka u približno 20 s. Po PM polju odbacuje se po jedna najmanja
  i najveća vrednost, pa se računaju proseci ostalih. SPS30 u međuvremenu ostaje
  u kontinuiranom mernom režimu; host ne čita ceo minut.
- Kratak pojedinačni skok može nestati trimovanjem. Stalno visoki uzorci ostaju
  visoki; kod ih ne pretvara u 5. Jedan uzorak van 0..1000 odbacuje ceo PM
  ciklus, bez zamene nulom ili malim brojem.
- MQTT `minute` nosi taj rezultat, dok MQTT agregat i SC koriste dalje proseke.
  Korisnikova potvrda `minute` isključuje desetominutni agregat kao neposredan
  uzrok opaženog broja.
- CRC štiti prenos podataka, ne dokazuje fizičku tačnost koncentracije. Trenutni
  drajver ne očitava interne indikatore ventilatora i lasera niti nezavisni
  protok/napajanje.

Provera stvarnog drajvera sa simuliranim CRC-ispravnim okvirima: deset uzoraka
5 daje 5; deset uzoraka 100 daje 100; devet uzoraka 5 i jedan 100 daju 5 sa
trimovanjem, a 14.5 bez njega; jedan uzorak 12000 odbacuje ceo PM ciklus.
Firmware nije menjan i za ovu dokumentaciju nije povećavana verzija.

Sledeća korisna provera je poređenje deset sirovih uzoraka sa konačnim rezultatom
i očitavanje podržanog SPS30 status registra tokom simptoma. Za proveru fizičke
tačnosti uporediti sa drugim pouzdanim PM uređajem u isto vreme na istom mestu.
Otvori koji nisu zapušeni ne potvrđuju sami po sebi pravilan protok kroz senzor;
važni su ventilator, položaj i odvajanje ulaza od izlaza. Ne uvoditi proizvoljan
množilac radi usklađivanja sa vizuelnim utiskom.

Primarni izvori:

- [Sensirion SPS30 datasheet](https://sensirion.com/file/datasheet_sps30): float
  format, specifikovana preciznost pri malim koncentracijama i status registra.
- [Sensirion: princip merenja i dim](https://sensirion.com/products/product-insights/specialist-articles/particulate-matter-sensing-for-air-quality-measurements):
  procena mase iz optičkog signala radi se u samom senzoru; SPS30 je namenjen i
  merenju čestica dima.
- [Sensirion: mehaničke smernice](https://sensirion.com/media/documents/7990F04A/616544B0/Sensirion_Particulate_Matter_AppNotes_SPS30_Mechanical_Design_and_As.pdf):
  pristup okolnom vazduhu, položaj ulaza/izlaza i izbegavanje recirkulacije.

## Rico/Kowalski i detaljna provera nadogradnje — 2026-11-09

Korisnik potvrđuje trajno niske PM vrednosti Rica od nadogradnje, uprkos ranijim
skokovima preko 50/100 i pokušajima restarta/posebnog prekida napajanja SPS30.
Rico je u drugom gradu i nije uskoro dostupan. Sledeći fizički test može biti na
Kowalskom u Nišu; za sada nema USB/OTA prenosa. COM7 je samo popisan kao
dostupan port i nije otvoren.

[Detaljan pregled sa reprodukcijom i postupkom](SPS30_UPGRADE_REVIEW.md) beleži
stvarni pre-upgrade bekap, ne samo simulaciju sadašnje verzije. Za valjane
uzorke isti su rezultati; promenjen izbor CRC-ispravnih uzoraka ipak može da
promeni prosek pri delimičnim greškama. Prethodni nalaz o tome da stalno visoki
valjani uzorci ostaju visoki i dalje važi, ali nije dokaz da izbor uzoraka ne
može doprineti niskom rezultatu. Učestalost CRC/I²C grešaka na Ricu nije poznata.

Pasivno MQTT posmatranje oko 190 s potvrđuje `.03` i četiri nova PM minuta
(razmak 60/60/60 s), PM2.5 1.718–2.091. Nema potvrđenog izostavljanja celog PM
minuta u tom kratkom prozoru; odbačeni uzorci unutar minuta nisu vidljivi u `.03`.

Lokalno pripremljena verzija `2026-11-09_01` dodaje opcionu dijagnostiku postojećih
SPS30 čitanja, uključenu samo ako je `device.sps30_diagnostics` JSON `true`.
Postojeći `diag` dobija `sensor_diagnostics.Sps30Sensor`. Čuvaju se brojači od
inicijalizacije senzora i poslednji ciklus sa najviše 16 sirovih uzoraka,
min/max, CRC greškama po PM polju i konačnim rezultatom. Nema novih I²C čitanja,
sleep-ova, tajmera, NTP poziva ili dodatnog rasporeda MQTT poruka; uključenje
povećava postojeći dijagnostički payload i koristi ograničenu RAM memoriju.
Dijagnostički izuzeci ne prekidaju merenje. PM politika i pravila prihvatanja nisu
promenjeni. SPS30 hardverski status nije dodat u ovaj minimalni dodatak.

Provera: **55/55 host testova prolazi**; uključivanje dijagnostike čuva rezultat,
I²C pozive i čekanja u testu, a ograničena memorija i greške su proverene.
Izvor je sintaksno proveren na računaru. Fizički rad nove verzije nije proveren.
Rico i Kowalski ostaju nepromenjeni u ovom radu; nova priprema nije preneta.

## Kowalski instalacija — 2026-11-10

Na COM3 potvrđen je UID `9c139eaba9a4`, prethodna aplikacija `2026-09-28_01`
i MicroPython `1.27.0` Octal-SPIRAM. Pre upisa sačuvani su i prema uređaju
provereni cela flash slika 16 MB i svih 41 fajlova u korisnikovom
`D:\Daniel\mikrokontroleri\pengy\kowalski_20261110`.

Prenet je tačan Rico produkcioni `.03` paket, ne lokalni dijagnostički `.09`.
38 fajlova je hash i sintaksno provereno na ploči; 43/43 host testa prolazi na
tom paketu. Merge čuva sve stare config vrednosti i dodaje nedostajuće recovery
opcije i LED 17–06 UTC na 10%. MicroPython nije menjan.
Posle restarta rade Wi-Fi, oba MQTT brokera, primarna TLS komandna pretplata i
SC meteo HTTP `201`. SPS30 je očekivano bez odgovora zbog odsutnog napajanja;
meteo minuti se šalju bez PM grupe. Sledeća provera PM-a je posle napajanja SPS30.
[Detaljan zapis, dokazi i ograničenja](KOWALSKI_DEPLOYMENT_2026-11-10.md).

## Ostale poznate stavke

| Stavka | Status | Sledeća provera kada bude relevantna |
| --- | --- | --- |
| Safe mode ne blokira sve mrežne operacije | Potvrđeno u `main.py`: boot diag i OTA probe/downlink nisu svi uslovljeni `not in_safe_mode` | Ako WDT petlja opstane, proveriti da li te putanje zaobilaze nameravani period mirovanja |
| MQTT/SC istorijski zastoji | Prijavljeni; deo zaštita u kodu, konačan terenski ishod nepotvrđen | Porediti reset razlog i stage pre/posle ciljane izmene |
| SPS30 hladni start | Istorijski prijavljen, uzrok nepotvrđen | Odvojeno testirati hladno uključivanje, napajanje i konfiguraciju senzora |
| Preskočeni minuti / isti timestamp / ekran kasni | Istorijski prijavljeno | Pratiti vreme merenja, objave, prijema i jedinstvenost događaja |
| Offline buffer dupliranje tokom neuspelog flush-a | Raniji dodatni append je uklonjen u kodu | Test povratka veze; ne tvrditi da su svi mogući duplikati rešeni |
| Buffer i dva brokera | Lokalna `2026-11-06_03` razdvaja RAM minute replay po brokeru; fajl buffer ostaje zajednički | Preneti i proveriti minute replay; odvojeno razmotriti fajl buffer ako se prijavi dupliranje agregata/dijagnostike |
| Pengy API uploader | Lokalno samo ispis; ranija inventura ga je preširoko nazvala implementiranim HTTP uploaderom | Implementirati tek kada se potvrdi API ugovor |
| ESP-IDF PostgreSQL DNS | Poslednji chat prenosi neuspešan DNS; nedostaje izvorni rezultat i dalja potvrda | Pronaći C izvor, tačan endpoint i rezultat dijagnostike; ne menjati ovaj MicroPython projekat zbog tog simptoma |
| LED na drugim pločama | Lokalno hardkodiran GPIO 48 | Proveriti pri izboru C3/ESP32D; board profil ne prebacuje LED automatski |
| Verzije i lokalni OTA manifest | Neusklađeni datumi/verzije i razvojni URL-ovi | Pre OTA isporuke napraviti manifest koji odgovara stvarnim fajlovima |
| OTA aktivacija, config i oporavak | [Pregled 2026-11-09](OTA_REVIEW.md): 21 host provera potvrđuje i stvarne nedostatke; nema brisanja, merge-a configa ili grupnog/boot rollback-a | Ciljane dorade i zasebna prazna C3; ne koristiti COM7 koji trenutno beleži backend logove |

## Sledeći koraci za aktuelni problem

1. Zabeležiti tačnu MicroPython verziju, fizičku ploču/senzore, napajanje i fajlove
   koji su stvarno na uređaju. Lokalna konfiguracija nije sama po sebi dokaz.
2. Za kod `1`: probati poznato dobro napajanje i kratak kvalitetan kabl; sačuvati
   serijski ispis preko trenutka restarta. JSON sam ne potvrđuje brownout.
3. Pri postavljanju timeout izmena preneti oba izmenjena modula i zabeležiti
   identifikator testirane verzije; potvrditi da SC i dalje stvarno šalje podatke.
4. Posmatrati dovoljno dugo u odnosu na raniju učestalost kvarova i zapisati broj
   zasebnih boot događaja, reset kodove i faze. Isti payload ne brojati više puta.
5. Ako se zastoj ponovi, izabrati sledeću malu izmenu prema novim podacima.
   Ako rad postane stabilan, ne dodavati dodatne mrežne zaštite samo preventivno.

Pri prikupljanju sledećeg loga sačuvati: vreme događaja, reset razlog, prethodnu
oznaku/starost, mrežnu grešku, stanje nakon boota, koji broker je primio poruku i
da li je ista poruka dobijena nakon ponovnog subscribe-a. Za sumnju na curenje
memorije potrebna je serija metrika tokom istog rada, ne poređenje samo bootova.

## Prenos na uređaj

Od 2026-11-07 lokalni `config.json` je maskirani primer za Git, sa postojećim
identifikacionim/lokacijskim vrednostima iz Git verzije i novim recovery/LED
opcijama. Radni Rico config je prethodno sačuvan u ignorisanom
`deploy/rico-2026-11-06/backup/config-rico-before-redaction-2026-11-07_001722.json`.
Ova izmena nije preneta na uređaj. Za budući USB prenos koristiti radni config;
podrazumevani pun upload bi inače prepisao uređaj maskiranim primerom.

Skripta `tools/upload.ps1` koristi `python -m mpremote`, kopira poznate module i
root `.py`, `.json`, `.html` fajlove. Podrazumevano zatim resetuje uređaj;
`-NoReset` preskače taj završni korak. VS Code zadaci pružaju upload, upload/reset,
REPL i listing uređaja. Port izabrati prema stvarno priključenom uređaju.

Pun upload uključuje lokalni `config.json` i OTA JSON fajlove. Pre pokretanja
utvrditi da pripadaju ciljnom uređaju. Upload pojedinačnog fajla iz VS Code zadatka
koristi root destinaciju; ne pretpostavljati da automatski čuva poddirektorijum
modula kao što su `uploader/` i `umqtt/`.

U ovoj sesiji nije pokretan upload, reset uređaja ili OTA.

## Dnevnik terenske provere

Prvi sledeći unos popuniti stvarnim rezultatom:

| Datum i trajanje | Izvor/verzija na uređaju | Hardver i uslovi | Rezultat | Dokaz |
| --- | --- | --- | --- | --- |
| 2026-10-28–29; trajanje nije izmereno | Korisnik potvrdio instalaciju novog firmware-a; fajlovi nisu nezavisno očitani | SPS30 + BME280; napajanje nepotvrđeno | PM nule; restart privremeno pomogao; status restarta nije dostavljen | MQTT primer iz 2026-10-29, `ts: 1793261700` |
| Čeka test | `2026-10-29_01`, lokalna priprema | PM validacija, zero handling i postojeći timeout-i | Nije preneto u ovoj sesiji | 22 host testa prolaze |
| Čeka test | `2026-11-06_01`, lokalna priprema | Podesiv UTC LED raspored, prethodne PM/mrežne izmene | Nije preneto u ovoj sesiji | 34 host testa prolaze |
| 2026-11-06; kratka provera posle USB instalacije | `2026-11-06_02`, MicroPython `1.27.0` Octal-SPIRAM | Rico S3 na COM8, BME280; SPS30 nije priključen/napajan | Wi-Fi, primarna MQTT TLS pretplata i publish bez greške, SC meteo HTTP 201; sekundarni javni broker ne uspostavlja vezu; PM i dugoročna stabilnost nisu provereni | Hash provera svih fajlova, 37 host testova, lokalni `deploy/rico-2026-11-06/verified-boot.log` |
| 2026-11-06; oko četiri minuta posle prenosa | `2026-11-06_03`, isti MicroPython | Rico S3 na COM8, BME280; SPS30 bez odgovora tokom USB testa | Tri nove MQTT minute poruke, svaka jednom, bez duplikata i uz trajno neuspešan sekundarni broker; dva SC meteo HTTP 201 ciklusa | 43 host testa, provera hash-a i sintakse na uređaju, lokalni `deploy/rico-2026-11-06/fix-03/` |
| 2026-11-09; oko 190 s, samo pasivni MQTT | Rico `2026-11-06_03` potvrđen dijagnostikom | Udaljen uređaj; bez USB-a, komandi ili prenosa | Četiri nova PM minuta, razmaci 60 s, PM2.5 1.718–2.091; sirovi uzorci i CRC brojevi nisu dostupni | Ignorisani `investigation-2026-11-09/mqtt-passive.jsonl` |
| Čeka Kowalski test | `2026-11-09_01`, opciona SPS30 dijagnostika | Potreban bekap stvarnog Kowalski firmware-a i njegov radni config | Lokalna priprema, bez prenosa | 55 host testova i poređenje stvarnog bekapa na računaru |
| 2026-11-10; 210 s serijski / 155 s pasivni MQTT | Kowalski `2026-11-06_03`, MicroPython `1.27.0` Octal-SPIRAM | COM3, BME280; SPS30 nema napajanje | Tri nova meteo minuta na 60 s bez duplikata, oba MQTT brokera povezana, SC meteo HTTP 201, bez uočenog dodatnog restarta; PM još nije proveren | Bekap cele flash 16 MB i 41 fajla; 38 prenetih fajlova hash/sintaksno provereno; 43 host testa; [zapis](KOWALSKI_DEPLOYMENT_2026-11-10.md) |
