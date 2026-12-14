# Analiza: kvarovi SPS30 senzora na Kowalskom i Ricu

Datum: 2026-12-09. Uputstva: [čišćenje](UPUTSTVO_CISCENJE_SPS30.md),
[montaža napolju](UPUTSTVO_MONTAZA_SPS30.md) (uključuje iskustva drugih korisnika i
podatke iz SPS30 datasheet-a).

Dva uređaja sa istom konfiguracijom (ESP32-S3 + SPS30 + BME280) počela su da šalju
nerealne PM vrednosti. Pitanja:
- da li je uzrok u kodu ili u senzoru;
- da li kod može da ošteti senzor;
- da li je u pitanju peh, bube ili kraj veka senzora.

Rađena je samo analiza: kod nije menjan, uređajima nije slata nijedna komanda, a
produkciona baza je čitana u read-only režimu. Sva vremena su UTC, osim gde piše CET
(UTC+1).

> **Dopuna 2026-12-14 (Rico na C++).** Rico je u kući, na stolu, i od 2026-12-14 radi C++
> verziju (`pengy_c`); time su urađeni koraci 2–3 iz [6.2](#62-rico-seciranje), ali na samom
> Ricu umesto na lab ploči. Rezultat (komanda `sps30_diag`, sve akcije):
> - SPS30 odgovara na I2C bez greške: firmware 2.2, status registar 0 pre i posle svake
>   faze, 10/10 okvira, 0 CRC grešaka, ~1600 čitanja bez greške;
> - vrednosti i u sobi ostaju niske (oko 2–4 µg/m³), a ni `restart`, ni `reset`, ni
>   čišćenje ventilatora (`clean`) ih ne menjaju;
> - prema tabeli u 6.2 to je slučaj „i dalje prenisko, status 0“: optika trajno zaprljana
>   ili oštećena, ili laser slabi. Korak 4 (šibica) nije rađen;
> - BME280 ne odgovara ni na 0x76 ni na 0x77, a SPS30 na istoj I2C magistrali (SDA 4,
>   SCL 5) radi: kvar je na BME280 modulu, lemu ili kontaktu (u bazi temperatura nestaje
>   14–15.11, još pod MicroPython-om). Pri otvaranju proveriti i njega (korozija).
>
> Detalji: [README, Dnevnik provera](../README.md#dnevnik-provera). Zato je Rico sada test
> ploča za C++: oba senzora su u kvaru, pa se na njoj vidi kako se firmware ponaša kad
> senzor ne radi kako treba.

## Ukratko

- **Nijedan uređaj ne radi na C++ verziji iz `pengy_c`** (stanje 2026-12-09; od 2026-12-14
  Rico radi C++, videti dopunu gore). Oba rade na MicroPython verziji.
- **Ni kod jednog podaci ne upućuju na kod.** Vrednosti su CRC-ispravne i dolaze takve iz
  senzora. Kod nema putanju koja pravi nulu ili smanjuje vrednosti, i ne može fizički da
  ošteti senzor.
- **Kvarovi nisu isti:**

  | | Kowalski (Niš) | Rico (Dimitrovgrad) |
  | --- | --- | --- |
  | Simptom | povremeni napadi: >1000, pa tačno 0.0 | stalno prenisko (0.2–4 µg/m³) |
  | Odnos kanala tokom kvara | nemoguć: PM1/PM2.5 = 0.25, PM10/PM2.5 = 1.71 | normalan: 0.945 / 1.000 |
  | Oporavak | spontan, posle sati ili dana | nema |
  | Vlaga | do 84 % | noću 85–97 %, jednom 100 % |
  | Najverovatniji uzrok | nešto u optičkoj komori (buba, paučina) | vlaga: zamagljena ili zaprljana optika, vlaga na I2C vezi |

- **Zajednički faktor je montaža:** otvori senzora su zalepljeni direktno uz rupe kućišta
  okrenute nadole. Senzor tako bez zaštite usisava spoljni vazduh, vlagu, maglu, paučinu i
  sitne insekte. SPS30 je pravljen za zaštićen prostor, pa ovo verovatno nije peh dva puta,
  nego isti rizik koji se ispoljio na dva načina.
- **Starost nije verovatan uzrok:** Sensirion navodi vek preko 10 godina neprekidnog rada,
  a oba senzora su radila do 2 godine.

## 1. Uređaji i firmware

| | Kowalski | Rico |
| --- | --- | --- |
| UID | `pengy-wifi-kowalski-a9a4` | `pengy-wifi-rico-3e42` |
| Lokacija (topic) | `rs/nis` | `rs/dimitrovgrad` |
| Firmware | MicroPython `2026-11-13_04` od 13.11. | MicroPython `2026-11-12_07` od 12.11. |
| Podaci u bazi | 09.11. – danas | 09.11. – 18.11. |
| Stanje | radi | isključen 18.11, skinut radi seciranja |
| Rad senzora | do 2 godine (prema vlasniku) | do 2 godine (prema vlasniku) |

- C++ verzija je `2026-11-26_01` i šalje druga diag polja (`heap_free`, `heap_min_free`,
  `reset_reason`, `sensors`…). U bazi nema nijedne takve poruke ni od jednog uređaja.
- Kod koji je stvarno na Kowalskom: `c3_mini/sensors/sps30.py` i
  `c3_mini/sensors/pm_validation.py` na grani `origin/codex/ota-stability`.

## 2. Kowalski: nule i vrednosti preko 1000

### 2.1 Šta se desilo 09.12.2026.

Epizoda je trajala od **02:00 do 08:54 UTC (03:00–09:54 CET)**. Wi-Fi, MQTT i meteo su
radili normalno, a uređaj se nije restartovao (uptime oko 4 dana). Pre epizode PM2.5 je
bio oko 40–60 µg/m³, odmah posle nje oko 20 µg/m³.

Isti ciklus se ponovio oko 8 puta:

1. **Nekoliko minuta bez PM-a.** Senzor šalje vrednosti preko 1000, uređaj odbacuje PM
   grupu i šalje samo meteo. Primeri: 01:59–02:05, 02:21–02:26, 03:25–03:29, 05:57–06:21.
2. **Skok, pa glatko opadanje:**

   | Minut | PM1 | PM2.5 | PM10 |
   | --- | --- | --- | --- |
   | 06:22 | 35.69 | 140.47 | 240.24 |
   | 06:23 | 13.81 | 54.16 | 92.57 |
   | 06:25 | 10.45 | 41.65 | 71.36 |
   | 06:26 | 0.736 | 2.946 | 5.050 |
   | 06:28 | 0.0928 | 0.370 | 0.635 |
   | 06:29 | 0.00120 | 0.00481 | 0.00824 |
   | 06:30 | 0.0000040 | 0.0000160 | 0.0000273 |
   | 06:31 | 0.0 | 0.0 | 0.0 |

3. **Nule** traju dok ne dođe sledeći skok. Ponekad se pojavi kratak „trzaj“ (npr. 0.9),
   koji opet istim oblikom padne na nulu.

Kad izgleda da nule dolaze „bez velikih brojeva“, veliki brojevi su ipak bili tu, samo ih
je filter 0..1000 sakrio.

| Sat (UTC) | Minuta u bazi | PM2.5 prosek | Minuta sa 0.0 |
| --- | --- | --- | --- |
| 01 | 59 | 53.7 | 0 |
| 02 | 48 | 41.9 | 3 |
| 03 | 54 | 25.5 | 25 |
| 04 | 60 | 0.06 | 54 |
| 05 | 57 | 8.3 | 26 |
| 06 | 38 | 8.0 | 26 |
| 07 | 58 | 0.7 | 51 |
| 08 | 56 | 4.4 | 38 |
| 09 | 60 | 24.1 | 0 |

Manje od 60 minuta u satu znači da je PM bio odbačen jer je bio preko 1000.

### 2.2 Odnos kanala je fizički nemoguć

| Stanje | PM1 / PM2.5 | PM10 / PM2.5 |
| --- | --- | --- |
| Normalan rad 06–07.12. | 0.930 (σ 0.022) | 1.016 (σ 0.022) |
| Visoko veče 08.12. (do 234 µg/m³) | 0.942 (σ 0.003) | 1.003 (σ 0.003) |
| Tokom opadanja u epizodi | ≈ 0.254 | ≈ 1.71 |

U epizodi je odnos isti na 129 µg/m³ i na 0.000017 µg/m³, kroz oko 7 redova veličine:

| Minut | PM1 | PM2.5 | PM10 | PM1/PM2.5 | PM10/PM2.5 |
| --- | --- | --- | --- | --- | --- |
| 02:06 | 32.73 | 129.52 | 221.69 | 0.253 | 1.71 |
| 02:14 | 4.26e-6 | 1.68e-5 | 2.87e-5 | 0.254 | 1.71 |
| 03:30 | 40.11 | 158.04 | 270.34 | 0.254 | 1.71 |
| 05:51 | 33.11 | 129.48 | 221.22 | 0.256 | 1.71 |
| 06:22 | 35.69 | 140.47 | 240.24 | 0.254 | 1.71 |

Pravi vazduh to ne radi. Tako se ponaša interni algoritam SPS30 kad detektor daje samo
retke „krupne“ impulse, a zatim ništa. Glatko opadanje ka nuli je unutrašnje usrednjavanje
senzora koje se gasi kad nema novih impulsa.

### 2.3 Raniji sirovi snimak (13.11.2026.)

Iz `c3_mini/docs/KOWALSKI_COMBINED_DEPLOYMENT_2026-11-13.md`:
- vrednosti preko 1000 (PM2.5 1134.99, pa 2291–4966) bile su u **CRC-ispravnom**
  60-bajtnom odgovoru senzora, a nezavisni PC dekoder dao je isti rezultat;
- **status registar je tokom tih vrednosti bio 0**: nije prijavljena greška ventilatora,
  brzine ventilatora ni lasera;
- jedno čišćenje ventilatora vratilo je vrednosti na 3.6–5.4, ali se problem vratio.

Status tokom faze sa nulama još nije očitan.

### 2.4 Istorija epizoda

| Dan | Minuta sa 0.0 | Odbačenih PM minuta (>1000) | Najveća poslata PM2.5 |
| --- | --- | --- | --- |
| 13.11. | 4 | 10 | 909 |
| 17.11. | 301 | 46 | 693 |
| 18.11. | 19 | 143 | 856 |
| 21.11. | 0 | 2 | 404 |
| 23.11. | 24 | 198 | 662 |
| 24.11. | 521 | 72 | 859 |
| 25.11. | 254 | 43 | 314 |
| 26.11. | 0 | 34 | 294 |
| 29.11. | 0 | 10 | 344 |
| 04.12. | 33 | 5 | 263 |
| 05.12. | 63 | 103 | 678 |
| 06.12. | 0 | 2 | 75 |
| 07.12. | 0 | 1 | 113 |
| 09.12. | 225 | 47 | 213 |

- **Vlaga:** tokom nula prosečna vlaga je 45 %, inače 60 % (maksimum 67 % naspram 84 %).
  Kondenzacija kod Kowalskog nije verovatna.
- **Doba dana:** nule se javljaju u svim delovima dana, nešto češće između 09 i 16 UTC.
- **Restart ne pomaže:** prema vlasniku, ručni restart tokom epizode ne vraća normalne
  vrednosti; senzor se popravi sam.
- **Napajanje:** 13–14.11. bilo je više od 150 boot poruka sa `reset_cause: 1`. Kowalski
  sada ima dobar punjač, pa vlasnik napajanje isključuje kao uzrok.

## 3. Rico: trajno prenisko

### 3.1 Vrednosti u odnosu na Kowalskog

| Dan | Kowalski PM2.5 medijana | Rico PM2.5 medijana | Rico vlaga prosek / max |
| --- | --- | --- | --- |
| 09.11. | 19.1 | 3.8 | 72 / 86 % |
| 10.11. | 12.7 | 2.3 | 73 / 92 % |
| 11.11. | 17.0 | 2.7 | 86 / 97 % |
| 12.11. | 8.4 | 2.0 | 74 / 96 % |
| 13.11. | 3.1 | 0.9 | 60 / 95 % |
| 14.11. | 23.5 | 0.2 | 87 / 100 % |

- Gradovi su različiti, ali PM2.5 od 0.2 µg/m³ noću u novembru, uz grejanje i 87 % vlage,
  nije realan. SPS30 pri visokoj vlazi obično meri više, ne manje.
- Odnos kanala je normalan (PM1/PM2.5 = 0.945, PM10/PM2.5 = 1.000).
- Nema skokova preko 1000 ni „krupnog“ potpisa kao kod Kowalskog.
- Pojavljuju se vrednosti kao 0.0000048, isti oblik „gašenja“ signala kao kod Kowalskog.

Rico dakle nije imao povremene napade. Senzor je **trajno gubio osetljivost**, kao da sve
slabije vidi čestice. U bazi nema podataka pre 09.11, pa se ne vidi kad je to počelo.

### 3.2 Vlaga

| Vlaga (BME280) | Minuta | PM2.5 prosek | Minuta sa PM2.5 < 0.1 |
| --- | --- | --- | --- |
| 40–50 % | 388 | 0.91 | 0 |
| 50–60 % | 1101 | 1.99 | 1 |
| 60–70 % | 1044 | 3.44 | 0 |
| 70–80 % | 1238 | 3.44 | 0 |
| 80–90 % | 1819 | 2.19 | 54 |
| 90–97 % | 974 | 2.22 | 19 |
| 100 % | 11 | 0.11 | 6 |

- Rico je skoro svake noći imao 85–97 % vlage. Kowalski u celoj istoriji ima najviše 84 %.
- Skoro sve vrednosti ispod 0.1 javljaju se pri vlazi iznad 80 %.
- 14.11. od 05:50 BME280 pokazuje **100 %**, a PM pada na 0.00–0.12 µg/m³.

### 3.3 I2C ispadi posle 14.11.

| Dan | Minuta | PM + meteo | Samo PM | Samo meteo | PM2.5 medijana |
| --- | --- | --- | --- | --- | --- |
| 13.11. | 1436 | 1428 | 8 | 0 | 0.86 |
| 14.11. | 567 | 357 | 210 | 0 | 0.36 |
| 15.11. | 617 | 0 | 617 | 0 | 2.21 |
| 16.11. | 129 | 0 | 129 | 0 | 2.93 |
| 17.11. | 539 | 1 | 537 | 1 | 1.60 |
| 18.11. | 853 | 0 | 853 | 0 | 1.14 |

- Od 14.11. u 05:57 BME280 skoro potpuno nestaje. Javio se još samo dvaput, 17.11, posle
  uključenja napajanja.
- Iste večeri (14.11.) `observe` nije mogao ni da pošalje START senzoru: `OSError` pri I2C
  upisu na adresu 0x69 (`c3_mini/docs/RICO_OBSERVE_FAILURE_2026-11-14.md`).
- PM je i posle toga stizao, i dalje prenisko.

Oba senzora su na istoj I2C magistrali. Ispad BME280 baš posle 100 % vlage i greška upisa
ka SPS30 upućuju na vlagu ili koroziju na zajedničkoj vezi (konektor, kabl, lemovi).

### 3.4 Šta je ranije urađeno

Iz `c3_mini/docs/RICO_SPS30_DIAGNOSTICS_2026-11-12.md` i `RICO_SPS30_CLEANING_2026-11-12.md`:
- 12.11. senzor je odgovarao normalno: firmware 2.2, **status 0**, CRC-ispravni uzorci;
- jedno čišćenje ventilatora: PM2.5 3.56 → 3.45, simptom se nije promenio;
- prema vlasniku, istovremeno gašenje ESP32 i SPS30 ranije nije promenilo vrednosti.

Status 0 uz premale vrednosti znači da senzor nije prijavio grešku ventilatora ni lasera, a
ipak vidi premalo čestica.

## 4. Da li je uzrok u kodu

### 4.1 Kod ne može da napravi nulu niti da smanji vrednosti

MicroPython (`sensors/sps30.py`, `sensors/pm_validation.py`):
- reč sa lošim CRC-om daje `None`, ne 0;
- NaN, beskonačno i sve van 0..1000 izostavljaju ceo PM ciklus;
- izuzetak pri čitanju preskače uzorak;
- prosek se računa samo od prihvaćenih uzoraka, bez faktora i bez skaliranja.

C++ `pengy_c` (`sps30.cpp`, `minute_window.cpp`, `payloads.cpp`):
- loš CRC ili I2C greška daju `ReadResult::Error`, bez uzorka;
- polje bez vrednosti ima `has=false` i ne ulazi u JSON;
- vrednost van 0..1000 izostavlja PM grupu tog minuta.

Da kod kvari podatke, odnos kanala bi bio pogrešan ili bi CRC padao. Ovde su podaci
CRC-ispravni i takvi dolaze iz senzora.

### 4.2 Kod ne može fizički da ošteti senzor

- Kod šalje samo START merenja, čitanje „data ready“ i čitanje vrednosti.
- Čišćenje ventilatora i `observe` idu samo na ručnu komandu: kod Rica jednom, kod
  Kowalskog jednom.
- Nema upisa u podešavanja senzora (npr. interval automatskog čišćenja) i nema petlje
  reseta. Ponovni START posle grešaka senzor samo odbije ako već meri.
- Neprekidno merenje je standardan režim, za koji Sensirion navodi vek preko 10 godina.
- `pengy_c` radi isto: samo START i čitanje.

### 4.3 C++ verzija ne bi rešila problem

`pengy_c` bi se ponašao isto kao MicroPython: `0.0` i premale vrednosti su za njega
validne, a sve preko 1000 izostavlja PM grupu tog minuta.

## 5. Uzroci

### 5.1 Kowalski: nešto u optičkoj komori

SPS30 broji kratke bljeskove svetlosti koje čestice odbijaju dok prolaze kroz laserski
snop, i iz broja i jačine bljeskova računa masu.

- **Nešto se pomera u snopu** (nožice, paučina koja treperi na promaji): ogromni i
  „krupni“ impulsi, tj. vrednosti preko 1000 i odnos PM10/PM2.5 = 1.71.
- **Nešto miruje u snopu ili ga zaklanja:** fotodioda dobija stalno svetlo ili ga uopšte
  ne dobija, pa nema bljeskova i broj čestica pada na 0.
- **Spontan oporavak** odgovara nečemu što uđe i izađe.
- **Restart ne pomaže**, jer ne uklanja ono što je fizički unutra.
- **Čišćenje ventilatora** (10 s na najvećoj brzini) izduva prašinu, ali ne mora da izbaci
  živu bubu ili zakačenu paučinu.
- **Status 0 tokom vrednosti preko 1000** (13.11.) govori protiv kvara ventilatora ili
  lasera.
- **Zima:** kućište senzora je toplije od okoline, pa je dobro skrovište.
- **Slab nagoveštaj:** tokom nula prosečna temperatura je 9.5 °C, inače 6.8 °C; nule su
  nešto češće u toplijem delu dana, kad su bube aktivnije.

Otvori senzora mogu biti prohodni, a da je nešto ipak u komori iza ventilatora.

Nije isključeno:
- ventilator koji povremeno staje (npr. ležaj na hladnoći), mada bi tada trebalo da se
  postavi bit 4 ili 21 u statusu;
- povremeni kvar lasera ili njegovog napajanja unutar senzora.

### 5.2 Rico: vlaga

- **Zamagljena ili zaprljana optika:** vodeni film ili talog na sočivu ili fotodiodi
  smanjuje signal, pa senzor vidi manje čestica. Status ostaje 0, kao 12.11.
- **Vlaga ili korozija na I2C vezi:** objašnjava ispad BME280 posle 100 % vlage i grešku
  upisa ka SPS30.
- Čišćenje ventilatora ne pomaže, jer ne uklanja film sa optike.

Nije isključeno da laser postepeno slabi; to bi takođe dalo stalno niže vrednosti uz status 0.

### 5.3 Zajednički faktor: montaža

Kod oba uređaja otvori senzora su zalepljeni direktno uz rupe kućišta okrenute nadole:
- spoljni vazduh, vlaga i magla idu pravo kroz senzor;
- rupe okrenute nadole su paucima i insektima dobro skrovište;
- mrežica na kućištu bi bila mrežica na samom senzoru (vidi
  [uputstvo za montažu](UPUTSTVO_MONTAZA_SPS30.md), varijanta C).

### 5.4 Zašto ne kraj veka

- Vek SPS30 je preko 10 godina neprekidnog rada; oba senzora su radila do 2 godine.
- Kowalski između epizoda meri normalno, sa uobičajenim odnosom kanala. Senzor na kraju
  veka se ne vraća sam na tačne vrednosti.
- Kod Rica je postepeni pad osetljivosti moguć, ali poklapanje sa vlagom bolje objašnjava
  podatke.

## 6. Kako da se razlikuju uzroci

### 6.1 Kowalski

| Provera | Rezultat | Tumačenje |
| --- | --- | --- |
| Status registar tokom nula (`observe`) | bit 4 ili 21 postavljen | ventilator |
| | bit 5 postavljen | laser |
| | status 0, a nule traju | nešto u optici (buba, paučina, nečistoća) |
| Slušanje ventilatora tokom epizode | ne čuje se ili zvuči drugačije | ventilator |
| Zamena SPS30 drugim primerkom na nekoliko nedelja | problem nestaje | kriv je stari senzor |
| | problem ostaje | kućište ili kabl |
| Pregled otvora baterijskom lampom pod uglom i pregled kućišta | vidi se paučina ili insekt | buba |

Status treba očitati **pre** čišćenja ili rasklapanja, jer posle toga dokaz nestaje.

### 6.2 Rico: seciranje

**Prvo test, pre otvaranja:**
1. Ostaviti senzor 2–3 dana da se osuši na toplom i suvom mestu.
2. Povezati ga na lab ploču (COM12) u sobi. (2026-12-14: urađeno na samom Ricu sa C++
   verzijom, videti dopunu na početku.)
3. Očitati status i sirove vrednosti.
4. Uporediti sa očekivanom sobnom vrednošću, ili kratko zapaliti šibicu na metar od
   senzora: vrednost mora jasno da skoči.

| Rezultat | Tumačenje |
| --- | --- |
| posle sušenja meri normalno | uzrok je bila vlaga, senzor je živ |
| i dalje prenisko, status 0 | optika trajno zaprljana ili oštećena, ili laser slabi |
| status sa bitom 4, 5 ili 21 | ventilator ili laser |
| ne odgovara na I2C | proveriti konektor i kabl pre nego što se okrivi senzor |

**Zatim otvaranje** (senzor je ionako za bacanje). Tražiti:
- paučinu, insekte i jaja u komori i oko ventilatora;
- tragove vode, osušene kapi ili beli talog;
- prljav film na sočivu i fotodiodi;
- da li se ventilator okreće slobodno, bez zapinjanja;
- zelenu ili belu koroziju na konektoru, kablu i BME280.

Sve fotografisati pre čišćenja.

## 7. Ostala zapažanja

- **Visoke večernje vrednosti Kowalskog** 08.12. (100–234 µg/m³) i 09.12. (60–170 µg/m³)
  imaju normalan odnos kanala, pa su verovatno stvaran zimski smog. Nisu poređene sa
  drugim senzorima u Nišu.
- **Backend tiho gubi minute.** U `SensorReadings` ulaze samo minuti koji imaju i PM i
  meteo (47 953 od 47 960 takvih poruka od 09.11). Minuti samo sa meteo podacima (PM
  odbačen jer je bio preko 1000) i minuti samo sa PM-om (Rico posle ispada BME280) postoje
  samo u `RawMqttMessages`. Od 09.11. to je 829 minuta samo sa meteo i 2354 samo sa PM-om.
- **Produkciona baza** ima samo tabele `RawMqttMessages` i `SensorReadings` (stara C3 šema).
  Nova šema iz `pengy-backend` migracija nije primenjena u produkciji.

## 8. Predlog sledećih koraka (ništa nije urađeno)

Kowalski:
1. 🔒 Dok traju nule, očitati SPS30 status (`observe`), pre čišćenja ili rasklapanja.
2. Tokom epizode poslušati ventilator.
3. Pregledati otvore baterijskom lampom pod uglom i unutrašnjost kućišta.
4. Ako se nađe buba ili paučina, očistiti po
   [UPUTSTVO_CISCENJE_SPS30.md](UPUTSTVO_CISCENJE_SPS30.md).
5. Ako se problem ponavlja, privremeno zameniti SPS30 drugim primerkom.

Rico:
6. Sušenje i test na stolu, zatim seciranje (odeljak 6.2). Fotografije i nalaz upisati u
   uputstvo, tabela „Zapis“.

Oba:
7. Montaža napolju po [UPUTSTVO_MONTAZA_SPS30.md](UPUTSTVO_MONTAZA_SPS30.md): spoljni
   štit, mrežica na štitu a ne na senzoru, mesto pod strehom. Prema datasheet-u, SPS30
   nije predviđen za direktan spoljni vazduh zimi (preporučeno 10–40 °C i 20–80 % vlage,
   apsolutno najviše 95 % vlage).
8. 🧭 Razmotriti da backend upisuje i minute samo sa PM-om ili samo sa meteo podacima.

## 9. Kako je rađeno

- Kod: `pengy_c/main/sensors/sps30.cpp`, `main/logic/minute_window.cpp`,
  `main/payloads.cpp`, `main/sampler.cpp`; MicroPython sa grane
  `origin/codex/ota-stability`: `sensors/sps30.py`, `sensors/pm_validation.py`.
- Ranija dokumentacija u `c3_mini/docs`: `KOWALSKI_COMBINED_DEPLOYMENT_2026-11-13.md`,
  `KOWALSKI_SPS30_CAPTURE_2026-11-13.md`, `RICO_SPS30_DIAGNOSTICS_2026-11-12.md`,
  `RICO_SPS30_CLEANING_2026-11-12.md`, `RICO_OBSERVE_FAILURE_2026-11-14.md`,
  `ISSUES_AND_NEXT_STEPS.md`, `HISTORY_AND_DECISIONS.md`.
- Produkciona baza (PostgreSQL), samo čitanje, konekcija sa
  `default_transaction_read_only=on`. Tabele `RawMqttMessages` (pune JSON poruke) i
  `SensorReadings`.
- Podaci sa terena od vlasnika: otvori Kowalskog su prohodni, čišćenje i sirovi podaci su
  već provereni, restart ne pomaže, Kowalski ima nov punjač, Rico je skinut radi seciranja.
