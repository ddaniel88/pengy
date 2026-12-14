# Uputstvo: čišćenje SPS30 senzora

Namena: ručno čišćenje Sensirion SPS30 senzora kad šalje nule, prenisko ili nerealno
velike vrednosti, a sumnja se na prljavštinu, insekte, paučinu ili vlagu. Nastalo posle
analize Kowalskog i Rica:
[ANALIZA_SPS30_KOWALSKI_I_RICO_2026-12-09.md](ANALIZA_SPS30_KOWALSKI_I_RICO_2026-12-09.md).

Dva tipična obrasca:

| Obrazac | Primer | Sumnja | Gde početi |
| --- | --- | --- | --- |
| povremeno >1000, pa 0.0, sam se oporavi | Kowalski | nešto u optičkoj komori (buba, paučina) | korak 0, pa 1–3 |
| stalno prenisko uz visoku vlagu | Rico | vlaga na optici ili na I2C vezi | korak 0, pa 1a |

## Pre početka

Potrebno:
- baterijska lampa;
- lupa ili telefon sa makro kamerom;
- mekana četkica (za objektiv ili suva četkica za boje);
- ručna gumena pumpica za objektiv;
- komprimovani vazduh u spreju ili usisivač (vidi korak 3);
- čačkalica, samo za blokiranje ventilatora spolja (vidi korak 3).

Ne koristiti:
- vodu, alkohol ili druga sredstva za čišćenje;
- predmete koji se guraju u ulaze vazduha, prema optici (čačkalica, žica, štapić za uši).

## 0. Status registar, ako senzor trenutno greši

Ako je senzor u epizodi (šalje nule ili ništa), **pre čišćenja** pokrenuti `observe` i
zapisati status SPS30:

| Status | Tumačenje |
| --- | --- |
| bit 4 ili 21 postavljen | ventilator |
| bit 5 postavljen | laser |
| 0, a nule i dalje traju | nešto u optici (buba, paučina, nečistoća) |

Posle čišćenja taj dokaz nestaje. Ako je senzor trenutno ispravan, ovaj korak se preskače.

## 1. Isključiti i izvaditi

1. Isključiti napajanje celog uređaja, ne samo restart.
2. Izvaditi senzor iz kućišta.
3. **Prvo pregledati kućište.** Paukovi češće pletu u kućištu oko senzora nego u samom
   senzoru. Četkicom očistiti paučinu, jaja i mrtve insekte, posebno oko otvora kućišta i
   prolaza kabla.

## 1a. Ako se sumnja na vlagu: sušenje i test na stolu

Uraditi pre čišćenja i pre bilo kakvog otvaranja.

