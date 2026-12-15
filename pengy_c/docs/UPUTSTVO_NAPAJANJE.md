# Uputstvo: napajanje uređaja preko 12 V i buck modula

Ovo uputstvo opisuje kako se ESP32 pločica sa SPS30 senzorom napaja preko dužeg kabla, a
da se ne restartuje zbog pada napona (brownout). Ideja je jednostavna: kablom se vodi 12 V,
a tek pored pločice mali step-down (buck) modul to spušta na 5 V.

- Napajanje samog senzora: [UPUTSTVO_MONTAZA_SPS30.md, odeljak 4.6](UPUTSTVO_MONTAZA_SPS30.md#46-napajanje).
- Kako firmware prijavljuje brownout (`reset_reason`): [TEHNICKA_DOKUMENTACIJA.md](TEHNICKA_DOKUMENTACIJA.md).

> **Stanje (2026-12-15):** ovo je plan i spisak delova. Na uređaju još nije sastavljeno
> ni provereno. Kad se ugradi, rezultat upisati u [odeljak 9](#9-provera-na-terenu).

## Sadržaj

0. [Ukratko (spisak delova)](#0-ukratko-spisak-delova)
1. [Problem](#1-problem)
2. [Zašto 12 V i buck](#2-zašto-12-v-i-buck)
3. [Potrošnja](#3-potrošnja)
4. [Izbor buck modula](#4-izbor-buck-modula)
5. [Adapter i dozvoljeni naponi](#5-adapter-i-dozvoljeni-naponi)
6. [Dioda i kondenzatori](#6-dioda-i-kondenzatori)
7. [Šema](#7-šema)
8. [Sastavljanje korak po korak](#8-sastavljanje-korak-po-korak)
9. [Provera na terenu](#9-provera-na-terenu)
10. [Šta ne raditi](#10-šta-ne-raditi)

---

## 0. Ukratko (spisak delova)

| Deo | Šta tačno | Napomena |
|---|---|---|
| Buck modul | **Mini560 5V** (fiksni izlaz) ili **MP1584** (podesivi) | Mini560 je prvi izbor; MP1584 samo ako ulaz ide preko 20 V |
| Adapter | **9–15 V, 1 A ili više** (12 V je idealno) | Ako je adapter sumnjivog kvaliteta, uzeti 2 A ili više |
| Dioda | **1N5819** (Schottky, 1 A / 40 V) ili SMD **SS34** | Zaštita od obrnutog polariteta |
| Kondenzator na ulazu | **470 µF / 50 V, 105 °C**, elektrolitski | Iza diode, ispred bucka |
| Kondenzator na izlazu | **470–1000 µF / 16 V ili više, 105 °C**, elektrolitski | Što bliže 5V pinu pločice |
| Kabl | Dvožilni, npr. 2×0,5 mm² ili zvučnički 2×0,75 mm² | Na 12 V debljina više nije kritična |

Okvirne cene (Temu, decembar 2026): Mini560 5 kom ~370 RSD, MP1584 4 kom ~270 RSD,
LM2596 10 kom ~850 RSD. Lokalno ~290–300 RSD po komadu.

## 1. Problem

Kowalski na terasi (2026-12-15, C++ firmware): Xiaomi adapter 5 V / 2 A, ručno pravljen
kabl ~2,5 m, kondenzator na pločici. Za 8 minuta 3 restarta, svi sa
`reset_reason: brownout`. MicroPython je na istom napajanju imao ~1 restart u nekoliko
dana, ali on brownout prijavljuje isto kao paljenje, pa su to verovatno bili isti padovi
napona, samo neprimećeni. Detalji su u [README, Dnevnik provera](../README.md#dnevnik-provera).

Uzrok: kad Wi-Fi šalje, pločica na nekoliko milisekundi povuče i do ~0,5 A. Na dugom
tankom kablu to napravi pad napona, regulator na pločici (5 V → 3,3 V) više ne može da
drži 3,3 V, i čip se resetuje.

## 2. Zašto 12 V i buck

Pad napona na kablu zavisi od struje. Primer: 5 m jeftinog kabla ima ukupno oko 2 Ω
(žila do pločice i nazad).

| | Struja kroz kabl | Pad na kablu | Napon na pločici |
|---|---|---|---|
| 5 V direktno | ~0,45 A | ~0,9 V | **~4,1 V** → brownout |
| 12 V + buck pored pločice | ~0,2 A | ~0,4 V | 11,6 V → buck i dalje daje stabilnih 5,0 V |

Buck pretvara snagu, ne struju: 5 V × 0,6 A = 3 W, pa na 12 V kroz kabl teče samo
~0,28 A. Osim toga bucku nije bitno da li na ulazu ima 11 ili 12 V; izlaz ostaje 5 V.

## 3. Potrošnja

Na 5 V strani:

| Potrošač | Prosečno | Vršno |
|---|---|---|
| ESP32-S3 + pločica (regulator, USB čip, LED) | ~100–150 mA (Wi-Fi povezan) | **~400–500 mA** (Wi-Fi šalje, pokretanje) |
| SPS30 | 45–65 mA (meri) | ~80 mA (prvih 200 ms, pokretanje ventilatora) |
| BME280 | zanemarljivo (µA) | — |
| **Ukupno na 5 V** | **~0,2 A** | **~0,6 A** |

Vršna struja traje milisekunde, ali baš ti kratki udari obaraju pločicu. Regulator na
pločici je linearan, pa je struja na 5 V strani ista kao na 3,3 V strani.

Na strani adaptera (uz ~90 % efikasnosti bucka):

| Adapter | Vršno | Prosečno |
|---|---|---|
| 12 V | ~0,28 A | ~0,1 A |
| 15 V | ~0,22 A | ~0,08 A |

Zato je adapter od 1 A dovoljan sa velikom rezervom. Struja na natpisu adaptera važi za
njegov napon, ne za 5 V. Adapter od 2 A ima smisla ako je sumnjivog kvaliteta ili ako
napaja više uređaja.

## 4. Izbor buck modula

| Modul | Ulaz | Izlaz | Za | Protiv |
|---|---|---|---|---|
| **Mini560 5V** ✅ | 7–20 V (ulaz bar 2 V iznad izlaza) | fiksnih 5 V | nema trimera: ne može da se razdesi ni da greškom ode na 12 V | maksimum 20 V; „5 A” iz oglasa je preterano, realno 2–3 A (dovoljno) |
| **MP1584** | 4,5–28 V | podesivo | mali, podnosi do 28 V | sitan trimer osetljiv na vibracije i vlagu; mora se podesiti pre povezivanja |
| **LM2596** | do 40 V | podesivo (trimer sa više obrtaja) | stabilniji trimer, podnosi visok ulaz | veći (43×21 mm); čest falsifikovan čip (za ovu potrošnju nebitno) |

Za MP1584:

- Mnoge pločice pozadi imaju lemne tačke za fiksni napon (3,3 / 5 / 9 / 12 V). Preseći
  stazu ka trimeru i spojiti tačku za 5 V; tada napon ne može da se pomeri.
- Ako tačaka nema: podesiti trimer multimetrom na 5,0–5,1 V i zalepiti ga lakom za nokte.
- Modul iz lokalnog oglasa sa oznakom „12V” je verovatno fabrički podešen na 12 V.
  Obavezno ga spustiti na 5 V pre povezivanja.

**Pažnja:** lokalni oglas „DC/DC STEPDOWN MODUL” (Modul 37) u opisu kaže LM2596S, ali na
slici je **XL6009, a to je step-up (boost)**. Takav modul na izlazu daje ≥ ulaza i spržiće
pločicu i SPS30. Pre povezivanja proveriti oznaku na čipu.

## 5. Adapter i dozvoljeni naponi

| Napon adaptera | Mini560 | MP1584 | Napomena |
|---|---|---|---|
| 9 V, 12 V | ✅ | ✅ | 12 V je idealno |
| 15 V | ✅ | ✅ | |
| 19 V (laptop) | ⚠️ ne | ✅ | Vidi ispod |
| 24 V | ❌ | ⚠️ na granici (28 V) | Bolje LM2596 |

Zašto ne laptop adapter na Mini560: laptop adapteri obično daju 19,5 V, a neki bez
opterećenja i više, što je na samoj granici od 20 V. Uz to, kad se adapter uključi u
utičnicu dok je dug kabl već povezan, induktivnost kabla i keramički kondenzatori na
ulazu bucka mogu da naprave kratak skok napona i do skoro duplog. Na 19 V to ubija
Mini560.

## 6. Dioda i kondenzatori

### 6.1 Dioda: zaštita od obrnutog polariteta

Ni Mini560 ni MP1584 nemaju zaštitu od obrnutog polariteta. Ako se + i − zamene (ili
adapter ima obrnut polaritet na utikaču, takvih ima), struja krene kroz unutrašnje diode
čipa: to je praktično kratak spoj i buck izgori. Sa diodom u seriji na plusu se ništa ne
desi; uređaj samo ne radi dok se polaritet ne ispravi.

Schottky zato što „pojede” manje napona:

| Dioda | Pad napona | Napon na bucku (od 12 V) |
|---|---|---|
| obična (1N4007) | ~0,8–1 V | ~11 V |
| Schottky (1N5819, SS34) | ~0,3–0,45 V | ~11,6 V |

Na 12 V bi radila i 1N4007 (11 V je daleko iznad minimalnih 7 V), ali Schottky manje greje,
ostavlja više rezerve za duži kabl ili slabiji adapter, i košta isto.

Orijentacija: **crta na diodi gleda ka bucku**, druga strana ka plusu adaptera.

### 6.2 Kondenzator na ulazu (470 µF / 50 V)

- Prigušuje skok napona pri uključivanju na dugom kablu i drži napon kad Wi-Fi povuče
  struju.
- **Elektrolitski**, ne keramički: elektrolit ima malu unutrašnju otpornost (ESR) koja
  guši oscilacije na kablu. Keramički ih ne guši i može čak da pojača skok. Keramički
  kondenzatori na pločici bucka već postoje; elektrolit je dodatak.
- Napon kondenzatora oko 2× veći od radnog: za 12 V dovoljno je 25 V, a **50 V pokriva sve
  adaptere** iz tabele u odeljku 5.
- **Iza diode.** Elektrolit je polarizovan; ispred diode bi pri obrnutom polaritetu dobio
  obrnut napon, zagrejao se i mogao da pukne.
- **105 °C** zbog terase (piše na kondenzatoru).

Pri uključivanju kondenzator na trenutak povuče veću struju da se napuni. Sa 470 µF je to
zanemarljivo i nijedan normalan adapter neće reagovati.

### 6.3 Kondenzator na izlazu (470–1000 µF / 16 V)

Stoji što bliže 5V pinu pločice i pokriva kratke strujne udare kad Wi-Fi šalje. Isto
elektrolitski i 105 °C.

## 7. Šema

```
                 1N5819
adapter (+) ─────►|─────┬──── IN+  ┌─────────┐  OUT+ ──┬──── 5V (VIN) pin pločice
                        │          │ Mini560 │         │
                   +   ═╪═ 470µF   │   5V    │   1000µF ═╪═  +
                        │   50V    │         │    16V  │
adapter (−) ────────────┴──── IN−  └─────────┘  OUT− ──┴──── GND pločice
```

- Izlaz bucka ide na **5V/VIN pin**, nikako na 3V3.
- Masa (−) je zajednička za ulaz, izlaz i pločicu.
- Buck stoji u kutiji zajedno sa pločicom, zaštićen od kondenzacije.

## 8. Sastavljanje korak po korak

1. MP1584: prebaciti na fiksnih 5 V (lemne tačke) ili podesiti trimer. Mini560: ništa.
2. Zalemiti diodu na IN+ (crta ka bucku) i ulazni kondenzator iza nje (plus nožica ka
   diodi/bucku).
3. Zalemiti izlazni kondenzator (plus na OUT+).
4. **Bez pločice:** priključiti adapter i multimetrom izmeriti izlaz. Mora biti
   **5,0–5,1 V** (SPS30 dozvoljava 4,5–5,5 V). Ako nije, ne povezivati dalje.
5. Isključiti adapter, povezati OUT+ na 5V pin, OUT− na GND.
6. Uključiti adapter. Izmeriti 5 V na samoj pločici dok uređaj radi i šalje podatke.
7. Proba polariteta (opciono, samo sa diodom): kratko zameniti + i −. Ništa ne sme da se
   desi, izlaz 0 V, ništa se ne greje.

## 9. Provera na terenu

Posle ugradnje pratiti boot `diag` poruke uređaja:

- `reset_reason: brownout` ne sme više da se pojavi.
- Pre promene, Kowalski je imao 3 brownout-a za 8 minuta (2026-12-15).
- Posmatrati bar nekoliko dana, uključujući hladne noći (adapter i kondenzatori su tada
  najslabiji).

Rezultate upisati u [README, Dnevnik provera](../README.md#dnevnik-provera).

| Datum | Uređaj | Modul / adapter / kabl | Rezultat |
|---|---|---|---|
| | | | |

## 10. Šta ne raditi

- Ne priključivati USB na računar dok je pločica napajana preko 5V pina. Nemaju sve
  pločice diodu na USB napajanju, pa može doći do povratnog napajanja.
- Ne povezivati podesivi modul (MP1584, LM2596) pre nego što se multimetrom proveri da
  daje 5 V.
- Ne stavljati Mini560 na laptop adapter (19 V) ni na 24 V.
- Ne stavljati elektrolit ispred diode.
- Ne koristiti keramički kondenzator umesto elektrolita na ulazu.