1. Pregledati konektor, kabl i BME280: tragovi vode, zelena ili bela korozija.
2. Ostaviti senzor 2–3 dana da se osuši na toplom i suvom mestu.
3. Povezati ga na lab ploču u sobi i očitati status i sirove vrednosti. Ako uređaj radi
   C++ verziju, može i na samom uređaju, komandom `sps30_diag` `observe`
   ([OTA_KOMANDE.md, odeljak 6](OTA_KOMANDE.md#6-komanda-sps30_diag)). Tako je 2026-12-14
   urađeno na Ricu: status 0, a vrednosti i dalje niske, ni posle čišćenja ventilatora
   ([analiza, dopuna](ANALIZA_SPS30_KOWALSKI_I_RICO_2026-12-09.md)).
4. Uporediti sa očekivanom sobnom vrednošću, ili kratko zapaliti šibicu na metar od
   senzora: vrednost mora jasno da skoči.

| Rezultat | Tumačenje |
| --- | --- |
| posle sušenja meri normalno | uzrok je bila vlaga, senzor je živ |
| i dalje prenisko, status 0 | optika trajno zaprljana ili oštećena, ili laser slabi |
| status sa bitom 4, 5 ili 21 | ventilator ili laser |
| ne odgovara na I2C | proveriti konektor i kabl pre nego što se okrivi senzor |

## 2. Pregledati senzor

- Posvetliti baterijskom lampom pod uglom u ulaz i izlaz vazduha.
- Pomaže lupa ili makro kamera telefona; na fotografiji se često vidi više nego golim okom.
- Tražiti niti paučine, nožice, krila, dlačice i vlakna.
- Ako se nešto nađe, fotografisati pre uklanjanja.

## 3. Očistiti spolja, nežno

1. Okrenuti senzor otvorima nadole i lagano ga lupkati prstom po kućištu, da sitnice
   ispadnu.
2. Mekanom četkicom očistiti rešetke otvora spolja.
3. Gumenom pumpicom za objektiv dati nekoliko kratkih udara vazduha u otvore. Ovo je
   najblaži način i uvek ide prvo.
4. Ako pumpica ne pomogne: komprimovani vazduh ili usisivač, kako preporučuje PurpleAir
   ([održavanje](https://community.purpleair.com/t/sensor-maintenance/1531)):
   - uređaj mora biti **isključen**;
   - **ventilator fizički blokirati** čačkalicom dok se duva ili usisava, da se ne
     zavrti previše i ne ošteti ležaj. Kod SPS30 je ventilator iza izlaznog otvora;
     čačkalicom se drži samo lopatica vidljiva kroz rešetku izlaza, a u ulaze se ništa ne
     gura;
   - kratki udari, sa nekoliko centimetara razdaljine;
   - sprej držati uspravno, da ne izbaci hladnu tečnost koja bi se kondenzovala u optici;
   - PurpleAir navodi da komprimovani vazduh obično radi bolje od usisivača.

   Ako ventilator ne može da se blokira spolja, komprimovani vazduh ne koristiti, nego
   ostati na pumpici.
5. **Ništa ne gurati u ulaze vazduha.** Laser i sočiva su u komori i lako se ogrebu ili
   pomere.
6. **Bez tečnosti.** Voda, alkohol i sredstva za čišćenje ostavljaju trag na optici.

## 4. Ne otvarati metalno kućište senzora

SPS30 nije predviđen za rasklapanje. Otvaranje može da pomeri optiku i unese prašinu.
Ima smisla samo ako je već odlučeno da se senzor menja.

Ako se senzor ipak otvara radi seciranja, tražiti:
- paučinu, insekte i jaja u komori i oko ventilatora;
- tragove vode, osušene kapi ili beli talog;
- prljav film na sočivu i fotodiodi;
- da li se ventilator okreće slobodno, bez zapinjanja;
- koroziju na konektoru.

Sve fotografisati pre čišćenja.

## 5. Vratiti i proveriti

1. Vratiti senzor u kućište i uključiti uređaj.
2. Pokrenuti jedno čišćenje ventilatora komandom i sačekati da se završi i stabilizuje
   (oko 40 s). Komanda je `sps30_diag`: prvo `observe`, pa u istoj sesiji `clean`
   (primer: [OTA_KOMANDE.md, 6.7](OTA_KOMANDE.md#67-primer-daljinsko-čišćenje-sps30)).
   Izveštaj stiže na `.../diag` za ~70 s; radi i na MicroPython i na C++ verziji.
3. Pratiti minute u bazi:
   - PM1/PM2.5 treba da bude oko 0.9, a PM10/PM2.5 oko 1.0;
   - vrednosti treba da budu bliske okolnim senzorima u istom gradu.
4. Ako se epizode posle ovoga ponove, sledeći korak je zamena senzora drugim primerkom,
   da se vidi da li problem ide sa senzorom ili ostaje na uređaju.

## 6. Da se ne ponovi

Kako senzor zaštititi napolju (spoljni štit, mrežica, mesto, vlaga), opisano je u
[UPUTSTVO_MONTAZA_SPS30.md](UPUTSTVO_MONTAZA_SPS30.md). Ukratko:
- mrežica ide na otvor spoljnog štita ili kapice, ne direktno na otvore senzora;
- ako je senzor zalepljen uz rupe kućišta, rešenje je kapica sa mrežicom na razmaku
  (varijanta C u uputstvu za montažu);
- posle ugradnje bilo koje mrežice proveriti status (bit 21 ne sme biti postavljen) i
  uporediti vrednosti sa okolnim senzorima.

## Zapis

Posle čišćenja upisati šta je nađeno, da se zna da li je uzrok potvrđen.

| Datum | Uređaj | Status pre čišćenja | Šta je nađeno | Rezultat posle |
| --- | --- | --- | --- | --- |
| | | | | |
